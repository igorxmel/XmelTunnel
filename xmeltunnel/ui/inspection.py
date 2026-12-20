"""Read-only views for cached rule lists and live network measurements."""

from __future__ import annotations

import json
import subprocess
import tempfile
from pathlib import Path

from PyQt6.QtWidgets import (QComboBox, QLabel, QLineEdit, QPlainTextEdit, QPushButton, QVBoxLayout)

from xmeltunnel import core, routing
from xmeltunnel.i18n import tr
from xmeltunnel.ui.dialogs import run_bg
from xmeltunnel.ui.frameless import FramelessDialog
from xmeltunnel.ui.network_monitor import NetworkMonitor as NetworkMonitor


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
        self.finished.connect(self.deleteLater)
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
