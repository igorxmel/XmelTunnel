"""Compact overview of observed traffic. Reuse monitor samples without starting any probes."""
from __future__ import annotations

import time

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QVBoxLayout

from xmeltunnel import monitor, routing
from xmeltunnel.i18n import tr
from xmeltunnel.ui import theme
from xmeltunnel.ui.network_monitor import latency, speed
from xmeltunnel.ui.widgets import divider


class NetworkSummary(QFrame):
    def __init__(self, win):
        super().__init__(objectName="card")
        self.win = win
        layout = QVBoxLayout(self)
        layout.setContentsMargins(18, 14, 18, 14)
        layout.setSpacing(8)
        row = QHBoxLayout()
        row.addWidget(QLabel(tr("Online now").upper(), objectName="section"), 1)
        self.monitor = QPushButton(tr("Monitor →"), objectName="small")
        self.monitor.clicked.connect(win.open_network_monitor)
        row.addWidget(self.monitor)
        layout.addLayout(row)
        row = QHBoxLayout()
        self.rate = QLabel(objectName="cardTitle")
        self.count = QLabel(objectName="dim")
        row.addWidget(self.rate, 1)
        row.addWidget(self.count)
        layout.addLayout(row)
        layout.addWidget(divider())
        self.hint = QLabel(objectName="dim")
        self.hint.setWordWrap(True)
        layout.addWidget(self.hint)
        self.lines = []
        for _ in range(4):
            line = QHBoxLayout()
            dot = QLabel("●")
            title = QPushButton(objectName="routeLink")
            title.setCursor(Qt.CursorShape.PointingHandCursor)
            title.clicked.connect(lambda _, b=title: self.inspect(b))
            role = QLabel(objectName="note")
            role.setTextFormat(Qt.TextFormat.PlainText)
            info = QLabel()
            for item in (title, role):
                item.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
            line.addWidget(dot)
            line.addWidget(title, 5)
            line.addWidget(role, 5)
            line.addWidget(info)
            layout.addLayout(line)
            self.lines.append((dot, title, role, info))
        layout.addStretch()

    def inspect(self, button):
        self.win.inspect_connections(button.property("route"), button.property("name"))

    def update_from(self, state, names):
        engine = self.win.engine
        cfg = engine.cfg
        rates, _ = engine.network_snapshot()
        when, counters, recent = engine.nodes.overview()
        now = time.monotonic()
        active = state["route"]["status"] == "running"
        fresh = active and bool(when) and now - when <= 7
        rate = tr("Waiting for data") if active else tr("TUN is off")
        if fresh and rates and now - rates[-1][0] <= 7:
            _, down, up = rates[-1]
            rate = f"↓ {speed(down)}    ↑ {speed(up)}"
        self.rate.setText(rate)
        rows = []
        if fresh:
            pins = {}
            for profile in routing.pinned_profiles(cfg):
                chosen = profile["vpn_server"]
                sid = routing.effective_server(cfg, chosen, names)
                name = profile["name"] if sid == chosen else tr("Backup · {name}", name=profile["name"])
                pins.setdefault(sid, []).append(name)
            primary = monitor.manual_id(cfg, names)
            main_role = tr("Backup VPN") if primary and primary != cfg.get("vpn_server") else tr("Main VPN")
            attributed = 0
            for key, (n, _, _) in counters.items():
                if key.startswith("srv:"):
                    sid = key[4:]
                    attributed += n
                    roles = ([main_role] if sid == primary else []) + pins.get(sid, [])
                    at, ms = recent.get(sid, (0, None))
                    delay = state["vpn_ping"] if sid == primary else (ms if now - at <= 35 else None)
                    rows.append((key, names.get(sid, tr("VPN")), ", ".join(roles) or tr("Auto selection" if not primary else "VPN"), n, delay))
            unassigned = counters.get("vpn", (0,))[0] - attributed
            if unassigned > 0:
                rows.append(("vpn", tr("VPN"), tr("Main VPN"), unassigned, state["vpn_ping"]))
            if "server" in counters:
                rows.append(("server", tr("Server"), tr("Personal server"), counters["server"][0], state["server_ping"]))
            if "direct" in counters:
                rows.append(("direct", tr("Direct"), tr("Outside VPN"), counters["direct"][0], None))
            # Keep click targets in the same order as connection counts fluctuate.
            rows.sort(key=lambda r: (r[0] not in ("srv:" + primary, "vpn"), r[0] == "direct", r[0]))
        self.count.setText(tr("Connections · {n}", n=sum(row[3] for row in rows)) if fresh else "")
        if not active:
            hint = tr("Connect the VPN to see active routes and traffic. You can already check the rules below.")
        elif not fresh:
            hint = tr("Waiting for fresh connection data.")
        else:
            hint = tr("No active connections yet. Open a site or an app.")
        self.hint.setText(hint if not rows else "")
        self.hint.setVisible(not rows)
        self.monitor.setText(tr("All routes · {n} →", n=len(rows)) if len(rows) > 4 else tr("Monitor →"))
        for i, widgets in enumerate(self.lines):
            for widget in widgets:
                widget.setVisible(i < len(rows))
            if i >= len(rows):
                continue
            key, name, usage, n, delay = rows[i]
            dot, title, role, info = widgets
            color = theme.C["t_" + (key if key in ("direct", "server") else "vpn")]
            if dot.property("color") != color:
                dot.setProperty("color", color)
                dot.setStyleSheet("color: " + color)
            title.setProperty("route", key)
            title.setProperty("name", name)
            title.setToolTip(tr("Connections for {name}", name=name))
            title.setText(title.fontMetrics().elidedText(name, Qt.TextElideMode.ElideRight,
                                                         max(80, title.width() - 3)).replace("&", "&&"))
            role.setText(role.fontMetrics().elidedText(usage, Qt.TextElideMode.ElideRight, max(80, role.width())))
            role.setToolTip(usage)
            info.setText(tr("{n} active", n=n) + ("   ·   " + latency(delay) if delay is not None else ""))
            info.setToolTip(tr("Active connections and latest ping. Open the monitor for additional probes."))
