"""Show what overlapping TUN rules actually do, without rewriting the user's rules."""
from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (QAbstractItemView, QHeaderView, QHBoxLayout, QLabel, QPushButton, QTableWidget,
                             QTableWidgetItem, QVBoxLayout)

from xmeltunnel import routing, servers
from xmeltunnel.i18n import tr
from xmeltunnel.ui import theme
from xmeltunnel.ui.frameless import FramelessDialog


def labels(cfg, draft=None):
    nodes = {s["id"]: s for s in cfg.get("servers") or []} if cfg.get("vpn_source") == "servers" else {}
    names = {}
    for p in list(cfg["profiles"]) + ([draft] if draft else []):
        target = p["target"]
        route = tr({"block": "Blocked", "direct": "Direct", "server": "Server", "vpn": "VPN"}[target])
        if target == "vpn":
            pin = routing.effective_server(cfg, p.get("vpn_server"), nodes)
            if pin and pin not in nodes:
                route = tr("Blocked")
            elif pin:
                route += " · " + servers.display_name(nodes[pin]["name"])
            else:
                route = tr("Main VPN")
        names[p["id"]] = (p["name"], route)
    return names


class OverlapsDialog(FramelessDialog):
    def __init__(self, parent, cfg, overlaps, draft=None):
        super().__init__(parent, tr("Overlapping rules"))
        self.resize(820, 464)
        self.setMinimumSize(680, 380)
        self.edit_id = None
        self.finished.connect(self.deleteLater)
        names = labels(cfg, draft)
        layout = QVBoxLayout(self.body)
        layout.setContentsMargins(22, 16, 22, 18)
        layout.setSpacing(12)
        intro = QLabel(tr("Only the first matching route applies. You can keep a deliberate exception."))
        intro.setWordWrap(True)
        layout.addWidget(intro)
        if len(overlaps) > 300:
            layout.addWidget(QLabel(tr("Showing the first 300 of {n} overlaps", n=len(overlaps)), objectName="dim"))
            overlaps = overlaps[:300]
        table = QTableWidget(len(overlaps), 3)
        table.setHorizontalHeaderLabels([tr("Overlapping entry"), tr("Takes priority"), tr("Overridden here")])
        table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        table.verticalHeader().hide()
        table.verticalHeader().setDefaultSectionSize(54)
        table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        table.setShowGrid(False)
        table.setStyleSheet("QTableWidget::item:selected { background: " + theme.C["border"] + " }")
        table.horizontalHeader().setDefaultAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        for row, hit in enumerate(overlaps):
            left = QTableWidgetItem(hit.entry)
            left.setToolTip(hit.entry)
            table.setItem(row, 0, left)
            for column, pid, rule in ((1, hit.winner, hit.winner_rule), (2, hit.other, hit.other_rule)):
                title, route = names[pid]
                cell = QTableWidgetItem(title + "\n" + route)
                cell.setToolTip(f"{title} · {route}\n{rule}")
                cell.setForeground(QColor(theme.C["text" if column == 1 else "text_dim"]))
                table.setItem(row, column, cell)
        layout.addWidget(table, 1)
        example = QLabel()
        example.setTextFormat(Qt.TextFormat.PlainText)
        example.setWordWrap(True)

        edit_buttons = {}

        def explain():
            if table.currentRow() < 0:
                return
            hit = overlaps[table.currentRow()]
            for field, button in edit_buttons.items():
                title = tr("Edit «{name}»", name=names[getattr(hit, field)][0])
                button.setText(button.fontMetrics().elidedText(title, Qt.TextElideMode.ElideRight, 226).replace("&", "&&"))
                button.setToolTip(title)
            example.setText(tr("«{a}» matches {x} before «{b}» matches {y}.",
                               a=names[hit.winner][0], x=hit.winner_rule, b=names[hit.other][0], y=hit.other_rule))

        table.currentCellChanged.connect(explain)
        layout.addWidget(example)
        for note in ("Block → direct → personal server → pinned VPN → main VPN. Earlier pins win.",
                     "Checks explicit TUN entries and repeated list names. List contents and PAC are separate."):
            caption = QLabel(tr(note), objectName="dim")
            caption.setWordWrap(True)
            layout.addWidget(caption)
        buttons = QHBoxLayout()
        if not draft:
            for field in ("winner", "other"):
                button = QPushButton(objectName="small")
                edit_buttons[field] = button
                button.clicked.connect(lambda _, f=field: self.edit(getattr(overlaps[table.currentRow()], f)))
                buttons.addWidget(button)
        buttons.addStretch()
        close = QPushButton(tr("Back to editing") if draft else tr("Close"))
        close.clicked.connect(self.reject)
        buttons.addWidget(close)
        layout.addLayout(buttons)
        if overlaps:
            table.setCurrentCell(0, 0)

    def edit(self, pid):
        self.edit_id = pid
        self.accept()
