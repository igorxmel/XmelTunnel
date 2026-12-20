"""Optional end-to-end check with the pinned sing-box binary and local HTTP proxies only."""
import concurrent.futures
import json
import os
import socket
import subprocess
import threading
import time
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from xmeltunnel import core, pinger, profiles, route_preview, routing


def free_port():
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def test_simultaneous_profile_servers(tmp_path):
    exe = os.environ.get("XMELTUNNEL_TEST_SING_BOX")
    if not exe:
        pytest.skip("Set XMELTUNNEL_TEST_SING_BOX to the supported sing-box.exe to exercise local proxies")
    assert routing.file_sha256(exe) == routing.SING_BOX_EXE_SHA256
    ready = threading.Barrier(4, timeout=8)
    release = threading.Event()
    seen = {}
    probes = []

    class Proxy(BaseHTTPRequestHandler):
        def do_CONNECT(self):
            if not self.path.endswith(".invalid:443") or self.path.startswith("probe."):
                # Simulate a remote failure locally. No TLS handshake or external connection.
                probes.append((self.server.node, self.path))
                self.send_error(502)
                return
            seen[self.server.node] = self.path
            self.send_response(200)
            self.end_headers()
            ready.wait()
            release.wait(8)

        def log_message(self, *args):
            pass

    def request(host):
        with socket.create_connection(("127.0.0.1", listen), timeout=8) as sock:
            sock.sendall(f"CONNECT {host}:443 HTTP/1.1\r\nHost: {host}:443\r\n\r\n".encode())
            assert b"200" in sock.recv(256)
            release.wait(8)

    nodes, rules, proxies = [], [], []
    for sid, host in (("one", "first.invalid"), ("two", "second.invalid"), ("main", "third.invalid")):
        proxy = ThreadingHTTPServer(("127.0.0.1", 0), Proxy)
        proxies.append(proxy)
        proxy.node = sid
        threading.Thread(target=proxy.serve_forever, daemon=True).start()
        nodes.append({"id": sid, "sub": "same", "outbound": {"type": "http", "server": "127.0.0.1",
                                                            "server_port": proxy.server_port}})
        if sid != "main":
            rules.append(profiles.normalize({"id": sid, "target": "vpn", "enabled": True,
                                             "entries": [host, sid + ".exe"], "vpn_server": sid}))

    cfg = dict(core.DEFAULTS, vpn_source="servers", vpn_server="main", route_default="vpn", servers=nodes,
               profiles=rules)
    listen, stats = free_port(), free_port()
    conf = routing.build_config(cfg, "", "", None)
    # No TUN, DNS, interface binding, real credentials or external destinations in this fixture.
    conf.pop("dns")
    conf["route"].pop("default_domain_resolver")
    conf["inbounds"] = [{"type": "mixed", "tag": "test", "listen": "127.0.0.1", "listen_port": listen}]
    conf["experimental"]["clash_api"]["external_controller"] = f"127.0.0.1:{stats}"
    conf["route"]["rules"] = [r for r in conf["route"]["rules"] if "inbound" not in r and r.get("action") != "sniff"]
    path = tmp_path / "loopback.json"
    path.write_text(json.dumps(conf), encoding="utf-8")
    proc = subprocess.Popen([exe, "run", "-c", str(path)], cwd=tmp_path)
    try:
        for _ in range(60):
            assert proc.poll() is None
            try:
                with socket.create_connection(("127.0.0.1", listen), timeout=.1):
                    break
            except OSError:
                time.sleep(.05)
        with concurrent.futures.ThreadPoolExecutor(3) as pool:
            jobs = [pool.submit(request, name + ".invalid") for name in ("first", "second", "third")]
            try:
                ready.wait()
                assert seen == {"main": "third.invalid:443", "one": "first.invalid:443", "two": "second.invalid:443"}
                opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
                with opener.open(f"http://127.0.0.1:{stats}/connections", timeout=3) as resp:
                    conns = json.load(resp)["connections"]
                assert {routing.connection_server(c, cfg) for c in conns} == set(seen)
                for sid, address in seen.items():
                    query = route_preview.Query.parse(site=address)
                    assert route_preview.predict(cfg, query, str(tmp_path)).first.sid == sid
                for sid in ("one", "two"):
                    with pytest.raises(urllib.error.HTTPError) as err:
                        pinger._delay(stats, "srv-" + sid, "https://probe.invalid/generate_204")
                    assert err.value.code in (503, 504)
                assert probes == [(sid, "probe.invalid:443") for sid in ("one", "two")]
            finally:
                release.set()
            for job in jobs:
                job.result()
    finally:
        if proc.poll() is None:
            proc.terminate()
        proc.wait(5)
        for proxy in proxies:
            proxy.shutdown()
            proxy.server_close()
