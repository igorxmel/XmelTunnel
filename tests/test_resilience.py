"""Isolated failover and recovery tests. No system adapter or provider accounts."""
import copy
import json
import os
import queue
import socket
import subprocess
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from xmeltunnel import activity, core, failover, profiles, recovery, route_preview, routing


def node(sid, port=9000):
    return {"id": sid, "name": sid, "country": "DE", "protocol": "http", "sub": "local",
            "outbound": {"type": "http", "server": "127.0.0.1", "server_port": port}}


@pytest.fixture
def cfg():
    cfg = copy.deepcopy(core.DEFAULTS)
    cfg.update(vpn_source="servers", vpn_server="a", route_enabled=True, route_default="vpn",
               vpn_backups={"a": ["b", "c"], "b": ["c", "a"]}, servers=[node(s) for s in "abcd"],
               profiles=[profiles.normalize(dict(id="player", name="Player", target="vpn", enabled=True,
                                                 entries=["play.invalid", "game.exe"], vpn_server="b"))])
    return cfg


def test_local_two_independent_selectors(cfg, tmp_path, monkeypatch):
    exe = os.environ.get("XMELTUNNEL_TEST_SING_BOX")
    if not exe:
        pytest.skip("Set XMELTUNNEL_TEST_SING_BOX for the offline selector test")
    assert routing.file_sha256(exe) == routing.SING_BOX_EXE_SHA256
    received = []
    arrivals = queue.Queue()
    release = threading.Event()

    class Proxy(BaseHTTPRequestHandler):
        def do_CONNECT(self):
            if self.path == "probe.invalid:443":
                self.send_error(502)
                return
            arrivals.put((self.server.node, self.path))
            self.send_response(200)
            self.end_headers()
            release.wait(25)

        def log_message(self, *_):
            pass

    servers, clients = [], []
    for item in cfg["servers"]:
        proxy = ThreadingHTTPServer(("127.0.0.1", 0), Proxy)
        proxy.node = item["id"]
        servers.append(proxy)
        threading.Thread(target=proxy.serve_forever, daemon=True).start()
        item["outbound"]["server_port"] = proxy.server_port
    with socket.socket() as a, socket.socket() as b:
        a.bind(("127.0.0.1", 0))
        b.bind(("127.0.0.1", 0))
        listen, stats = a.getsockname()[1], b.getsockname()[1]
    conf = routing.build_config(cfg, "", "", None)
    conf.pop("dns")
    conf["route"].pop("default_domain_resolver")
    conf["inbounds"] = [{"type": "mixed", "tag": "test", "listen": "127.0.0.1", "listen_port": listen}]
    conf["experimental"]["clash_api"]["external_controller"] = f"127.0.0.1:{stats}"
    conf["route"]["rules"] = [r for r in conf["route"]["rules"] if "inbound" not in r and r.get("action") != "sniff"]
    path = tmp_path / "test.json"
    path.write_text(json.dumps(conf), encoding="utf-8")

    def connect(host):
        sock = socket.create_connection(("127.0.0.1", listen), timeout=4)
        clients.append(sock)
        sock.sendall(f"CONNECT {host}:443 HTTP/1.1\r\nHost: {host}:443\r\n\r\n".encode())
        assert b"200" in sock.recv(256)
        received.append(arrivals.get(timeout=3))

    proc = subprocess.Popen([exe, "run", "-c", str(path)], cwd=tmp_path)
    try:
        for _ in range(80):
            assert proc.poll() is None
            try:
                with socket.create_connection(("127.0.0.1", listen), timeout=.1):
                    break
            except OSError:
                time.sleep(.05)
        api = failover.Selectors(stats)
        assert api.selected("vpn", ("a", "b", "c")) == "a"
        assert api.selected("pin-b", ("b", "c", "a")) == "b"
        connect("work.invalid")
        connect("play.invalid")
        # A local 502 goes through the real delay API. Stub only the successful TLS sample.
        monkeypatch.setattr(routing, "LIVE_URL", "https://probe.invalid/generate_204")
        delay = api.delay
        monkeypatch.setattr(api, "delay", lambda sid: 23 if sid == "c" else delay(sid))
        control = failover.Controller(api)
        groups = routing.backup_groups(cfg)
        for t in (0, 5, 10, 15):
            control.poll({"a": groups["a"]}, t, (t, None), lambda: True, lambda *_: None)
        assert control.snapshot() == ({"a": "c"}, ())
        connect("work.invalid")
        connect("play.invalid")
        api.select("pin-b", ("b", "c", "a"), "a")
        connect("play.invalid")
        assert [sid for sid, _ in received] == list("abcba")
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(f"http://127.0.0.1:{stats}/connections", timeout=3) as resp:
            conns = json.load(resp)["connections"]
        assert len(conns) == 5  # existing sessions survive both changes
        assert sorted(routing.connection_server(c, cfg) for c in conns) == list("aabbc")
        assert any("pin-b" in c["chains"] and "srv-a" in c["chains"] for c in conns)
    finally:
        release.set()
        for client in clients:
            client.close()
        if proc.poll() is None:
            proc.terminate()
        proc.wait(6)
        for server in servers:
            server.shutdown()
            server.server_close()


def test_explicit_only_and_automatic_pool(cfg):
    assert not routing.backup_groups(dict(cfg, vpn_backups={}))
    assert not routing.backup_groups(dict(cfg, vpn_source="adapter"))
    cfg.update(vpn_server="auto:DE", vpn_backups={"b": ["b", "c", "c", "a", "d"]})
    cfg["servers"][2]["country"] = "SE"
    assert routing.backup_groups(cfg) == {"b": ("pin-b", ("b", "c", "a"))}
    out = routing.vpn_outbounds(cfg, "Demo")
    tags = {item["tag"]: item for item in out}
    assert len(tags) == len(out)
    assert tags["vpn"]["type"] == "urltest"
    assert tags["vpn"]["outbounds"] == ["srv-a", "srv-b", "srv-d"]
    assert tags["pin-b"]["outbounds"] == ["srv-b", "srv-c", "srv-a"]
    assert not tags["pin-b"]["interrupt_exist_connections"]
    cfg["profiles"][0]["enabled"] = False
    assert not routing.backup_groups(cfg)


def test_disappearing_servers_and_forecast(cfg, tmp_path):
    query = route_preview.Query.parse(site="play.invalid")
    cfg["servers"] = [node("c"), node("d")]
    assert routing.chosen_servers(cfg)[0]["id"] == "c"
    assert routing.backup_groups(cfg)["b"] == ("pin-b", ("c",))
    assert route_preview.predict(cfg, query, str(tmp_path)).first.sid == "c"
    cfg["servers"] = [node("d")]
    assert not routing.chosen_servers(cfg)
    conf = routing.build_config(cfg, "", "", None)
    assert next(o for o in conf["outbounds"] if o["tag"] == "vpn")["type"] == "block"
    assert route_preview.predict(cfg, query, str(tmp_path)).first.target == "block"
    assert any("play.invalid" in r.get("domain_suffix", []) and r.get("action") == "reject"
               for r in conf["route"]["rules"])


def test_selector_not_final_node_identifies_profile(cfg, tmp_path):
    cfg["_switched"] = {"b": "c", "a": "b"}
    query = route_preview.Query.parse(site="play.invalid")
    assert route_preview.predict(cfg, query, str(tmp_path)).first.sid == "c"
    assert route_preview.predict(cfg, route_preview.Query.parse(site="other.invalid"), str(tmp_path)).first.sid == "b"
    player = cfg["profiles"][0]
    cfg["profiles"].insert(0, dict(player, id="other", vpn_server="c"))
    conn = {"chains": ["srv-c", "pin-b"], "metadata": {"host": "play.invalid"}}
    assert activity.matching_profile(conn, cfg) is player
    conn.update(chains=["srv-b", "vpn"])
    assert activity.matching_profile(conn, cfg) is None
    assert routing.effective_server(dict(cfg, vpn_backups={}), "a", "abc") == "a"


def test_duplicate_misses_cooldown_and_recovery():
    p = failover.Policy()
    p.reset("a", 0)
    probes = []
    def check(at, ms=None, live=""):
        def probe(sid):
            probes.append(sid)
            return 25 if sid == live else None
        return p.consider(("a", "b", "c"), (at, ms), at, probe)
    for t in (1, 1, 2, 1):
        assert check(t) is None
    assert not probes
    assert check(3) is None and p.exhausted and probes == ["b", "c"]
    assert check(5, live="c") is None and len(probes) == 2
    assert check(24, live="c") == "c"
    p.reset("c", 24)
    assert check(25, 30, "a") is None
    assert check(45, 30, "a") is None  # healthy but minimum hold is not over
    assert check(65, 30) is None
    assert check(85, 30, "a") is None  # require two consecutive healthy probes
    assert check(105, 30, "a") == "a"


def test_switch_aborts_on_user_change(cfg):
    class API:
        active = "a"
        def selected(self, tag, members):
            return self.active
        def delay(self, sid):
            self.active = "c"
            return 10
        def select(self, *_):
            pytest.fail("overrode a concurrent selection")
    api = API()
    ctl = failover.Controller(api)
    groups = {"a": routing.backup_groups(cfg)["a"]}
    for t in (0, 5, 10, 15, 20):
        ctl.poll(groups, t, (t, None), lambda: True, lambda *_: None)
    assert ctl.snapshot() == ({"a": "c"}, ())
    ctl.poll({}, 26, None, lambda: True, lambda *_: None)
    assert ctl.snapshot() == ({}, ())


def test_settle_resume_gap_and_reconnect():
    watch = recovery.Watch()
    assert watch.observe(0, "wifi") == "wait"
    assert watch.observe(5, "wifi", resumed=True) == "settling"
    assert watch.observe(7, ()) == "settling"
    assert watch.observe(14, ()) == "wait" and watch.pending
    assert watch.observe(15, "lan") == "settling"
    assert watch.observe(17, "wifi") == "settling"
    assert watch.observe(20, "wifi") == "wait"
    assert watch.observe(21, "wifi") == "ready" and not watch.pending
    assert watch.observe(27, "wifi") == "wait"
    assert watch.observe(60, "wifi") == "settling"
    assert watch.observe(65, "wifi") == "ready"


def test_recovery_respects_user_intent(cfg, monkeypatch):
    eng = core.Engine(cfg)
    actions, starts = [], []
    eng.state["route"]["status"] = "running"
    monkeypatch.setattr(eng, "_route_bg", lambda fn, idle_only: actions.append(fn) if idle_only else pytest.fail())
    monkeypatch.setattr(eng, "_route_start", lambda recovering: starts.append(recovering))
    eng._after_network_change()
    cfg["route_enabled"] = False
    actions.pop()()
    eng._after_network_change()
    assert not actions and not starts
    cfg.update(route_enabled=True, network_recovery=False)
    eng._after_network_change()
    assert not actions
    cfg["network_recovery"] = True
    eng._after_network_change()
    actions.pop()()
    assert starts == [True] and eng._route_check.is_set()


def test_rebind_only_when_necessary(cfg, monkeypatch, tmp_path):
    eng = core.Engine(cfg)
    cfg.update(route_no_uac=False)
    eng._route_set(status="running")
    monkeypatch.setattr(core, "data_dir", lambda: str(tmp_path))
    monkeypatch.setattr(core, "server_ip", lambda cfg: "")
    monkeypatch.setattr(core, "vpn_adapter", lambda pattern: None)
    monkeypatch.setattr(core, "port_open", lambda *_: True)
    monkeypatch.setattr(core, "log", lambda *_: None)
    monkeypatch.setattr(eng, "_pick_dns", lambda *_: "local")
    monkeypatch.setattr(routing, "sing_box_ok", lambda *_: True)
    monkeypatch.setattr(routing, "helper_alive", lambda *_: True)
    monkeypatch.setattr(routing, "launch_helper", lambda *_: pytest.fail("unexpected elevation"))
    monkeypatch.setattr(routing, "read_state", lambda *_: {"status": "running", "at": time.time() + 1})
    monkeypatch.setattr(routing, "physical_adapter", lambda *_: "Demo")
    writes = []
    replace = os.replace
    def track(src, dst):
        assert os.path.commonpath([str(tmp_path), dst]) == str(tmp_path)
        writes.append(dst)
        replace(src, dst)
    monkeypatch.setattr(os, "replace", track)
    eng._recover_route()
    eng._recover_route()
    assert len(writes) == 1
    monkeypatch.setattr(routing, "physical_adapter", lambda *_: "Second")
    eng._recover_route()
    assert len(writes) == 2 and eng.state["route"]["phys"] == "Second"
    monkeypatch.setattr(routing, "helper_alive", lambda *_: False)
    eng._recover_route()
    assert eng.state["route"]["status"] == "error" and cfg["route_enabled"] and len(writes) == 2


@pytest.mark.parametrize("connected,changed,verified,expected", [
    (True, False, False, 0), (False, True, False, 0), (False, False, True, 0), (False, False, False, 1)])
def test_resume_only_restarts_the_same_failed_personal_tunnel(cfg, monkeypatch, connected, changed, verified, expected):
    cfg.update(route_enabled=False, server_enabled=True, server="demo.invalid")
    eng = core.Engine(cfg)
    stopped = []

    class Process:
        def poll(self):
            return None

        def terminate(self):
            stopped.append(self)

    old = eng.proc = Process()
    ticks = iter((0, 5, 10, 15, 20, 25, 30))
    now = [0]

    def wait(_):
        now[0] = next(ticks)
        if now[0] == 30:
            eng.running = False
        if now[0] >= 10:
            eng._ping_history["server_ping"].append((now[0], 24 if connected else None))
            if verified:
                eng.state.update(exit_ok=True, exit_at=time.time())
            if changed:
                eng.proc = Process()
        return now[0] == 0

    monkeypatch.setattr(eng.resumed, "wait", wait)
    monkeypatch.setattr(core.time, "monotonic", lambda: now[0])
    monkeypatch.setattr(core, "log", lambda *_: None)
    monkeypatch.setattr(recovery, "signature", lambda: ("demo",))
    eng._watch_network()
    assert stopped == [old] * expected
    assert eng._exit_now.is_set()


def test_atomic_edits_and_transient_state(cfg, monkeypatch, tmp_path):
    eng = core.Engine(cfg)
    calls = []
    monkeypatch.setattr(eng, "_servers_changed", lambda: calls.append(1))
    monkeypatch.setattr(core, "log", lambda *_: None)
    with pytest.raises(ValueError):
        eng.set_backup_rules({"a": ["c"], "b": ["b"]})
    assert not calls and cfg["vpn_backups"]["a"] == ["b", "c"]
    eng.set_backup_rules({"a": ["c"], "b": []})
    assert calls == [1] and cfg["vpn_backups"] == {"a": ["c"]}
    eng._publish_backups({"a": "c"}, ())
    eng._publish_backups({"a": "c"}, ())
    assert len(eng.notes) == 1 and eng._route_check.is_set()
    path = tmp_path / "cfg.json"
    core.save_config(cfg, str(path))
    data = json.loads(path.read_text(encoding="utf-8"))
    assert "_switched" not in data and data["vpn_backups"] == {"a": ["c"]}
    eng.remove_servers(["a"])
    assert cfg["vpn_server"] == "a" and routing.chosen_servers(cfg)[0]["id"] == "c"


def test_backup_dialog_edits(cfg, monkeypatch):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PyQt6.QtWidgets import QApplication
    from xmeltunnel.ui.backups import BackupsDialog
    qt = QApplication.instance() or QApplication([])
    eng = core.Engine(cfg)
    changes = []
    monkeypatch.setattr(eng, "set_backup_rules", changes.append)
    dlg = BackupsDialog(None, eng, "a")
    dlg.second.setCurrentIndex(dlg.second.findData("b"))
    dlg.save()
    assert dlg.error.text() and not changes
    dlg.clear()
    dlg.primary.setCurrentIndex(dlg.primary.findData("b"))
    dlg.clear()
    dlg.first.setCurrentIndex(dlg.first.findData("d"))
    dlg.save()
    assert changes == [{"a": [], "b": ["d"]}]
    qt.processEvents()
