"""Check a draft primary and its backups in a disposable, loopback-only sing-box instance."""
from __future__ import annotations

import http.client
import json
import socket
import subprocess
import threading
import time
import urllib.error
from concurrent.futures import ThreadPoolExecutor, wait

from xmeltunnel import pinger, routing, servers


def _configuration(nodes, adapter, port):
    # No TUN, data listeners, cache, persistent files or subscriptions. Use the same HTTPS URL as failover.
    conf = pinger.build_config(nodes, 1, adapter, port)
    conf["inbounds"] = []
    conf["route"]["rules"] = []
    conf["log"] = {"disabled": True}
    return servers.place_endpoints(conf)


def _delay(port, index):
    try:
        return pinger._delay(port, f"s-{index}", routing.LIVE_URL)
    except urllib.error.HTTPError as ex:
        return {408: "timeout", 503: "no_answer", 504: "timeout"}.get(ex.code, "local")
    except (OSError, http.client.HTTPException, KeyError, TypeError, ValueError):
        return "local"


def _measure(exe, nodes, adapter, cancel):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    body = json.dumps(_configuration(nodes, adapter, port)).encode()
    if cancel.is_set():
        return {}
    with subprocess.Popen([exe, "run", "-c", "stdin"], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                          stderr=subprocess.DEVNULL, creationflags=routing.NO_WINDOW) as proc:
        try:
            proc.stdin.write(body)
            proc.stdin.close()
            deadline = time.monotonic() + 10
            while proc.poll() is None and time.monotonic() < deadline:
                if cancel.is_set():
                    return {}
                try:
                    with socket.create_connection(("127.0.0.1", port), timeout=.25):
                        break
                except OSError:
                    cancel.wait(.1)
            else:
                raise RuntimeError("local")
            with ThreadPoolExecutor(max_workers=3) as pool:
                tasks = [pool.submit(_delay, port, i) for i in range(len(nodes))]
                while wait(tasks, timeout=.1).not_done:
                    if cancel.is_set():
                        proc.terminate()
                        return {}
                return {node["id"]: t.result() for node, t in zip(nodes, tasks)}
        finally:
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(3)
                except subprocess.TimeoutExpired:
                    proc.kill()


class Probe:
    """The UI polls this short-lived job. No network calls, waits or callbacks into deleted Qt objects."""
    def __init__(self, selection, nodes):
        self.selection = selection
        self.cancel = threading.Event()
        self.done = threading.Event()
        self.nodes = [nodes[sid] for sid in selection if sid and sid in nodes]
        self.results = {sid: "missing" for sid in selection if sid and sid not in nodes}
        self.error = ""

    def start(self, data_dir, adapter):
        def run():
            try:
                if self.nodes and not self.cancel.is_set():
                    folder = data_dir()
                    if not routing.sing_box_ok(folder):
                        self.error = "core"
                        return
                    binding = adapter()
                    if not binding:
                        self.error = "adapter"
                        return
                    if not self.cancel.is_set():
                        self.results.update(_measure(routing.sing_box_path(folder), self.nodes, binding, self.cancel))
            except Exception:
                # The core's raw errors can contain details of the subscription.
                self.error = "local"
            finally:
                self.nodes.clear()
                self.done.set()

        threading.Thread(target=run, daemon=True).start()
        return self
