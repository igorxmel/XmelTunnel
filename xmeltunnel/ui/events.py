"""Readable, filtered network events. Host and profile labels are resolved in memory only."""
from __future__ import annotations

import html
import time

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (QAbstractItemView, QComboBox, QHeaderView, QHBoxLayout, QLabel, QPushButton,
                             QTableWidget, QTableWidgetItem, QVBoxLayout)

from xmeltunnel import diagnostics, routing, servers
from xmeltunnel.i18n import tr
from xmeltunnel.ui import theme
from xmeltunnel.ui.frameless import FramelessDialog, confirm

EVENTS = {
    "selection": ("VPN selection changed",
                  "You changed the primary VPN selection. This records your choice, even if the VPN was off."),
    "switch": ("Switched after failures",
                "Three HTTPS checks failed in a row. The next responding server now handles new connections. Existing connections keep their original path."),
    "return": ("Preferred server restored",
                "The preferred available server passed two checks after a switch. At least a minute has elapsed since that switch."),
    "observed": ("Active server detected",
                "The routing engine reported this selection. The reason for the earlier change is unknown."),
    "missing": ("Primary missing",
                "The primary is missing from the current list. Check the subscription and review the backup rule."),
    "exhausted": ("No servers responded",
                "None of the configured options passed the check. Compare the direct path and test the backups. The test site itself may be unavailable."),
    "available": ("Server responding again",
                "The current server passed an HTTPS check after the whole group failed."),
    "failed": ("Three failed HTTPS checks",
                "The test address did not respond successfully three times. Compare routes under Status and paths before changing servers."),
    "answered": ("HTTPS responding again",
                "A successful response arrived on the same path after three or more failures."),
    "offline": ("No network adapter",
                "Windows has no usable network address or default route. Check Wi-Fi or the network cable."),
    "network": ("Network changed",
                "The network address or gateway changed. The client waits for a stable connection before checking routes."),
    "resume": ("Resume or long pause",
                "Windows reported a resume or monitoring paused for more than 18 seconds. Old measurements were discarded."),
    "settled": ("Rechecking routes",
                "The network has settled. The client is checking the active routes and adapter bindings."),
    "rebound": ("VPN restarted",
                "The routing engine restarted after a network change. Check the current ping and exit address."),
    "adapter": ("VPN adapter missing",
                "The selected external VPN adapter is missing. Start the external client in TUN mode or review the adapter settings."),
    "helper": ("Routing helper stopped",
                "The VPN helper is no longer running. Check the log and click Retry on the VPN card."),
    "start": ("VPN could not start",
                "The routing engine did not start. Check the error on the VPN card and the latest log entries."),
    "rights": ("Approval required",
                "Recovery could not start the routing helper automatically. Click Retry and approve the Windows prompt."),
    "process": ("Personal tunnel stopped",
                "The local SSH or proxy process exited unexpectedly. Check the server settings and the application log."),
    "tunnel": ("Reconnecting personal server",
                "Three checks failed on the personal tunnel after the network changed. The client requested a restart."),
    "empty": ("No matching VPN server",
                "Review the selected server, country filter and subscription. There are no matching candidates for the main VPN."),
    "control": ("Backup control unavailable",
                "Three local control requests failed. The state of the remote servers is unknown. Check the VPN log."),
}
REASONS = {
    "timeout": "The request timed out.",
    "dns": "A hostname lookup failed. Check DNS settings.",
    "refused": "The connection was refused. Check the local proxy and the VPN engine.",
    "closed": "The connection was closed unexpectedly.",
    "tls": "The TLS handshake failed. Check the system clock and certificates.",
    "unreachable": "Windows reports the network or host is unreachable.",
    "http": "The test address returned an HTTP error.",
    "unknown": "The precise cause is unknown.",
}
SWITCHES = {"switch", "return", "selection", "observed", "missing"}
ISSUES = {"failed", "exhausted", "adapter", "offline", "helper", "start", "rights", "tunnel", "process", "empty", "control"}


def visible(kind, mode):
    if mode == 1:
        return kind in SWITCHES
    if mode == 2:
        return kind in ISSUES or kind in ("switch", "missing")
    if mode == 3:
        return kind not in SWITCHES | ISSUES or kind in ("offline", "tunnel")
    return True


class EventsDialog(FramelessDialog):
    def __init__(self, parent, engine):
        super().__init__(parent, tr("Network events"))
        self.engine = engine
        self.signature = None
        self.rows = []
        self.resize(924, 576)
        self.setMinimumSize(740, 448)
        layout = QVBoxLayout(self.body)
        layout.setContentsMargins(22, 16, 22, 16)
        layout.setSpacing(12)
        top = QHBoxLayout()
        top.addWidget(QLabel(tr("Switch history and diagnostics"), objectName="cardTitle"), 1)
        self.count = QLabel(objectName="dim")
        top.addWidget(self.count)
        self.mode = QComboBox()
        self.mode.addItems([tr(x) for x in ("All events", "Switches", "Issues", "Network and recovery")])
        self.mode.currentIndexChanged.connect(self.refresh)
        top.addWidget(self.mode)
        layout.addLayout(top)
        t = self.table = QTableWidget(0, 4)
        t.setHorizontalHeaderLabels([tr(k) for k in ("Time", "Route", "Event", "Server change")])
        t.verticalHeader().hide()
        t.verticalHeader().setDefaultSectionSize(35)
        t.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        t.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        t.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        t.setShowGrid(False)
        t.setWordWrap(False)
        t.setStyleSheet("QTableWidget::item:selected { background: " + theme.C["border"] + " }")
        t.horizontalHeader().setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        t.setColumnWidth(0, 132)
        t.setColumnWidth(1, 150)
        for i in (2, 3):
            t.horizontalHeader().setSectionResizeMode(i, QHeaderView.ResizeMode.Stretch)
        t.currentCellChanged.connect(self.detail)
        layout.addWidget(t, 1)
        self.title = QLabel(objectName="cardTitle")
        self.info = QLabel(objectName="note")
        for label in (self.title, self.info):
            label.setWordWrap(True)
            label.setTextFormat(Qt.TextFormat.PlainText)
            label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            layout.addWidget(label)
        self.info.setMinimumHeight(58)
        bottom = QHBoxLayout()
        self.clear = QPushButton(tr("Clear history"), objectName="dangerSmall")
        self.clear.clicked.connect(self.clear_all)
        bottom.addWidget(self.clear)
        self.limit = QLabel(objectName="dim")
        self.limit.setWordWrap(True)
        bottom.addWidget(self.limit, 1)
        close = QPushButton(tr("Close"))
        close.clicked.connect(self.accept)
        bottom.addWidget(close)
        layout.addLayout(bottom)
        self.timer = QTimer(self, interval=1000)
        self.timer.timeout.connect(self.refresh)
        self.finished.connect(self.timer.stop)
        self.finished.connect(self.deleteLater)
        self.refresh()
        self.timer.start()

    def clear_all(self):
        if confirm(self, tr("Clear history"), tr("Clear all network events? This leaves the application log intact."),
                   yes=tr("Clear history"), danger=True):
            self.engine.journal.clear()
            self.refresh()

    def refresh(self):
        revision, events, failed = self.engine.journal.snapshot()
        cfg = self.engine.cfg
        mode = self.mode.currentIndex()
        pins = tuple((p["vpn_server"], p["name"]) for p in routing.pinned_profiles(cfg))
        sig = (revision, failed, mode, id(cfg["servers"]), pins)
        if sig == self.signature:
            return
        self.signature = sig
        t = self.table
        old = t.currentRow()
        keep = self.rows[old] if old > 0 and old < len(self.rows) else None
        self.rows = [e for e in events if visible(e.kind, mode)]
        self.count.setText(tr("Showing {n} of {total}", n=len(self.rows), total=len(events)))
        self.limit.setText(tr("Cannot save history. Changes are in memory only.") if failed else
                           tr("Last {n} events on this device", n=diagnostics.LIMIT))
        self.clear.setEnabled(bool(events))
        names = {diagnostics.reference(s["id"]): servers.display_name(s["name"]) for s in cfg["servers"]}
        names[diagnostics.reference("auto")] = tr("Auto selection")
        owners = {}
        for sid, name in pins:
            owners.setdefault(diagnostics.reference(sid), []).append(name)
        scopes = {k: tr(v) for k, v in (("vpn", "Main VPN"), ("server", "Personal server"),
                                        ("profile", "Profile"), ("network", "Network"))}

        def node(key):
            return names.get(key, tr("Removed server")) if key else "—"

        t.blockSignals(True)
        t.setUpdatesEnabled(False)
        t.setRowCount(len(self.rows))
        for i, ev in enumerate(self.rows):
            scope = scopes[ev.scope]
            if ev.scope == "profile" and ev.primary in owners:
                scope = ", ".join(owners[ev.primary])
            path = node(ev.old) + " → " + node(ev.new) if ev.new else node(ev.primary)
            when = time.strftime("%d.%m  %H:%M:%S", time.localtime(ev.at))
            for col, value in enumerate((when, scope, tr(EVENTS[ev.kind][0]), path)):
                cell = QTableWidgetItem(value)
                cell.setToolTip("<qt>" + html.escape(value) + "</qt>")
                if col == 2:
                    color = ("warning" if ev.kind in ISSUES or ev.kind == "missing" else
                             "success" if ev.kind in ("return", "available", "answered", "rebound") else "text")
                    cell.setForeground(QColor(theme.C[color]))
                elif col == 0:
                    cell.setForeground(QColor(theme.C["text_dim"]))
                t.setItem(i, col, cell)
        if self.rows:
            t.setCurrentCell(self.rows.index(keep) if keep in self.rows else 0, 0)
        t.setUpdatesEnabled(True)
        t.blockSignals(False)
        self.detail()

    def detail(self):
        row = self.table.currentRow()
        if row < 0 or row >= len(self.rows):
            self.title.setText(tr("No events in this category" if self.mode.currentIndex() else "No network events yet"))
            self.info.setText(tr("Switches, failures and recovery events will appear here."))
            return
        event = self.rows[row]
        title, note = EVENTS[event.kind]
        path = self.table.item(row, 3).text()
        full = tr(title) + ("   ·   " + path if path != "—" else "")
        self.title.setToolTip("<qt>" + html.escape(full) + "</qt>")
        self.title.setText(self.title.fontMetrics().elidedText(full, Qt.TextElideMode.ElideMiddle,
                                                              max(400, self.width() - 52)))
        self.info.setText((tr(REASONS[event.reason]) + " " if event.reason else "") + tr(note))
