"""Read-only views for cached rule lists and live network measurements."""

from __future__ import annotations

import json
import subprocess
import tempfile
import time
from pathlib import Path
from statistics import median

from PyQt6.QtCore import QTimer
from PyQt6.QtWidgets import (QComboBox, QLabel, QLineEdit, QPlainTextEdit, QPushButton, QVBoxLayout)

from xmeltunnel import core, routing
from xmeltunnel.i18n import tr
from xmeltunnel.sharing import fmt_bytes
from xmeltunnel.ui.dialogs import run_bg
from xmeltunnel.ui.frameless import FramelessDialog


def rule_lines(path: str) -> list[str]:
    """Decode the exact cached file used by sing-box, keeping each match type visible."""
    data = core.data_dir()
    with tempfile.TemporaryDirectory(prefix="xmeltunnel-rules-") as work:
        output = Path(work) / "rules.json"
        subprocess.run([routing.sing_box_path(data), "rule-set", "decompile", path, "-o", str(output)],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                       timeout=20, creationflags=routing.NO_WINDOW)
        rules = json.loads(output.read_text(encoding="utf-8"))["rules"]

    def entries(group):
        for rule in group:
            yield from entries(rule.get("rules", []))
            for field in ("domain", "domain_suffix", "domain_keyword", "domain_regex", "ip_cidr"):
                values = rule.get(field, [])
                for value in [values] if isinstance(values, str) else values:
                    yield f"{field}: {value}"

    return list(dict.fromkeys(entries(rules)))


class RuleListsDialog(FramelessDialog):
    def __init__(self, parent, ids: list[str]):
        super().__init__(parent, tr("View list contents…"))
        self.resize(760, 540)
        self._running = False
        self._lines = []
        layout = QVBoxLayout(self.body)
        self.source = QComboBox()
        ready = routing.lists_ready(core.data_dir(), ids)
        for lid in dict.fromkeys(ids):
            for tag, _ in routing.list_rule_sets(lid):
                kind = tr("Domains") if tag.startswith("geosite-") else tr("Subnets")
                self.source.addItem(f'{tr(routing.LISTS[lid]["title"])} · {kind}', ready.get(tag, ""))
        self.search = QLineEdit()
        self.search.setPlaceholderText(tr("Filter by domain or subnet"))
        self.status = QLabel()
        self.text = QPlainTextEdit()
        self.text.setReadOnly(True)
        for widget in (self.source, self.search, self.status, self.text):
            layout.addWidget(widget)
        close = QPushButton(tr("Close"))
        close.clicked.connect(self.accept)
        layout.addWidget(close)
        self.source.currentIndexChanged.connect(self.load)
        self.search.textChanged.connect(self.render)
        self.load()

    def load(self) -> None:
        self._lines = []
        path = self.source.currentData()
        if not path:
            self.text.clear()
            self.status.setText(tr("List not downloaded yet") if self.source.count() else tr("No lists in this profile"))
            return
        self._running = True
        self.source.setEnabled(False)
        self.text.clear()
        self.status.setText(tr("Loading list…"))
        run_bg(self, lambda: rule_lines(path), self.loaded)

    def done(self, result: int) -> None:
        if not self._running:
            super().done(result)

    def loaded(self, result) -> None:
        self._running = False
        self.source.setEnabled(True)
        if isinstance(result, list):
            self._lines = result
            self.render()
        else:
            self.status.setText(tr("Could not read the cached list"))

    def render(self) -> None:
        if not self._lines and self._running:
            return
        query = self.search.text().strip().casefold()
        matches = [line for line in self._lines if query in line.casefold()]
        self.text.setPlainText("\n".join(matches[:2000]))
        self.status.setText(tr("Showing {shown} of {total} matches", shown=min(len(matches), 2000), total=len(matches)))


class NetworkMonitor(FramelessDialog):
    def __init__(self, parent, engine: core.Engine):
        super().__init__(parent, tr("Network monitor"))
        self.engine = engine
        self.resize(740, 410)
        layout = QVBoxLayout(self.body)
        self.speed = QLabel(objectName="cardTitle")
        self.vpn = QLabel()
        self.server = QLabel()
        self.history = QPlainTextEdit()
        self.history.setReadOnly(True)
        for widget in (self.speed, self.vpn, self.server, self.history):
            layout.addWidget(widget)
        note = QLabel(tr("Last 5 minutes. Speed is observed TUN traffic. Stability uses HTTPS probes every 5 seconds."))
        note.setWordWrap(True)
        layout.addWidget(note)
        close = QPushButton(tr("Close"))
        close.clicked.connect(self.accept)
        layout.addWidget(close)
        self.timer = QTimer(self, interval=1000)
        self.timer.timeout.connect(self.refresh)
        self.timer.start()
        self.refresh()

    def refresh(self) -> None:
        rates, history = self.engine.network_snapshot()
        cutoff = time.monotonic() - 300
        active = self.engine.state["route"]["status"] == "running"
        if active and rates and rates[-1][0] > time.monotonic() - 12:
            _, down, up = rates[-1]
            self.speed.setText(f"↓ {fmt_bytes(down)}/{tr('s')}    ↑ {fmt_bytes(up)}/{tr('s')}")
        else:
            self.speed.setText(tr("Waiting for TUN traffic data") if active else tr("TUN is off"))
        rows = []
        for key, label, title in (("vpn_ping", self.vpn, tr("VPN")), ("server_ping", self.server, tr("Server"))):
            values = [ms for at, ms in history[key] if at >= cutoff]
            answered = [ms for ms in values if ms is not None]
            delay = f"{median(answered):.0f} {tr('ms')}" if answered else "—"
            missed = len(values) - len(answered)
            desc = tr("{name}: median {delay}, unanswered {missed}/{total}", name=title,
                      delay=delay, missed=missed, total=len(values)) if values else f"{title}: —"
            label.setText(desc)
            rows.extend((at, title, ms) for at, ms in history[key] if at >= cutoff)
        rows.sort(key=lambda row: row[0], reverse=True)
        text = "\n".join(f"{time.strftime('%H:%M:%S', time.localtime(time.time() - (time.monotonic() - at)))}"
                         f"  {title}  " + (f"{ms} {tr('ms')}" if ms is not None else tr("No response"))
                         for at, title, ms in rows[:20])
        if text != self.history.toPlainText():
            self.history.setPlainText(text)
