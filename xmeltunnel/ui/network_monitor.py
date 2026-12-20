"""Compare live routes without launching a full server check."""
from __future__ import annotations

import time
from statistics import median

from PyQt6.QtCore import QPointF, Qt, QTimer
from PyQt6.QtGui import QColor, QPainter, QPen
from PyQt6.QtWidgets import (QAbstractItemView, QHeaderView, QHBoxLayout, QLabel, QPushButton, QSizePolicy,
                             QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

from xmeltunnel import core, monitor, routing, servers
from xmeltunnel.i18n import tr
from xmeltunnel.sharing import fmt_bytes
from xmeltunnel.ui import theme
from xmeltunnel.ui.frameless import FramelessDialog


def speed(n):
    return "—" if n is None else f"{fmt_bytes(n)}/{tr('s')}"


def latency(ms):
    return tr("No response") if ms is None else f"{ms} {tr('ms')}"


class LatencyChart(QWidget):
    def __init__(self):
        super().__init__()
        self.samples = ()
        self.message = ""
        self.setMinimumHeight(130)
        self.setMaximumHeight(210)
        self.setMouseTracking(True)

    def series(self, samples, message, color):
        if self.samples != samples:
            self.setToolTip("")
        self.samples, self.message, self.color = samples, message, color
        self.update()

    def mouseMoveEvent(self, event):
        if not self.samples:
            return
        x = event.position().x()
        t = time.monotonic() - 300 * (self.width() - 20 - x) / (self.width() - 80)
        at, ms = min(self.samples, key=lambda pair: abs(t - pair[0]))
        stamp = time.strftime("%H:%M:%S", time.localtime(time.time() - time.monotonic() + at))
        self.setToolTip(f"{stamp}   {latency(ms)}" if abs(at - t) < 8 else "")

    def paintEvent(self, event):
        p = QPainter(self)
        c = theme.C
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(c["surface"]))
        p.drawRoundedRect(self.rect(), 7, 7)
        p.setPen(QColor(c["text_dim"]))
        if not self.samples:
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self.message)
            return
        peak = max((ms for _, ms in self.samples if ms is not None), default=0)
        top = max(50, (peak // 50 + 1) * 50)
        w, h = self.width() - 80, self.height() - 50
        for line in range(3):
            y = int(18 + h * line / 2)
            p.setPen(QColor(c["border"]))
            p.drawLine(60, y, 60 + w, y)
            p.setPen(QColor(c["text_dim"]))
            p.drawText(4, y - 10, 48, 20, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                       str(top - top * line // 2))
        for i in range(6):
            p.drawText(int(60 + w * i / 5) - 16, h + 40, f"−{5-i}:00" if i < 5 else tr("Now"))
        now, prev = time.monotonic(), None
        ink = QColor(c[self.color])
        for at, ms in self.samples:
            x = 60 + w * (1 - (now - at) / 300)
            if ms is None:
                p.setPen(QPen(QColor(c["danger"]), 2))
                y = 18 + h
                p.drawLine(QPointF(x-3, y-3), QPointF(x+3, y+3))
                p.drawLine(QPointF(x-3, y+3), QPointF(x+3, y-3))
                prev = None
                continue
            point = QPointF(x, 18 + h * (1 - ms / top))
            p.setPen(QPen(ink, 2))
            if prev and at - prev[0] <= 24:
                p.drawLine(prev[1], point)
            p.setBrush(ink)
            p.drawEllipse(point, 1.65, 1.65)
            prev = at, point


class NetworkMonitor(FramelessDialog):
    def __init__(self, parent, engine: core.Engine):
        super().__init__(parent, tr("Network monitor"))
        self.engine = engine
        self._source = None
        self._names = {}
        self.resize(932, 606)
        self.setMinimumSize(780, 518)
        layout = QVBoxLayout(self.body)
        layout.setContentsMargins(22, 14, 22, 18)
        layout.setSpacing(12)
        top = QHBoxLayout()
        self.speed = QLabel(objectName="cardTitle")
        top.addWidget(self.speed, 1)
        events = QPushButton(tr("Network events"), objectName="small")
        events.clicked.connect(self.open_events)
        top.addWidget(events)
        self.inspect = QPushButton(tr("Show connections"), objectName="small")
        self.inspect.clicked.connect(self.open_connections)
        top.addWidget(self.inspect)
        layout.addLayout(top)
        t = self.table = QTableWidget(0, 6)
        t.setHorizontalHeaderLabels([tr(k) for k in ("Route", "Used by", "Ping", "Active", "↓ Receive", "↑ Send")])
        t.verticalHeader().hide()
        t.verticalHeader().setDefaultSectionSize(35)
        t.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        t.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        t.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        t.setShowGrid(False)
        t.setWordWrap(False)
        t.setStyleSheet("QTableWidget::item:selected { background: " + theme.C["border"] + " }")
        for col in range(t.columnCount()):
            align = Qt.AlignmentFlag.AlignLeft if col < 2 else Qt.AlignmentFlag.AlignRight
            t.horizontalHeaderItem(col).setTextAlignment(align | Qt.AlignmentFlag.AlignVCenter)
        for i in range(2):
            t.horizontalHeader().setSectionResizeMode(i, QHeaderView.ResizeMode.Stretch)
        for col, width in enumerate((116, 88, 121, 121), 2):
            t.setColumnWidth(col, width)
        t.currentCellChanged.connect(self.detail)
        t.doubleClicked.connect(self.open_connections)
        layout.addWidget(t, 5)
        info = QHBoxLayout()
        self.title = QLabel(objectName="cardTitle")
        self.title.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.title.setTextFormat(Qt.TextFormat.PlainText)
        self.summary = QLabel(objectName="dim")
        info.addWidget(self.title, 1)
        info.addWidget(self.summary)
        layout.addLayout(info)
        self.chart = LatencyChart()
        layout.addWidget(self.chart, 4)
        foot = QHBoxLayout()
        note = QLabel(tr("Current TUN traffic. Main paths are checked every 5 s. Automatic failover checks "
                         "continue when the monitor is closed."), objectName="dim")
        note.setWordWrap(True)
        foot.addWidget(note, 1)
        close = QPushButton(tr("Close"))
        close.clicked.connect(self.accept)
        foot.addWidget(close)
        layout.addLayout(foot)
        self.rows = {}
        self.timer = QTimer(self, interval=1000)
        self.timer.timeout.connect(self.refresh)
        self.finished.connect(self.timer.stop)
        self.finished.connect(lambda: engine.nodes.set_visible(False))
        self.finished.connect(self.deleteLater)
        self.timer.start()
        self.refresh()

    def showEvent(self, event):
        super().showEvent(event)
        self.engine.nodes.set_visible(True)

    def refresh(self):
        cfg = self.engine.cfg
        rates, history = self.engine.network_snapshot()
        when, counters, samples = self.engine.nodes.snapshot()
        now = time.monotonic()
        active = self.engine.state["route"]["status"] == "running"
        self.fresh = active and bool(when) and 0 <= now - when <= 7
        status = tr("Waiting for TUN traffic data") if active else tr("TUN is off")
        if self.fresh and rates and now - rates[-1][0] <= 7:
            _, down, up = rates[-1]
            status = f"TUN    ↓ {speed(down)}     ↑ {speed(up)}"
        self.speed.setText(status)
        if self._source is not cfg.get("servers"):
            self._source = cfg.get("servers")
            self._names = {s["id"]: servers.display_name(s["name"]) for s in self._source or []}
        nodes = self._names
        pins = {}
        for profile in routing.pinned_profiles(cfg):
            chosen = profile["vpn_server"]
            sid = routing.effective_server(cfg, chosen, nodes)
            name = profile["name"] if sid == chosen else tr("Backup · {name}", name=profile["name"])
            pins.setdefault(sid, []).append(name)
        manual = monitor.manual_id(cfg, nodes)
        main_role = tr("Backup VPN") if manual and manual != cfg.get("vpn_server") else tr("Main VPN")
        built_in = cfg.get("vpn_source") == "servers"
        rows = {}

        def add(key, name, usage, series=(), missing=False, group=False):
            data = tuple((at, ms) for at, ms in series if now - at <= 300)
            values = counters.get(key, (0, 0, 0)) if self.fresh and not missing and not group else (None, None, None)
            ping = latency(data[-1][1]) if data and now - data[-1][0] < 35 else "—"
            cells = (name, usage, tr("Blocked") if missing and active else ping, "—" if values[0] is None else str(values[0]),
                     speed(values[1]), speed(values[2]))
            rows[key] = (cells, data, missing)

        if not manual:
            main_missing = built_in and (not nodes or self.engine.state["route"].get("no_main", False))
            add("vpn", tr("Auto selection") if built_in else tr("VPN adapter"), tr("Main VPN"),
                history["vpn_ping"] if active and not main_missing else (), main_missing, group=built_in)
        ids = ([manual] if manual else []) + list(pins)
        if built_in and self.fresh:
            ids.extend(sorted(k[4:] for k in counters if k.startswith("srv:")))
        for sid in dict.fromkeys(ids):
            use = ([main_role] if sid == manual else []) + pins.get(sid, [])
            missing = not built_in or sid not in nodes
            series = history["vpn_ping"] if sid == manual else samples.get(sid, ())
            add("srv:" + sid, nodes.get(sid, tr("Missing server")), ", ".join(use) or tr("Auto selection" if not manual else "VPN"),
                series if active and not missing else (), missing)
        if core.has_server(cfg) or (self.fresh and "server" in counters):
            add("server", tr("Server"), tr("Personal server"),
                history["server_ping"] if self.engine.state["tunnel"] else ())
        add("direct", tr("Direct"), tr("Outside VPN"))

        t = self.table
        selected = self.selected()
        self.rows = rows
        t.blockSignals(True)
        t.setRowCount(len(rows))
        for i, (key, (cells, data, missing)) in enumerate(rows.items()):
            for j, value in enumerate(cells):
                cell = t.item(i, j)
                if cell is None:
                    cell = QTableWidgetItem()
                    if j >= 2:
                        cell.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                    t.setItem(i, j, cell)
                if cell.text() != value:
                    cell.setText(value)
                    cell.setToolTip(value)
                warn = missing or (j == 2 and value == tr("No response"))
                color = "danger" if warn else "text_dim" if j == 1 else "text"
                cell.setForeground(QColor(theme.C[color]))
        index = list(rows).index(selected) if selected in rows else 0
        if index != t.currentRow():
            t.setCurrentCell(index, 0)
        t.blockSignals(False)
        self.detail()

    def selected(self):
        i = self.table.currentRow()
        return list(self.rows)[i] if 0 <= i < len(self.rows) else None

    def detail(self):
        key = self.selected()
        if not key:
            return
        cells, data, missing = self.rows[key]
        self.editable = [p for p in routing.pinned_profiles(self.engine.cfg)
                         if missing and key == "srv:" + p["vpn_server"]]
        self.inspect.setText(tr("Edit profile…") if self.editable else tr("Show connections"))
        self.inspect.setEnabled(bool(self.editable) or (self.fresh and not missing))
        self.inspect.setToolTip(tr("Edit profile…") if self.editable else
                                tr("VPN connections across all servers") if key == "vpn" else
                                tr("Connections for {name}", name=cells[0]))
        answered = [ms for _, ms in data if ms is not None]
        message = tr("Waiting for the first probe")
        if missing:
            message = (tr("Choose an available server in the profile or VPN settings.")
                       if self.engine.cfg.get("servers") else tr("Add VPN servers to start monitoring."))
        elif key == "direct":
            message = tr("Direct traffic is not probed. Select a VPN or server row for latency.")
        elif key == "server" and not self.engine.state["tunnel"]:
            message = tr("Your server is disconnected")
        elif key != "server" and self.engine.state["route"]["status"] != "running":
            message = tr("Connect the VPN to start monitoring.")
        elif key == "vpn" and self.engine.cfg.get("vpn_source") != "servers" and not self.engine.state["route"].get("vpn"):
            message = tr("VPN is not connected")
        delay = latency(round(median(answered))) if answered else "—"
        self.summary.setText(tr("Median {delay}   ·   Unanswered {missed}/{total}", delay=delay,
                                missed=len(data) - len(answered), total=len(data)) if data else "")
        title = tr("{name}   ·   Ping, ms   ·   5 min", name=cells[0]) if data else cells[0]
        self.title.setToolTip(title)
        self.title.setText(self.title.fontMetrics().elidedText(title, Qt.TextElideMode.ElideRight,
                                                             max(180, self.title.width())))
        self.chart.series(data, message, "t_server" if key == "server" else "t_vpn")

    def open_events(self):
        from xmeltunnel.ui.events import EventsDialog

        EventsDialog(self, self.engine).exec()

    def open_connections(self):
        from xmeltunnel.ui.connections_dialog import ConnectionsDialog

        key = self.selected()
        if self.editable:
            from PyQt6.QtWidgets import QMenu
            from xmeltunnel.ui.dialogs import ProfileDialog

            profile = self.editable[0]
            if len(self.editable) > 1:
                menu = QMenu(self)
                options = {menu.addAction(p["name"].replace("&", "&&")): p for p in self.editable}
                profile = options.get(menu.exec(self.inspect.mapToGlobal(self.inspect.rect().bottomLeft())))
                menu.deleteLater()
            if profile:
                ProfileDialog(self, self.engine, profile).exec()
                self.refresh()
        elif key and self.inspect.isEnabled():
            dialog = ConnectionsDialog(self, self.engine, key, self.rows[key][0][0])
            dialog.exec()
            if dialog.route_query:
                window = self.parentWidget()
                self.accept()
                if window and hasattr(window, "show_route_query"):
                    window.show_route_query(dialog.route_query)
