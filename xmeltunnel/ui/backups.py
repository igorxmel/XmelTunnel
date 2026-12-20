"""Explicit ordered backups for a manual VPN server, including profile assignments."""
from __future__ import annotations

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtWidgets import QComboBox, QGridLayout, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from xmeltunnel import routing, servers
from xmeltunnel.i18n import tr
from xmeltunnel.ui import theme
from xmeltunnel.ui.frameless import FramelessDialog
from xmeltunnel.ui.widgets import divider


class BackupsDialog(FramelessDialog):
    def __init__(self, parent, engine, selected=""):
        super().__init__(parent, tr("Backup VPN servers"))
        self.engine = engine
        self.setMinimumWidth(618)
        self.resize(716, 524)
        self.job = None
        self.poll = QTimer(self, interval=150)
        self.poll.timeout.connect(self.finish_probe)
        self.finished.connect(self.reset_probe)
        self.finished.connect(self.deleteLater)
        self.edits = {}
        cfg = engine.cfg
        nodes = {s["id"]: s for s in cfg["servers"]}
        primary = cfg.get("vpn_server") or "auto"
        configured = cfg.get("vpn_backups") or {}
        self.names = {}
        for sid, server in nodes.items():
            name = servers.display_name(server["name"])
            self.names[sid] = f'{name} · {server["protocol"].upper()} · {sid[:6]}'
        for sid in configured:
            if not isinstance(sid, str) or not sid:
                continue
            for old in (sid, *routing.backup_ids(cfg, sid)):
                self.names.setdefault(old, tr("Server missing") + " · " + old[:6])
        self.uses = {}
        if not primary.startswith("auto"):
            self.uses[primary] = [tr("Main VPN")]
        for p in routing.pinned_profiles(cfg):
            self.uses.setdefault(p["vpn_server"], []).append(p["name"])
        layout = QVBoxLayout(self.body)
        layout.setContentsMargins(22, 16, 22, 18)
        layout.setSpacing(12)
        head = QLabel(tr("Switch only to the servers you choose"), objectName="cardTitle")
        layout.addWidget(head)
        grid = QGridLayout()
        grid.setHorizontalSpacing(14)
        grid.setVerticalSpacing(10)
        grid.setColumnStretch(1, 1)
        self.primary, self.first, self.second = QComboBox(), QComboBox(), QComboBox()
        self.status = []
        for row, (box, title) in enumerate(((self.primary, tr("Primary server")), (self.first, tr("First backup")),
                                            (self.second, tr("Second backup")))):
            box.setAccessibleName(title)
            box.setEditable(True)
            box.lineEdit().setStyleSheet("padding: 0px; border: 0; background: transparent;")
            box.setMinimumHeight(32)
            box.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
            box.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            box.setMinimumContentsLength(22)
            box.completer().setFilterMode(Qt.MatchFlag.MatchContains)
            box.completer().setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive)
            if row:
                box.addItem(tr("No backup"), "")
            for sid, text in self.names.items():
                box.addItem(text, sid)
            grid.addWidget(QLabel(title, objectName="formLabel"), row, 0)
            grid.addWidget(box, row, 1)
            label = QLabel("—", objectName="dim")
            label.setMinimumWidth(100)
            label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            label.setAccessibleName(title)
            self.status.append(label)
            grid.addWidget(label, row, 2)
            box.lineEdit().textEdited.connect(self.reset_probe)
        layout.addLayout(grid)
        tools = QHBoxLayout()
        self.test = QPushButton(tr("Check backups"), objectName="small")
        self.test.clicked.connect(self.check)
        tools.addWidget(self.test)
        self.summary = QLabel(tr("Checks this selection without saving or switching."), objectName="dim")
        self.summary.setWordWrap(True)
        tools.addWidget(self.summary, 1)
        layout.addLayout(tools)
        self.usage = QLabel(objectName="dim")
        self.usage.setTextFormat(Qt.TextFormat.PlainText)
        self.usage.setWordWrap(True)
        layout.addWidget(self.usage)
        layout.addWidget(divider())
        for text in (tr("After three failed HTTPS checks, new connections use the first responding backup. "
                        "A stable primary is preferred again after at least a minute."),
                     tr("Only manual selections and pinned profiles use these backups. Automatic selection keeps "
                        "its own pool. Saving changes to an active route can briefly reconnect the VPN.")):
            note = QLabel(text, objectName="dim")
            note.setWordWrap(True)
            layout.addWidget(note)
        layout.addStretch()
        self.error = QLabel(objectName="error")
        self.error.setWordWrap(True)
        layout.addWidget(self.error)
        buttons = QHBoxLayout()
        reset = QPushButton(tr("Clear backups"), objectName="small")
        reset.clicked.connect(self.clear)
        buttons.addWidget(reset)
        buttons.addStretch()
        cancel = QPushButton(tr("Cancel"))
        cancel.clicked.connect(self.reject)
        buttons.addWidget(cancel)
        save = QPushButton(tr("Save"), objectName="primary")
        save.clicked.connect(self.save)
        buttons.addWidget(save)
        layout.addLayout(buttons)
        initial = next((sid for sid in (selected, primary, *configured, *self.uses) if sid in self.names), "")
        self.primary.setCurrentIndex(max(0, self.primary.findData(initial)))
        self.primary.currentIndexChanged.connect(self.load)
        self.first.currentIndexChanged.connect(self.remember)
        self.second.currentIndexChanged.connect(self.remember)
        self.load()

    def load(self):
        self.error.clear()
        sid = self.primary.currentData()
        choices = self.edits.get(sid, routing.backup_ids(self.engine.cfg, sid))
        for index, box in enumerate((self.first, self.second)):
            box.blockSignals(True)
            box.setCurrentIndex(max(0, box.findData(choices[index])) if index < len(choices) else 0)
            box.blockSignals(False)
        users = self.uses.get(sid)
        active = self.engine.cfg.get("_switched", {}).get(sid)
        text = (tr("Used by · {profiles}", profiles=", ".join(users)) if users else
                tr("Applies when this server is selected manually or assigned to a profile."))
        if active in self.names:
            text += "\n" + tr("Backup in use · {name}", name=self.names[active])
        self.usage.setText(text)
        self.reset_probe()

    def remember(self):
        self.error.clear()
        self.reset_probe()
        self.edits[self.primary.currentData()] = (self.first.currentData(), self.second.currentData())

    def clear(self):
        for box in (self.first, self.second):
            box.setCurrentIndex(0)
            box.setEditText(box.itemText(0))

    def reset_probe(self):
        if self.job:
            self.job.cancel.set()
            self.job = None
        self.poll.stop()
        self.test.setText(tr("Check backups"))
        self.test.setEnabled(bool(self.first.currentData() or self.second.currentData()))
        self.summary.setText(tr("Checks this selection without saving or switching."))
        for label in self.status:
            label.setStyleSheet("")
            label.setText("—")

    def check(self):
        if self.job or self.draft() is None:
            return
        selection = tuple(box.currentData() for box in (self.primary, self.first, self.second))
        if not selection[1]:
            return
        self.error.clear()
        self.job = self.engine.check_backups(selection)
        self.test.setEnabled(False)
        self.test.setText(tr("Checking…"))
        self.summary.setText(tr("Measuring HTTPS response times…"))
        for label, sid in zip(self.status, selection):
            label.setText("…" if sid else "—")
        self.poll.start()

    def finish_probe(self):
        job = self.job
        if not job or not job.done.is_set():
            return
        self.poll.stop()
        self.job = None
        self.test.setText(tr("Check backups"))
        self.test.setEnabled(True)
        errors = {"adapter": "The selected network adapter is unavailable.", "core": "Connect the VPN once to install sing-box.",
                  "local": "Could not start the test. Check the server settings."}
        labels = {"timeout": "Timed out", "no_answer": "No response", "missing": "Missing server",
                  "local": "Check failed"}
        available = 0
        for index, (label, sid) in enumerate(zip(self.status, job.selection)):
            value = job.results.get(sid)
            ok = isinstance(value, int)
            label.setText(f"{value} " + tr("ms") if ok else tr(labels.get(value, "—")))
            color = "success" if ok else "danger" if value else "text_dim"
            label.setStyleSheet(f"color: {theme.C[color]}")
            if ok and index:
                available += 1
        if job.error:
            self.summary.setText(tr(errors[job.error]))
        else:
            self.summary.setText(tr("Backups responding · {n} of {total}. Route unchanged.",
                                    n=available, total=sum(bool(s) for s in job.selection[1:])))

    def draft(self):
        for box in (self.primary, self.first, self.second):
            if box.currentText() != box.itemText(box.currentIndex()):
                self.error.setText(tr("Select a VPN server from the list."))
                return
        changes = {}
        for primary, (first, second) in self.edits.items():
            if (second and not first) or (first and first == second) or primary in (first, second):
                self.primary.setCurrentIndex(self.primary.findData(primary))
                self.error.setText(tr("Choose different servers. Fill the first backup before the second."))
                return
            changes[primary] = [sid for sid in (first, second) if sid]
        return changes

    def save(self):
        changes = self.draft()
        if changes is None:
            return
        try:
            self.engine.set_backup_rules(changes)
        except ValueError:
            self.error.setText(tr("The server list changed. Reopen backups and select available servers."))
            return
        self.accept()
