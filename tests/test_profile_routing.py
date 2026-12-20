"""Per-profile VPN selection, activity, and regression cases from the 0.3.1 audit."""
from __future__ import annotations

import copy
import os
import threading
from types import SimpleNamespace

import pytest

from xmeltunnel import activity, conflicts, core, monitor, profiles, routing, servers


def node(sid):
    return {"id": sid, "sub": "one-subscription", "name": sid, "country": "DE", "protocol": "http",
            "host": "localhost", "outbound": {"type": "http", "server": "127.0.0.1", "server_port": 9000}}


def profile(pid, lines, pin="", target="vpn"):
    return profiles.normalize({"id": pid, "name": pid, "target": target, "enabled": True,
                               "entries": lines, "vpn_server": pin})


@pytest.fixture
def config():
    cfg = copy.deepcopy(core.DEFAULTS)
    cfg.update(vpn_source="servers", vpn_server="a", servers=[node("a"), node("b"), node("c")],
               profiles=[profile("general", ["browse.exe", "music.test"]),
                         profile("player", ["player.exe", "music.test"], "b"),
                         profile("video", ["video.test"], "c")])
    return cfg


def test_pins_persist_and_keep_global_selection(config, tmp_path):
    path = str(tmp_path / "profile.json")
    core.save_config(config, path)
    cfg = core.load_config(path)
    assert cfg["vpn_server"] == "a"
    assert cfg["profiles"][1]["vpn_server"] == "b"
    conf = routing.build_config(cfg, "", "LAN", None)
    rules = conf["route"]["rules"]
    assert {"process_name": ["player.exe"], "outbound": "srv-b"} in rules
    assert {"domain_suffix": ["video.test"], "outbound": "srv-c"} in rules
    assert [r["outbound"] for r in rules if "music.test" in r.get("domain_suffix", [])] == ["srv-b", "vpn"]
    assert any("video.test" in r.get("domain_suffix", []) and r["server"] == "fakeip"
               for r in conf["dns"]["rules"])


def test_pins_do_not_change_auto_pool(config):
    config.update(vpn_server="auto", server_checks={"a": {"ms": 10}})
    config["servers"].append(node("a"))
    config["profiles"].append(profile("also", ["other.exe"], "b"))
    out = routing.vpn_outbounds(config, "LAN")
    assert [x["tag"] for x in out] == ["srv-a", "vpn", "srv-b", "srv-c"]
    assert out[1]["outbounds"] == ["srv-a"]
    assert routing.connection_server({"chains": ["vpn", "srv-a"]}, config) == "a"
    assert routing.connection_path({"chains": ["srv-c"]}) == "vpn"
    assert routing.connection_server({"chains": ["srv-c"]}, config) == "c"


def test_reuse_selected_and_disable_pin(config):
    config["profiles"][1]["vpn_server"] = "a"
    config["profiles"][2]["enabled"] = False
    conf = routing.build_config(config, "", "LAN", None)
    assert [o["tag"] for o in conf["outbounds"]] == ["direct", "vpn", "server"]
    assert {"process_name": ["player.exe"], "outbound": "vpn"} in conf["route"]["rules"]
    assert "vpn_server" not in profile("direct", ["music.test"], "a", "direct")


@pytest.mark.parametrize("adapter", [True, False])
def test_unavailable_pins_fail_closed(config, adapter):
    config["servers"].pop(1)
    if adapter:
        config["vpn_source"] = "adapter"
    conf = routing.build_config(config, "", "LAN", "Other VPN" if adapter else None)
    rules = conf["route"]["rules"]
    assert {"process_name": ["player.exe"], "action": "reject"} in rules
    assert {"process_name": ["browse.exe"], "outbound": "vpn"} in rules
    assert {"domain_suffix": ["video.test"], **({"action": "reject"} if adapter else {"outbound": "srv-c"})} in rules


def test_priority_and_endpoint(config):
    config["profiles"].extend([profile("block", ["ads.test"], target="block"),
                               profile("lan", ["lan.exe"], target="direct"),
                               profile("folder", [r"C:\Games", "192.0.2.0/24", "list:ru"], "b")])
    config["servers"][1]["outbound"]["type"] = "wireguard"
    conf = servers.place_endpoints(routing.build_config(config, "", "LAN", None, {"geosite-category-ru": "ru.srs"}))
    assert [o["tag"] for o in conf["endpoints"]] == ["srv-b"]
    rules = conf["route"]["rules"]
    assert rules.index({"process_name": ["lan.exe"], "outbound": "direct"}) < rules.index(
        {"process_name": ["player.exe"], "outbound": "srv-b"})
    for key in ("process_path_regex", "ip_cidr", "rule_set"):
        assert any(key in r and r.get("outbound") == "srv-b" for r in rules)


def conn(cid="1", program="player.exe", host="music.test", tag="srv-b"):
    return {"id": cid, "chains": [tag], "rule": "domain_suffix=" + host,
            "metadata": {"host": host, "processPath": "C:\\Games\\" + program}}


def test_activity_shows_observed_paths_and_folder(config):
    config["profiles"].append(profile("games", [r"C:\Games"], target="direct"))
    apps = core.scan(config, {}, [(1, r"C:\Games\player.exe")], [], tun=True)
    extra = activity.attach(config, apps, [conn(), conn("2", tag="direct"),
                                          conn("3", "browser.exe", "cdn.video.test", "srv-c")])
    assert apps["player", 0]["routes"] == {("vpn", "b"), ("direct", "")}
    assert apps["games", 0]["pids"] == {1}
    assert extra["video"]["browser.exe"] == {("vpn", "c")}
    assert activity.matching_profile(conn(), config)["id"] == "player"
    assert activity.matching_profile(conn(tag="vpn"), config)["id"] == "general"


def test_exact_executable_path_does_not_match_another_installation(config):
    config["profiles"] = [profile("exact", [r"C:\Games\player.exe"], "b")]
    rule = next(r for r in routing.build_config(config, "", "LAN", None)["route"]["rules"]
                if "process_path_regex" in r)
    assert rule["process_path_regex"][0].endswith("player\\.exe$")
    procs = [(1, r"C:\Games\Player.exe"), (2, r"C:\Other\Player.exe")]
    assert core.scan(config, {}, procs, [], tun=True)["exact", 0]["pids"] == {1}
    assert activity.matches(config["profiles"][0], conn())


def test_presets_grouped_once():
    groups = [pid for _, ids in profiles.PRESET_GROUPS for pid in ids]
    assert len(groups) == len(set(groups))
    assert set(groups) == {p["id"] for p in profiles.PRESETS}


def test_latest_change_wins_during_start(config):
    engine = core.Engine(config)
    started, release, done = threading.Event(), threading.Event(), threading.Event()
    calls = []

    def slow():
        started.set()
        release.wait(3)
        calls.append("start")

    def finish():
        calls.append("latest")
        done.set()

    engine._route_bg(slow)
    assert started.wait(2)
    engine._route_bg(lambda: calls.append("intermediate"))
    engine._route_bg(finish)
    release.set()
    assert done.wait(3)
    assert calls == ["start", "latest"]


@pytest.fixture(scope="module")
def qt():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PyQt6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def test_group_removal_and_reparenting(qt, config, monkeypatch):
    from PyQt6.QtGui import QIcon
    from xmeltunnel.ui.connections_dialog import ConnectionsDialog
    engine = SimpleNamespace(cfg=config, state={"route": {"status": "running"}}, connections=lambda: [])
    monkeypatch.setattr(ConnectionsDialog, "icon_for", lambda self, path: QIcon())
    dialog = ConnectionsDialog(None, engine)
    dialog.take([conn(), conn("2", "old.exe")])
    assert not dialog._rows
    dialog.tree.expandAll()
    assert len(dialog._rows) == 2
    dialog.take([conn(program="other.exe")])
    dialog.tree.expandAll()
    assert dialog._rows["1"].parent() is dialog._groups["other.exe"]
    dialog.take([])
    assert not dialog._groups and not dialog._rows
    dialog.reject()


def test_picker_edit_and_status(qt, config):
    from xmeltunnel.ui.dialogs import ProfileDialog
    from xmeltunnel.ui.app import app_state
    saved = []
    editor = ProfileDialog(None, SimpleNamespace(cfg=config, upsert_profile=saved.append), config["profiles"][1])
    assert editor.node.currentData() == "b"
    editor.node.setCurrentIndex(editor.node.findData("c"))
    editor.on_save()
    assert saved[0]["vpn_server"] == "c" and config["vpn_server"] == "a"
    a = {"pids": {13}, "routes": {("vpn", "c")}, "via": 0, "direct": 0}
    label, level = app_state(a, True, "vpn", {"c": "Oslo"}, "c")
    assert "Oslo" in label and level == "ok"
    a["routes"].add(("direct", ""))
    assert app_state(a, True, "vpn", {}, "c")[1] == "warn"


def test_collapsed_group_keeps_fresh_data(qt, config, monkeypatch):
    from PyQt6.QtGui import QIcon
    from xmeltunnel.ui.connections_dialog import ConnectionsDialog, C_PATH, C_WHY, C_NAME, C_TRAFFIC
    engine = SimpleNamespace(cfg=config, state={"route": {"status": "running"}}, connections=lambda: [])
    monkeypatch.setattr(ConnectionsDialog, "icon_for", lambda self, path: QIcon())
    dialog = ConnectionsDialog(None, engine)
    dialog.take([conn()], 100)
    dialog.tree.expandAll()
    item = dialog._rows["1"]
    assert item.text(C_WHY) == "player"
    dialog.tree.collapseAll()
    changed = dict(conn(host="test.invalid", tag="srv-c"), download=200)
    dialog.take([changed], 102)
    assert dialog._speed["1"] == (100, 0)
    dialog.tree.expandAll()
    assert item.text(C_NAME) == "test.invalid"
    assert item.text(C_PATH).endswith(" · c") and item.keys[C_TRAFFIC] == 200
    dialog.search.setText("absent.invalid")
    assert not dialog._rows and not dialog._groups
    dialog.search.clear()
    dialog.tree.expandAll()
    assert dialog._rows["1"].keys[C_TRAFFIC] == 200
    dialog.reject()


def test_server_filters_and_sorting_never_retarget_selection(qt, config):
    from PyQt6.QtCore import Qt
    from xmeltunnel.ui.servers_dialog import ServersDialog
    config["ping_auto"] = False
    config["servers"][1]["name"] = "Special"
    engine = core.Engine(config)
    d = ServersDialog(None, engine)
    d.table.selectRow(0)
    d.search.setText("Special")
    d.filter_rows()
    assert not d._selected_ids()
    assert d._shown == 1
    d.table.sortItems(2, Qt.SortOrder.DescendingOrder)
    visible = [d.table.item(i, 0).sid for i in range(3) if not d.table.isRowHidden(i)]
    assert visible == ["b"]
    config["traffic"] = {"srv:b": 123}
    d.tick()
    assert next(item.key for marker, item in d._traffic_items if marker.sid == "b") == -123
    config["servers"] = [node("x"), node("z")]
    d.tick()
    assert d._shown == 0 and not d._selected_ids()
    d.search.clear()
    d.filter_rows()
    assert d._shown == 2 and not any(d.table.isRowHidden(i) for i in range(2))
    d.reject()


def test_basename_handles_protected_processes(config):
    config["profiles"] = [profiles.normalize(profiles.preset("chatgpt")),
                          profile("folder", [r"C:\Games"], target="direct")]
    apps = core.scan(config, {}, [(57, "ChatGPT.exe")], [], tun=True)
    assert apps["chatgpt", 0]["pids"] == {57}
    assert not apps["folder", 0]["pids"]


def test_stale_cleanup_limits_candidates_to_own_tunnels(config, monkeypatch):
    removed = []
    config["server"] = "my-server"
    mark = f"127.0.0.1:{config['local_proxy_port']}:127.0.0.1:{config['remote_proxy_port']}"
    proxy = os.path.join(core.data_dir(), "routing", "server-proxy.json")
    commands = {1: ["ssh.exe", "-N", "-L", mark, "my-server"],
                2: ["ssh.exe", "-N", "-L", mark, "another-server"],
                3: ["sing-box.exe", "-c", proxy],
                4: ["sing-box.exe", "-c", "another/server-proxy.json"]}

    def fake_process(pid):
        return SimpleNamespace(name=lambda: commands[pid][0], exe=lambda: routing.sing_box_path(core.data_dir()),
                               cmdline=lambda: commands[pid], pid=pid, kill=lambda: removed.append(pid))

    monkeypatch.setattr(core.processes, "quick_list", lambda names: [(i, args[0]) for i, args in commands.items()])
    monkeypatch.setattr(core.psutil, "Process", fake_process)
    core.kill_stale_tunnels(config)
    assert removed == [1, 3]


def test_closed_dialogs_stop_timers(qt, config):
    from xmeltunnel.ui.inspection import NetworkMonitor
    from xmeltunnel.ui.servers_dialog import ServersDialog
    engine = core.Engine(config)
    for cls in (ServersDialog, NetworkMonitor):
        dialog = cls(None, engine)
        dialog.reject()
        assert not dialog.timer.isActive()


def test_overlap_scope_and_specificity(config):
    config["profiles"] = [
        profile("apps", ["media.example.org", "notexample.org", "Player.exe", r"C:\Test\bin\App.exe",
                         r"D:\Games\Studio", "192.0.2.3", "list:ru", "other.exe"], "b"),
        profile("local", ["example.org", r"c:\test", r"d:\games", "192.0.2.0/24", "LIST:RU",
                          r"C:\Tools\PLAYER.exe", r"D:\Games2\Other.exe"], target="direct"),
        profile("disabled", ["example.org"], target="block"),
        profile("pac", ["other.exe"], target="server")]
    config["profiles"][2]["enabled"] = False
    hits = conflicts.find(config)
    assert all((h.winner, h.other) == ("local", "apps") for h in hits)
    assert {h.entry for h in hits} == {"media.example.org", r"C:\Test\bin\App.exe", "D:\\Games\\Studio\\",
                                       "192.0.2.3/32", "list:ru", r"C:\Tools\PLAYER.exe", r"D:\Games2\Other.exe"}
    assert not any(h.entry == "notexample.org" for h in hits)


def test_same_route_does_not_warn_and_draft_preserves_order(config):
    config["profiles"] = [profile("first", ["x.test"], "a"), profile("second", ["x.test"], "a"),
                          profile("general", ["x.test"])]
    assert not conflicts.find(config)
    draft = profile("first", ["x.test"], "b")
    hits = conflicts.find(config, draft)
    assert [(h.winner, h.other) for h in hits] == [("first", "second"), ("first", "general")]
    assert not conflicts.find(config)
    config["profiles"].append(profile("deny", ["x.test"], target="block"))
    assert {h.winner for h in conflicts.find(config, draft)} == {"deny"}


def test_missing_pin_is_rejected_at_its_own_priority(config):
    config["profiles"] = [profile("missing", ["x.test"], "gone"), profile("ok", ["x.test"], "a")]
    assert [h.winner for h in conflicts.find(config)] == ["missing"]
    config["profiles"].append(profile("local", ["x.test"], target="direct"))
    assert {h.winner for h in conflicts.find(config)} == {"local"}
    config["profiles"] = [profile("deny", ["x.test"], target="block"), config["profiles"][0]]
    assert not conflicts.find(config)


def test_editor_quick_save_and_preview(qt, config):
    from xmeltunnel.ui.dialogs import ProfileDialog
    from xmeltunnel.ui.overlaps import OverlapsDialog
    saved = []
    editor = ProfileDialog(None, SimpleNamespace(cfg=config, upsert_profile=saved.append), config["profiles"][2])
    editor.entries.setPlainText("player.exe")
    editor.on_save()
    assert not saved and editor.err.text() and editor.overlaps[0].winner == "player"
    detail = OverlapsDialog(None, config, editor.overlaps)
    detail.edit(editor.overlaps[0].winner)
    assert detail.edit_id == "player"
    editor.on_save()
    assert saved[0]["entries"] == ["player.exe"]


def test_add_from_connections_reviews_conflicts(qt, config, monkeypatch):
    from xmeltunnel.ui.connections_dialog import ConnectionsDialog
    from xmeltunnel.ui.dialogs import ProfileDialog
    engine = core.Engine(config)
    monkeypatch.setattr(engine, "add_entry", lambda *_: pytest.fail("conflicting entry added silently"))
    previews = []
    monkeypatch.setattr(ProfileDialog, "exec", lambda d: previews.append(d.overlaps))
    dialog = ConnectionsDialog(None, engine)
    dialog.add_to("video", "player.exe")
    assert previews[0][0].winner == "player" and config["profiles"][2]["entries"] == ["video.test"]
    dialog.reject()


def test_node_monitor_rates_scope_and_close(config, monkeypatch):
    m = monitor.NodeMonitor()
    calls = []
    jobs = []
    monkeypatch.setattr(monitor.threading, "Thread", lambda target, args, daemon:
                        SimpleNamespace(start=lambda: jobs.append(lambda: target(*args))))
    monkeypatch.setattr(monitor.pinger, "_delay", lambda port, tag, url: calls.append((tag, url)) or 71)
    config["servers"].append(node("d"))
    counts = {"srv:a": 1, "srv:b": 2}
    m.publish(config, 100, counts, {})
    assert m.snapshot()[1]["srv:b"] == (2, None, None) and not jobs
    m.set_visible(True)
    m.publish(config, 102, counts, {"srv:b:up": 12, "srv:b:down": 26})
    assert m.snapshot()[1]["srv:b"] == (2, 13, 6)
    assert len(jobs) == 2
    jobs[0]()
    assert m.snapshot()[2]["b"][-1][1] == 71
    m.publish(config, 104, counts, {})
    assert len(jobs) == 2 and m.snapshot()[1]["srv:b"] == (2, 0, 0)
    m.set_visible(False)
    jobs[1]()
    assert calls == [("srv-b", routing.LIVE_URL), ("srv-c", routing.LIVE_URL)]
    assert not m.snapshot()[2]
    m.stopped()
    assert m.snapshot() == (0, {}, {})


def test_node_monitor_auto_selection_bounded_and_fair(config, monkeypatch):
    config.update(vpn_server="auto")
    config["servers"].append(node("unused"))
    counts = {"srv:a": 3, "srv:gone": 1}
    assert monitor.targets(config, counts) == {"a", "b", "c"}
    m = monitor.NodeMonitor()
    m.set_visible(True)
    jobs = []
    monkeypatch.setattr(monitor.threading, "Thread", lambda target, args, daemon:
                        SimpleNamespace(start=lambda: jobs.append(args)))
    monkeypatch.setattr(monitor.pinger, "_delay", lambda *_: 44)
    m.publish(config, 100, counts, {})
    m.publish(config, 102, counts, {})
    assert [job[0] for job in jobs] == ["a", "b"]
    m._probe(*jobs[0])
    m.publish(config, 104, counts, {})
    assert jobs[2][0] == "c"
    m.stopped()
    m._probe(*jobs[1])
    assert not m.snapshot()[2]
    config["vpn_source"] = "adapter"
    assert not monitor.targets(config, counts)


@pytest.mark.parametrize("code,miss", [(504, True), (404, False)])
def test_node_probe_distinguishes_unavailable_api(config, monkeypatch, code, miss):
    import urllib.error
    def fail(*args):
        raise urllib.error.HTTPError("http://localhost/", code, "test", {}, None)
    monkeypatch.setattr(monitor.pinger, "_delay", fail)
    m = monitor.NodeMonitor()
    m.set_visible(True)
    m._due["b"] = 20
    m._probe("b", m._epoch)
    data = m.snapshot()[2]
    assert bool(data) == miss
    if miss:
        assert data["b"][-1][1] is None


def test_monitor_drilldown_and_stale_state(qt, config, monkeypatch):
    import time
    from xmeltunnel.ui.inspection import NetworkMonitor
    from xmeltunnel.ui.connections_dialog import ConnectionsDialog
    engine = core.Engine(config)
    engine._route_set(status="running")
    now = time.monotonic()
    engine._sampled_at = now
    engine._connections = [conn(), conn("2", tag="vpn"), conn("3", tag="srv-c")]
    engine.nodes.publish(config, now, {"srv:b": 1}, {})
    engine.nodes._history = {"b": [(now - 301, 98), (now - 17, None), (now, 52)]}
    view = NetworkMonitor(None, engine)
    view.show()
    assert engine.nodes._visible
    view.table.setCurrentCell(1, 0)
    assert view.selected() == "srv:b" and len(view.chart.samples) == 2
    filtered = []
    def visit(dialog):
        filtered.extend(c["id"] for c in dialog.visible())
        dialog.reject()
    monkeypatch.setattr(ConnectionsDialog, "exec", visit)
    view.open_connections()
    assert filtered == ["1"]
    config["servers"] = [node("a"), node("c")]
    view.refresh()
    assert view.rows["srv:b"][2] and view.editable and not view.chart.samples
    engine._route_set(status="off")
    view.refresh()
    assert not view.fresh and not engine.connections() and not engine.nodes.snapshot()[2]
    view.reject()
    assert not engine.nodes._visible


def test_ping_history_resets_on_server_change(config, monkeypatch):
    engine = core.Engine(config)
    path = [("port", "a")]
    def change(_):
        if path[0][1] == "b":
            engine.running = False
        path[0] = ("port", "b")
    monkeypatch.setattr(core.time, "sleep", change)
    monkeypatch.setattr(routing, "measure_latency", lambda _port: 23 if path[0][1] == "a" else 61)
    engine._live_ping("vpn_ping", lambda: path[0])
    assert [ms for _, ms in engine.network_snapshot()[1]["vpn_ping"]] == [61]


def test_traffic_sampler_counts_idle_and_ignores_checks(config, monkeypatch):
    import io
    import json
    import urllib.request
    engine = core.Engine(config)
    engine._route_set(status="running")
    ticks = iter([100, 102])
    calls = []

    def sample(*args, **kwargs):
        calls.append(True)
        connections = [dict(conn(), download=100 * len(calls), upload=20 * len(calls)),
                       dict(conn("idle"), download=0, upload=0),
                       dict(conn("probe", tag="vpn"), rule="inbound=check-vpn", download=999)]
        return io.BytesIO(json.dumps({"connections": connections}).encode())

    def wait(seconds):
        if len(calls) == 2:
            engine.running = False

    monkeypatch.setattr(urllib.request, "build_opener", lambda *_: SimpleNamespace(open=sample))
    monkeypatch.setattr(core, "time", SimpleNamespace(sleep=wait, time=lambda: 20, monotonic=lambda: next(ticks)))
    engine._traffic_counter()
    _, counts, _ = engine.nodes.snapshot()
    assert counts == {"vpn": (2, 50, 10), "srv:b": (2, 50, 10)}
    assert engine.cfg["traffic"]["srv:b:down"] == 200 and engine.cfg["traffic"]["vpn:up"] == 40
    assert {c["id"] for c in engine._connections} == {"1", "idle"}
