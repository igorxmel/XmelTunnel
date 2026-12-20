"""Prediction and live observations have independent lifetimes. Inputs never leave the machine."""
from __future__ import annotations

import threading
import time

from PyQt6.QtCore import Qt, QTimer, pyqtSignal
from PyQt6.QtWidgets import QHBoxLayout, QLabel, QLineEdit, QPushButton, QSizePolicy, QVBoxLayout, QWidget

from xmeltunnel import core, route_preview, routing
from xmeltunnel.i18n import tr
from xmeltunnel.ui.widgets import TargetChip, divider


class RouteCheck(QWidget):
    resolved = pyqtSignal(int, object)

    def __init__(self, win):
        super().__init__()
        self.win = win
        self.engine = win.engine
        self.query = self.result = self._config = self._sample = None
        self._running = False
        self._revision = 0
        self._last = ""
        self._timer = QTimer(self, singleShot=True, interval=360)
        self._timer.timeout.connect(self.start)
        self.resolved.connect(self.receive)
        box = QVBoxLayout(self)
        box.setContentsMargins(2, 10, 2, 2)
        box.setSpacing(7)
        self.program = QLineEdit()
        self.site = QLineEdit()
        for field, name, hint in ((self.program, tr("Program"), tr("player.exe or full path")),
                                  (self.site, tr("Website or IP"), "example.org")):
            field.setAccessibleName(name)
            field.setClearButtonEnabled(True)
            field.setMaxLength(2048)
            field.setPlaceholderText(hint)
            field.textChanged.connect(self.schedule)
            field.returnPressed.connect(self.start)
            label = QLabel(name, objectName="dim")
            label.setBuddy(field)
            box.addWidget(label)
            box.addWidget(field)
        box.addSpacing(2)
        box.addWidget(divider())
        row = QHBoxLayout()
        row.addWidget(QLabel(tr("By TUN rules"), objectName="dim"))
        row.addStretch()
        self.chip = TargetChip()
        row.addWidget(self.chip)
        box.addLayout(row)
        self.reason = self.caption(box, "")
        self.notice = self.caption(box, "warnNote")
        box.addStretch()
        box.addWidget(divider())
        row = QHBoxLayout()
        row.addWidget(QLabel(tr("Live connections"), objectName="dim"))
        row.addStretch()
        self.live = QPushButton(tr("Show connections"), objectName="small")
        self.live.clicked.connect(self.open_live)
        row.addWidget(self.live)
        box.addLayout(row)
        self.observed = self.caption(box, "")
        self.difference = self.caption(box, "warnNote")
        self.difference.setText(tr("The live route differs. Check when the connection started and which rule matched."))
        self.edit = QPushButton(objectName="small")
        self.edit.clicked.connect(self.edit_rule)
        actions = QHBoxLayout()
        self.view_list = QPushButton(tr("List contents"), objectName="small")
        self.view_list.clicked.connect(self.open_list)
        actions.addWidget(self.edit, 1)
        actions.addWidget(self.view_list)
        box.addLayout(actions)
        self.schedule()

    @staticmethod
    def caption(box, style):
        label = QLabel(objectName=style)
        label.setWordWrap(True)
        label.setTextFormat(Qt.TextFormat.PlainText)
        label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        label.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        box.addWidget(label)
        return label

    def fill_query(self, query):
        for field, value in ((self.program, query.program), (self.site, query.host)):
            field.blockSignals(True)
            field.setText(value)
            field.blockSignals(False)
        self.schedule()
        self.start()

    def schedule(self):
        self._revision += 1
        self._timer.stop()
        self._last = ""
        self.query = self.result = self._sample = None
        for widget in (self.chip, self.edit, self.notice, self.live, self.view_list, self.difference):
            widget.hide()
        if self.program.text().strip() or self.site.text().strip():
            self.reason.setText(tr("Checking rules…"))
            self.observed.setText("—")
            self._timer.start()
        else:
            self.reason.setText(tr("Enter a program, a site or both. The check uses local rules without opening the site."))
            self.observed.setText(tr("Matching connections will appear here."))

    def start(self):
        self._timer.stop()
        if self._running:
            self._timer.start()
            return
        try:
            self.query = route_preview.Query.parse(self.program.text(), self.site.text())
        except ValueError as exc:
            self.reason.setText(tr(str(exc)))
            return
        if not (self.query.host or self.query.program):
            self.reason.setText(tr("Enter an .exe name or its full path."))
            return
        revision = self._revision
        query = self.query
        engine = self.engine
        cfg = dict(engine.cfg, profiles=[dict(p) for p in engine.cfg["profiles"]])
        adapter = engine.state["route"].get("vpn") or engine.state.get("vpn")
        ip = engine.ip
        self._running = True

        def run():
            try:
                result = route_preview.predict(cfg, query, core.data_dir(), ip, adapter,
                                               cancelled=lambda: revision != self._revision)
            except Exception:
                result = None
            try:
                self.resolved.emit(revision, result)
            except RuntimeError:
                pass  # the window was destroyed while the last reader was exiting

        threading.Thread(target=run, daemon=True).start()

    def receive(self, revision, result):
        self._running = False
        if revision != self._revision:
            return
        self.result = result
        if result is None:
            self.reason.setText(tr("Could not check the rules. Press Enter to retry."))
            return
        profiles = {p["id"]: p["name"] for p in self.engine.cfg["profiles"]}
        first = result.first
        labels = {"vpn": "VPN", "direct": "Direct", "block": "Blocked", "server": "Server"}
        self.chip.setVisible(first.target in labels)
        if first.target in labels:
            self.chip.set_target(first.target, tr(labels[first.target]))
        details = []
        is_list = first.entry.startswith("list:")
        self.view_list.setVisible(is_list)
        if first.profile:
            rule = first.entry
            if is_list:
                rule = tr(routing.LISTS[rule[5:]]["title"]) + " (" + rule + ")"
            details.append(tr("«{name}» matches {rule}.", name=profiles.get(first.profile, "—"), rule=rule))
        elif first.reason not in ("local", "ipv6", "transport", "fakeip"):
            details.append(tr("No profile matched. The default route applies."))
        if first.reason:
            details.append(tr({"local": "Local addresses go direct before profile rules.",
                               "ipv6": "TUN rejects public IPv6 before checking profiles.",
                               "transport": "This address belongs to your own server.",
                               "pin": "The assigned server is unavailable.",
                               "server": "Your personal server is unavailable in TUN.",
                               "vpn": "No main VPN route is available.",
                               "fakeip": "This is a FakeIP address. Enter the original domain."}[first.reason]))
        if result.other:
            details.append(tr("Takes priority over «{name}».", name=profiles.get(result.other.profile, "—")))
        if first.sid:
            details.append(tr("VPN server · {name}", name=self.win._node_names.get(first.sid, "—")))
        elif first.target == "vpn":
            details.append(tr("Auto selection") if self.engine.cfg.get("vpn_source") == "servers" else tr("VPN adapter"))
        self.reason.setText(" ".join(details))
        notes = []
        if result.pac and first.target != "server":
            notes.append(tr("Apps using PAC may use your personal server instead."))
        if result.incomplete:
            notes.append(tr("Incomplete check. Unreadable lists · {lists}", lists=", ".join(result.incomplete)))
        if result.ip_dependent:
            notes.append(tr("IP rules may also apply. Check the destination IP separately."))
        if result.path_dependent:
            notes.append(tr("Enter the full path to check folder and path rules."))
        self.notice.setVisible(bool(notes))
        self.notice.setText("\n".join(notes))
        self.edit.setVisible(bool(first.profile))
        if first.profile:
            title = tr("Edit «{name}»", name=profiles.get(first.profile, "—"))
            self.edit.setText(self.edit.fontMetrics().elidedText(title, Qt.TextElideMode.ElideRight,
                                                            180 if is_list else 255).replace("&", "&&"))
            self.edit.setToolTip(title)
        self._sample = None
        self.observe()

    def refresh(self, signature):
        if self._config != signature:
            self._config = signature
            self.schedule()
        self.update_live()

    def update_live(self):
        if self.isVisible() and self.query and self.result:
            self.observe()

    def observe(self):
        from xmeltunnel.ui.app import route_label

        engine = self.engine
        active = engine.state["route"]["status"] == "running"
        fresh = active and bool(engine._sampled_at) and time.monotonic() - engine._sampled_at <= 7
        sample = engine.connections() if fresh else None
        if self._sample is not None and sample is self._sample:
            return
        self._sample = sample
        matches = [c for c in sample or [] if self.query.accepts(c)]
        self.live.setVisible(bool(matches))
        different = False
        if matches:
            paths = {(routing.connection_path(c), routing.connection_server(c, engine.cfg)) for c in matches}
            first = self.result.first
            if (self.query.host and self.query.program and first.target != "unknown"
                    and not self.result.incomplete and not self.result.path_dependent):
                different = any(path != first.target or (first.sid and sid and first.sid != sid)
                                for path, sid in paths if path in ("vpn", "direct", "server"))
            text = route_label(paths, self.win._node_names)
            self._last = tr("Last seen at {time} · {path}", time=time.strftime("%H:%M:%S", time.localtime(
                time.time() - (time.monotonic() - engine._sampled_at))), path=text)
            text = tr("Active · {n}   →   {path}", n=len(matches), path=text)
        elif not active:
            text = tr("TUN is off. Only a forecast is shown.")
        elif not fresh:
            text = tr("Waiting for fresh connection data.")
        else:
            text = tr("No matching connections")
        if not matches and self._last:
            text += "\n" + self._last
        self.difference.setVisible(different)
        self.observed.setText(text)

    def open_list(self):
        if self.result and self.result.first.entry.startswith("list:"):
            self.win.open_rule_lists([self.result.first.entry[5:]])

    def edit_rule(self):
        if self.result and self.result.first.profile:
            self.win.edit_profile(self.result.first.profile)

    def open_live(self):
        if self.query:
            self.win.inspect_connections(query=self.query)
