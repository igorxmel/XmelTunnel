"""Network events and isolated draft checks. Never start the live engine or change network settings."""
import copy
import json
import os
import socket
import ssl
import threading
import urllib.error
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from xmeltunnel import backup_probe, core, diagnostics, failover, routing


def node(sid, port=9000):
    return {"id": sid, "name": "Node " + sid, "protocol": "http",
            "outbound": {"type": "http", "server": "127.0.0.1", "server_port": port}}


@pytest.fixture
def engine(monkeypatch):
    cfg = copy.deepcopy(core.DEFAULTS)
    cfg.update(vpn_source="servers", vpn_server="a", route_enabled=True, servers=[node(s) for s in "abcd"],
               vpn_backups={"a": ["b", "c"]}, profiles=[])
    monkeypatch.setattr(core, "log", lambda *_: None)
    eng = core.Engine(cfg)
    eng.state["route"]["status"] = "running"
    return eng


def test_local_draft_check(tmp_path, monkeypatch):
    exe = os.environ.get("XMELTUNNEL_TEST_SING_BOX")
    if not exe:
        pytest.skip("Set XMELTUNNEL_TEST_SING_BOX to run the local probe")
    assert routing.file_sha256(exe) == routing.SING_BOX_EXE_SHA256
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(routing, "LIVE_URL", "https://probe.invalid/generate_204")
    seen = []

    class Proxy(BaseHTTPRequestHandler):
        def do_CONNECT(self):
            seen.append((self.server.node, self.path))
            self.send_error(502)

        def log_message(self, *_):
            pass

    proxies, nodes = [], []
    try:
        for sid in "abcd":
            proxy = ThreadingHTTPServer(("127.0.0.1", 0), Proxy)
            proxy.node = sid
            proxies.append(proxy)
            threading.Thread(target=proxy.serve_forever, daemon=True).start()
            nodes.append(node(sid, proxy.server_port))
        results = backup_probe._measure(exe, nodes[:3], "", threading.Event())
        assert sorted(seen) == [(sid, "probe.invalid:443") for sid in "abc"]
        assert set(results) == set("abc")
        assert all(r in ("no_answer", "timeout") for r in results.values())
        assert not list(tmp_path.iterdir())
    finally:
        for proxy in proxies:
            proxy.shutdown()
            proxy.server_close()


def test_checks_are_isolated(engine, monkeypatch, tmp_path):
    cfg = copy.deepcopy(engine.cfg)
    monkeypatch.setattr(core, "data_dir", lambda: str(tmp_path))
    monkeypatch.setattr(routing, "sing_box_ok", lambda _: True)
    monkeypatch.setattr(routing, "physical_adapter", lambda _: "Demo")
    monkeypatch.setattr(engine, "save", lambda: pytest.fail("saved draft"))
    monkeypatch.setattr(engine, "_route_bg", lambda *_: pytest.fail("restarted TUN"))
    visited = []

    def measure(exe, nodes, adapter, cancel):
        visited.append((adapter, [n["id"] for n in nodes]))
        return {"a": 42, "d": "timeout"}

    monkeypatch.setattr(backup_probe, "_measure", measure)
    job = engine.check_backups(("a", "removed", "d"))
    assert job.done.wait(3)
    assert job.results == {"a": 42, "removed": "missing", "d": "timeout"}
    assert visited == [("Demo", ["a", "d"])]
    assert engine.cfg == cfg and not engine._ping_history["vpn_ping"]
    engine.cfg["servers_via_adapter"] = True
    monkeypatch.setattr(core, "vpn_adapter", lambda _: None)
    job = engine.check_backups(("a", "b", ""))
    assert job.done.wait(3) and job.error == "adapter"
    assert len(visited) == 1


def test_check_cancel_before_start(engine, tmp_path, monkeypatch):
    monkeypatch.setattr(routing, "sing_box_ok", lambda _: True)
    monkeypatch.setattr(backup_probe, "_measure", lambda *_: pytest.fail("cancel was ignored"))
    job = backup_probe.Probe(("a", "b", ""), {"a": node("a"), "b": node("b")})
    job.cancel.set()
    job.start(lambda: str(tmp_path), lambda: "Test")
    assert job.done.wait(2)
    assert not job.error and not job.results


def test_bounded_private_history_persists(tmp_path):
    journal = diagnostics.Journal()
    for i in range(175):
        journal.record("switch", "profile", "private-primary", str(i), "private-alternative")
    journal.record("failed", reason="raw-secret")
    journal.record("failed", reason="timeout")
    journal.record("failed", reason="timeout")
    journal.close()
    journal.run(str(tmp_path))
    path = tmp_path / "network-events.json"
    assert "private" not in path.read_text() and "raw-secret" not in path.read_text()
    loaded = diagnostics.Journal()
    loaded._read(path)
    _, events, error = loaded.snapshot()
    assert len(events) == diagnostics.LIMIT and not error
    assert events == journal.snapshot()[1] and events[1].kind == "switch"
    assert events[0].reason == "timeout"
    loaded.clear()
    loaded.close()
    loaded.run(str(tmp_path))
    assert json.loads(path.read_text()) == []


@pytest.mark.parametrize("body", ["{", "null", '[["bad"]]', '[[1,[],[],null,1,1,1]]',
                                  '[[1,"switch","vpn","raw address","","",""]]'])
def test_ignore_corrupt_history(tmp_path, body):
    path = tmp_path / "network-events.json"
    path.write_text(body)
    journal = diagnostics.Journal()
    journal._read(path)
    assert not journal.snapshot()[1]


def test_background_history_clear(tmp_path):
    journal = diagnostics.Journal()
    thread = threading.Thread(target=journal.run, args=(str(tmp_path),), daemon=True)
    thread.start()
    journal.record("start")
    journal.clear()
    journal.record("switch", "vpn", "a", "a", "b")
    journal.close()
    thread.join(3)
    assert not thread.is_alive()
    restored = diagnostics.Journal()
    restored._read(tmp_path / "network-events.json")
    assert [ev.kind for ev in restored.snapshot()[1]] == ["switch"]


@pytest.mark.parametrize("exc,code", [
    (urllib.error.URLError(socket.gaierror()), "dns"), (TimeoutError(), "timeout"),
    (ConnectionRefusedError(), "refused"), (ConnectionResetError(), "closed"),
    (ssl.SSLError(), "tls"), (OSError(10051, ""), "unreachable"),
    (urllib.error.HTTPError("", 503, "", {}, None), "http"), (OSError("private"), "unknown"),
])
def test_probe_errors(exc, code):
    assert diagnostics.cause(exc) == code


def test_live_ping_reports_one_incident_and_recovery(engine, monkeypatch):
    clock = [0]

    def ping(port):
        if clock[0] < 20:
            raise TimeoutError("do not log")
        return 12

    def wait(_):
        clock[0] += 5
        engine.running = clock[0] <= 25

    monkeypatch.setattr(core.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(core.time, "sleep", wait)
    monkeypatch.setattr(routing, "measure_latency", ping)
    engine._vpn_ping_worker()
    assert [(e.kind, e.reason) for e in engine.journal.snapshot()[1]] == [("answered", ""), ("failed", "timeout")]


def test_outage_and_return_from_controller(engine):
    class API:
        active = "a"
        working = set()

        def selected(self, tag, members):
            return self.active

        def delay(self, sid):
            return 25 if sid in self.working else None

        def select(self, tag, members, target):
            self.active = target

    api = API()
    ctl = failover.Controller(api)
    groups = routing.backup_groups(engine.cfg)

    def poll(t, ms):
        ctl.poll(groups, t, (t, ms), lambda: True, lambda *_: None)
        engine._publish_backups(*ctl.snapshot(), ctl.last_switch)

    for t in (0, 5, 10, 15, 20):
        poll(t, None)
    api.working = {"b"}
    poll(35, None)
    assert api.active == "b"
    api.working.add("a")
    for t in (40, 60, 80, 100):
        poll(t, 22)
    assert api.active == "a"
    events = engine.journal.snapshot()[1]
    assert [e.kind for e in events] == ["return", "switch", "exhausted"]
    assert events[1].old == diagnostics.reference("a") and events[1].new == diagnostics.reference("b")
    assert events[0].new == events[1].old


@pytest.mark.parametrize("requested", [False, True])
def test_unexpected_personal_tunnel_exit(engine, monkeypatch, requested):
    engine.cfg["server_enabled"] = True

    class Process:
        def poll(self):
            return None

        def terminate(self):
            pass

        def wait(self):
            if requested:
                engine.reconnect()
            return 1

    monkeypatch.setattr(core.subprocess, "Popen", lambda *args, **kwargs: Process())
    monkeypatch.setattr(core, "port_open", lambda *_: True)
    monkeypatch.setattr(core.time, "sleep", lambda *_: None)
    engine._run_tunnel(["demo"], engine.cfg)
    assert [e.kind for e in engine.journal.snapshot()[1]] == ([] if requested else ["process"])


def test_manual_selection_not_counted_as_a_failure(engine, monkeypatch):
    monkeypatch.setattr(engine, "_servers_changed", lambda: None)
    engine.set_vpn_server("auto:DE")
    engine.set_vpn_server("auto:DE")
    events = engine.journal.snapshot()[1]
    assert len(events) == 1 and events[0].kind == "selection"
    assert events[0].new == diagnostics.reference("auto")


def test_observation_is_not_a_confirmed_failover(engine):
    engine._publish_backups({"a": "c"}, ())
    engine._publish_backups({"a": "c"}, ())
    engine.cfg["servers"] = [node("b"), node("c")]
    engine._publish_backups({"a": "b"}, ())
    assert [e.kind for e in engine.journal.snapshot()[1]] == ["missing", "observed"]


@pytest.fixture(scope="module")
def qt():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PyQt6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def test_dialog_keeps_draft_private_and_drops_stale_results(qt, engine, monkeypatch):
    from xmeltunnel.ui.backups import BackupsDialog
    jobs = []

    def fake(selection):
        job = backup_probe.Probe(selection, {})
        jobs.append(job)
        return job

    monkeypatch.setattr(engine, "check_backups", fake)
    dlg = BackupsDialog(None, engine, "a")
    dlg.second.setCurrentIndex(dlg.second.findData("d"))
    dlg.test.click()
    dlg.test.click()
    assert len(jobs) == 1 and jobs[0].selection == ("a", "b", "d")
    dlg.first.setCurrentIndex(dlg.first.findData("c"))
    assert jobs[0].cancel.is_set()
    jobs[0].done.set()
    dlg.finish_probe()
    assert all(l.text() == "—" for l in dlg.status)
    dlg.test.click()
    jobs[1].results = {"a": "timeout", "c": 23, "d": 32}
    jobs[1].done.set()
    dlg.finish_probe()
    assert "23" in dlg.status[1].text() and "32" in dlg.status[2].text()
    assert engine.cfg["vpn_backups"]["a"] == ["b", "c"]
    dlg.reject()
    assert not dlg.poll.isActive()


def test_history_filters_and_clear(qt, engine, monkeypatch):
    from xmeltunnel.ui import events
    from xmeltunnel import i18n

    assert set(events.EVENTS) == diagnostics.KINDS
    assert set(events.REASONS) == diagnostics.CAUSES - {""}
    assert all(text in i18n.RU for values in events.EVENTS.values() for text in values)
    engine.journal.record("resume", "network")
    engine.journal.record("failed", "vpn", "a", reason="timeout")
    engine.journal.record("switch", "vpn", "a", "a", "b")
    dlg = events.EventsDialog(None, engine)
    assert dlg.table.rowCount() == 3 and "Node a → Node b" in dlg.title.text()
    for idx, kinds in [(1, ["switch"]), (2, ["switch", "failed"]), (3, ["resume"])]:
        dlg.mode.setCurrentIndex(idx)
        assert [e.kind for e in dlg.rows] == kinds
    monkeypatch.setattr(events, "confirm", lambda *a, **k: False)
    dlg.clear_all()
    assert dlg.table.rowCount() == 1
    monkeypatch.setattr(events, "confirm", lambda *a, **k: True)
    dlg.clear_all()
    assert not engine.journal.snapshot()[1] and dlg.table.rowCount() == 0
    dlg.reject()
    assert not dlg.timer.isActive()
