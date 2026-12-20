"""Route prediction, local rule-set reader, adaptive overview and live filters."""
import copy
import json
import os
import shutil
import socket
import subprocess
import threading
import time
from pathlib import Path

import pytest

from xmeltunnel import core, profiles, route_preview as preview, routing


def profile(pid, target, *entries, pin=""):
    return profiles.normalize(dict(id=pid, name=pid, target=target, enabled=True, entries=list(entries), vpn_server=pin))


@pytest.fixture
def cfg():
    cfg = copy.deepcopy(core.DEFAULTS)
    cfg.update(vpn_source="servers", vpn_server="one", route_default="vpn", route_enabled=True,
               servers=[dict(id=sid, name=sid, country="FI", protocol="http", host="demo.invalid",
                             outbound=dict(type="http", server="127.0.0.1", server_port=9000))
                        for sid in ("one", "two")],
               profiles=[profile("player", "vpn", "player.exe", "music.test", pin="two"),
                         profile("browser", "vpn", "web.exe", "play.example.org"),
                         profile("local", "direct", "example.org", "192.0.2.0/24", r"C:\Games"),
                         profile("deny", "block", "ads.example.org")])
    return cfg


def test_query_normalization_and_live_filter():
    query = preview.Query.parse("PLAYER.EXE", "https://Play.Example.ORG:8443/path?q=value#anchor")
    assert query == preview.Query("player.exe", "play.example.org")
    metadata = dict(host="play.example.org.", processPath=r"C:\Tools\Player.exe", destinationIP="192.0.2.1")
    assert query.accepts({"metadata": metadata})
    assert not query.accepts({"metadata": dict(metadata, host="other.test")})
    assert not query.accepts({"metadata": dict(metadata, processPath="other.exe")})
    assert not preview.Query.parse("D:/Tools/Player.exe").accepts({"metadata": metadata})
    assert preview.Query.parse(site="192.0.2.1:443").accepts({"metadata": metadata})
    assert preview.Query.parse(site="пример.рф").host == "xn--e1afmkfd.xn--p1ai"
    assert preview.Query.parse(site="[2001:db8::1]:443").host == "2001:db8::1"


@pytest.mark.parametrize("site", ["-x", "http://a:b@host.test", "file:///test", "bad host", "999.1.1.1", "[bad"])
def test_query_rejects_bad_site(site):
    with pytest.raises(ValueError):
        preview.Query.parse(site=site)


@pytest.mark.parametrize("program,site,action,pid", [
    ("player.exe", "play.example.org", "direct", "local"),
    ("player.exe", "ads.example.org", "block", "deny"),
    ("player.exe", "other.test", "vpn", "player"),
    ("web.exe", "music.test", "vpn", "player"),
    ("", "notexample.org", "vpn", ""),
    (r"C:\Games\Player.exe", "", "direct", "local"),
    (r"C:\Games2\Player.exe", "", "vpn", "player"),
    ("", "192.0.2.21", "direct", "local"),
    ("", "192.168.10.1", "direct", ""),
    ("", "fd00::1", "direct", ""),
    ("", "2001:db8::1", "block", ""),
    ("", "198.18.0.2", "unknown", ""),
])
def test_prediction_without_dns(cfg, program, site, action, pid, monkeypatch):
    monkeypatch.setattr(socket, "getaddrinfo", lambda *_: pytest.fail("unexpected DNS"))
    monkeypatch.setattr(socket, "gethostbyname", lambda *_: pytest.fail("unexpected DNS"))
    result = preview.predict(cfg, preview.Query.parse(program, site), "")
    assert (result.first.target, result.first.profile) == (action, pid)
    if pid == "player":
        assert result.first.sid == "two"
    if site == "play.example.org":
        assert result.other.profile == "player"
    if site == "notexample.org":
        assert result.ip_dependent


def test_missing_pin_auto_main_and_disabled(cfg):
    query = preview.Query.parse("player.exe")
    cfg.update(servers=cfg["servers"][:1], vpn_server="auto")
    result = preview.predict(cfg, query, "")
    assert result.path_dependent and result.first.target == "block" and result.first.reason == "pin"
    cfg["profiles"][0]["enabled"] = False
    result = preview.predict(cfg, query, "")
    assert result.first.target == "vpn" and not result.first.sid
    cfg.update(vpn_source="adapter")
    assert preview.predict(cfg, query, "").first.reason == "vpn"
    assert preview.predict(cfg, query, "", adapter="demo").first.target == "vpn"


def test_personal_server_pac_and_transport(cfg):
    cfg["profiles"].append(profile("personal", "server", "music.test"))
    query = preview.Query.parse(site="music.test")
    cfg["server"] = "demo@192.0.2.55"
    result = preview.predict(cfg, query, "")
    assert result.pac == "personal" and result.first.sid == "two"
    cfg["ss_key"] = "demo"
    assert preview.predict(cfg, query, "").first.profile == "personal"
    cfg["require_vpn"] = True
    result = preview.predict(cfg, preview.Query.parse(site="192.0.2.55"), "")
    assert result.first.reason == "transport" and result.first.target == "vpn"


def test_list_status_and_cancel(cfg):
    cfg["profiles"] = [profile("local", "direct", "list:ru"), profile("browser", "vpn", "web.exe")]
    query = preview.Query.parse("web.exe", "example.ru")
    result = preview.predict(cfg, query, "", lookup=lambda *_: True)
    assert result.first.entry == "list:ru" and result.other.profile == "browser" and not result.ip_dependent
    assert preview.predict(cfg, query, "", cancelled=lambda: True) is None

    def missing(*_):
        raise FileNotFoundError
    result = preview.predict(cfg, query, "", lookup=missing)
    assert result.incomplete == ("ru",) and result.first.profile == "browser"


def test_offline_binary_lists(cfg, tmp_path):
    exe = os.environ.get("XMELTUNNEL_TEST_SING_BOX")
    if not exe:
        pytest.skip("Optional pinned sing-box fixture")
    assert routing.file_sha256(exe) == routing.SING_BOX_EXE_SHA256
    data = str(tmp_path)
    shutil.copyfile(exe, routing.sing_box_path(data))
    cfg["profiles"] = [profile("list", "direct", "list:ru")]
    for tag, rule in (("geosite-category-ru", {"domain_suffix": ["regional.invalid"]}),
                      ("geoip-ru", {"ip_cidr": ["192.0.2.0/24"]})):
        source = tmp_path / "rule.json"
        source.write_text(json.dumps({"version": 3, "rules": [rule]}), encoding="utf-8")
        output = Path(routing.lists_dir(data)) / (tag + ".srs")
        subprocess.run([exe, "rule-set", "compile", str(source), "-o", str(output)],
                       creationflags=routing.NO_WINDOW, timeout=5, check=True)
    for site, hit in (("a.regional.invalid", True), ("other.invalid", False), ("192.0.2.50", True), ("1.1.1.1", False)):
        result = preview.predict(cfg, preview.Query.parse(site=site), data)
        assert not result.incomplete and (result.first.entry == "list:ru") == hit


@pytest.fixture
def window(cfg, monkeypatch, tmp_path):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PyQt6.QtWidgets import QApplication
    from xmeltunnel.ui.app import MainWindow
    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(core, "data_dir", lambda: str(tmp_path))
    engine = core.Engine(cfg)
    monkeypatch.setattr(engine, "save", lambda: core.save_config(cfg, str(tmp_path / "conf.json")))
    engine.state["route"]["status"] = "running"
    w = MainWindow(engine)
    w.show()
    app.processEvents()
    yield w
    w.hide()
    w.deleteLater()
    app.processEvents()


def test_exit_status_retains_last_verified_after_failure(window):
    engine = window.engine
    route = engine.state["route"]
    route["checks"]["vpn"] = ("192.0.2.5", "FI")
    route["last_exits"]["vpn"] = ("192.0.2.5", "FI", 1700000000)
    window.tools.setCurrentIndex(1)
    window.refresh()
    assert "192.0.2.5" in window.route.pills["vpn"]._text
    note = window.route.exit_notes["vpn"]
    assert note.isVisible() and "192.0.2.5" in note.toolTip()
    engine.cfg["traffic"] = {"vpn": 300, "vpn:down": 220, "vpn:up": 80}
    engine._route_set(checks={"vpn": ("TimeoutError", None)})
    window.refresh()
    assert "192.0.2.5" in note.text() and window.route.pills["vpn"]._level == "down"
    assert "↓" in note.text() and "↑" in note.text()
    engine._route_set(status="off")
    window.refresh()
    assert "192.0.2.5" in note.text() and window.route.pills["vpn"]._level == "unknown"


def test_connection_opens_filled_checker(window, monkeypatch):
    from PyQt6.QtCore import QTimer
    from PyQt6.QtTest import QTest
    from xmeltunnel.ui.connections_dialog import ConnectionsDialog
    engine = window.engine
    conn = {"id": "test", "chains": ["srv-two"],
            "metadata": {"host": "music.test", "processPath": r"C:\Demo\Player.exe"}}
    engine._connections = [conn]
    engine._sampled_at = time.monotonic()
    def choose(dialog):
        dialog.take([conn])
        dialog.tree.expandAll()
        root = dialog.tree.topLevelItem(0)
        child = root.child(0)
        dialog.tree.setCurrentItem(child)
        assert dialog.b_route.isEnabled()
        dialog.b_route.click()
    monkeypatch.setattr(ConnectionsDialog, "exec", choose)
    window.inspect_connections()
    assert window.tools.currentIndex() == 0
    assert window.checker.program.text() == r"c:\demo\player.exe" and window.checker.site.text() == "music.test"
    for _ in range(60):
        QTest.qWait(20)
        if window.checker.result:
            break
    assert window.checker.result.first.sid == "two"


def test_connection_query_fallback():
    from xmeltunnel.ui.connections_dialog import ConnectionsDialog
    conn = {"metadata": {"host": "пример.рф", "destinationIP": "192.0.2.5",
                         "processPath": r"C:\Demo\Player.exe"}}
    query = ConnectionsDialog.query_for("conn", [conn])
    assert query.host == "xn--e1afmkfd.xn--p1ai" and query.accepts(conn)
    assert ConnectionsDialog.query_for("group", [conn]).program == "player.exe"
    conn["metadata"]["host"] = "?"
    conn["metadata"]["processPath"] = "unknown"
    assert ConnectionsDialog.query_for("conn", [conn]).host == "192.0.2.5"
    assert ConnectionsDialog.query_for("group", [conn]) is None


def test_layout_selection_is_stable_and_saved(window, cfg, tmp_path):
    assert window.network.isVisible() and not window.personal.isVisible()
    cfg.update(server="demo@example.invalid", server_enabled=False)
    window.refresh()
    assert window.personal.isVisible() and window.tools.currentIndex() == 1
    window.tools.setCurrentIndex(0)
    window.engine.state["route"]["status"] = "error"
    window.refresh()
    assert window.personal.isVisible() and window.tools.currentIndex() == 0
    window.mode.setCurrentIndex(window.mode.findData("vpn"))
    assert not window.personal.isVisible()
    assert core.load_config(str(tmp_path / "conf.json"))["overview_mode"] == "vpn"
    window.resize(980, 560)
    from PyQt6.QtWidgets import QApplication
    QApplication.processEvents()
    assert window.pages["overview"].horizontalScrollBar().maximum() == 0
    assert window.pages["overview"].verticalScrollBar().maximum() > 0


def test_route_check_late_result_and_live_data(window, monkeypatch):
    from PyQt6.QtTest import QTest
    from xmeltunnel.ui.connections_dialog import ConnectionsDialog
    from PyQt6.QtGui import QIcon
    monkeypatch.setattr(ConnectionsDialog, "icon_for", lambda *_: QIcon())
    release, busy = threading.Event(), threading.Event()
    real = preview.predict

    def slow(cfg, query, *args, **kw):
        if query.host == "slow.invalid":
            busy.set()
            release.wait(3)
            return real(cfg, query, "", adapter="test")
        return real(cfg, query, *args, **kw)

    monkeypatch.setattr(preview, "predict", slow)
    engine, panel = window.engine, window.checker
    engine._sampled_at = time.monotonic()
    engine._connections = [dict(id=str(n), chains=["direct"], metadata=dict(host=host, processPath=program))
                           for n, (host, program) in enumerate([("play.example.org", "player.exe"),
                               ("play.example.org", "web.exe"), ("another.invalid", "player.exe")])]
    panel.site.setText("slow.invalid")
    panel.start()
    assert busy.wait(1)
    panel.program.setText("player.exe")
    panel.site.setText("play.example.org")
    release.set()
    for _ in range(100):
        QTest.qWait(20)
        if panel.result:
            break
    assert panel.result.first.profile == "local" and panel.live.isVisible()
    filtered = []

    def inspect(dialog):
        filtered.extend(c["id"] for c in dialog.visible())
        dialog.reject()

    monkeypatch.setattr(ConnectionsDialog, "exec", inspect)
    panel.open_live()
    assert filtered == ["0"] and panel.difference.isHidden()
    engine._connections = [dict(engine._connections[0], chains=["srv-two"])]
    panel.observe()
    assert panel.difference.isVisible()
    engine._connections = []
    panel.observe()
    assert panel._last and panel._last in panel.observed.text() and panel.live.isHidden()
    panel.site.clear()
    assert not panel._last


def test_overview_reuses_samples_and_filters_server(window, monkeypatch):
    from xmeltunnel.ui.connections_dialog import ConnectionsDialog
    engine = window.engine
    now = time.monotonic()
    engine._network_rates.append((now, 100, 50))
    engine.nodes.publish(engine.cfg, now, {"vpn": 6, "srv:one": 5, "srv:two": 1, "direct": 2}, {})
    window.refresh()
    summary = window.network
    assert "8" in summary.count.text() and not engine.nodes._visible
    seen = []

    def inspect(dialog):
        seen.append((dialog.path.currentData(), dialog.path.currentText()))
        dialog.reject()

    monkeypatch.setattr(ConnectionsDialog, "exec", inspect)
    summary.lines[1][1].click()
    assert seen == [("srv:two", "VPN · two")]
    engine.nodes._sample = now - 60, {}
    window.refresh()
    assert not summary.count.text() and summary.hint.isVisible()
