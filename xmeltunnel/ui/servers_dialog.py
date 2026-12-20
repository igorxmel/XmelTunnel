"""«VPN servers»: subscriptions and links, an honest check, filters and sorting, the choice of a server."""

from __future__ import annotations

import re
import time

from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QColor, QIcon
from PyQt6.QtWidgets import (QAbstractItemView, QCheckBox, QSizePolicy, QComboBox, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
                             QListWidget, QListWidgetItem, QPushButton, QTableWidget, QTableWidgetItem, QVBoxLayout)

from xmeltunnel import core, servers
from xmeltunnel.i18n import tr
from xmeltunnel.ui import theme
from xmeltunnel.ui.frameless import FramelessDialog, confirm
from xmeltunnel.ui.widgets import country_name, flag_pixmap

COLS = ("", "Country", "Name", "Protocol", "Ping", "Traffic", "Real exit", "Subscription")
RECHECK_AFTER = 30 * 60  # opening the window re-checks servers whose ping is older than this


class SortItem(QTableWidgetItem):
    """Sorts by a hidden key (latency in ms, failed and unchecked last), not by the shown text."""

    def __init__(self, text: str, key):
        super().__init__(text)
        self.key = key

    def __lt__(self, other):  # noqa: D105
        return self.key < getattr(other, "key", self.key)


def ping_text(chk: dict | None) -> tuple[str, str, tuple]:
    """(text, level, sort key) of a check result."""
    if not chk:
        return "—", "unknown", (2, 0)
    if chk.get("ms") is None:
        return tr("no answer ({err})", err=chk.get("error") or "?"), "down", (1, 0)
    ms = chk["ms"]
    level = "ok" if ms < 200 else "warn" if ms < 500 else "down"
    lossy = f" · {chk['ok']}/{chk['of']}" if chk.get("ok", 0) < chk.get("of", 0) else ""
    return f"{ms} {tr('ms')}{lossy}", level, (0, ms)


def fmt_traffic(traffic: dict, key: str) -> str:
    """'↓ 2.9 GB  ↑ 0.4 GB' (received, sent); only the total for traffic counted before the split."""
    from xmeltunnel.sharing import fmt_bytes

    total = traffic.get(key, 0)
    if not total:
        return "—"
    up, down = traffic.get(key + ":up", 0), traffic.get(key + ":down", 0)
    old = total - up - down  # counted by a version without the split
    if not (up or down) or old > total / 2:
        return fmt_bytes(total)
    return f"↓ {fmt_bytes(down + old)}  ↑ {fmt_bytes(up)}"


def skip_reason(reason: str) -> str:
    """Parse errors (English, from servers.py) in the user's words."""
    m = re.match(r"«(.+?)://» links are not supported", reason)
    if m:
        return tr("{scheme}:// links are not supported", scheme=m.group(1))
    m = re.match(r"transport «(.+?)» is not supported", reason)
    if m:
        return tr("transport {name} is not supported", name=m.group(1))
    return reason


def ago_short(ts: float) -> str:
    if not ts:
        return tr("never")
    m = int((time.time() - ts) // 60)
    return tr("just now") if m < 1 else tr("{n} min ago", n=m) if m < 60 else tr("{h} h ago", h=m // 60)


class ServersDialog(FramelessDialog):
    def __init__(self, parent, engine: core.Engine):
        super().__init__(parent, tr("Choose a VPN server"))
        self.engine = engine
        self.setMinimumSize(980, 640)
        self.resize(1160, 780)
        self._auto_checked = False
        self._auto_timer = QTimer(self, singleShot=True)
        self._auto_timer.timeout.connect(self.auto_check)
        self.finished.connect(self._auto_timer.stop)
        self._sig = None
        self._shown = 0
        self._hidden = set()
        self._traffic_items = []
        self._pick = None
        lay = QVBoxLayout(self.body)
        lay.setContentsMargins(24, 16, 24, 16)
        lay.setSpacing(10)

        add = QHBoxLayout()
        self.link = QLineEdit()
        self.link.setPlaceholderText(tr("A subscription link (https://…) or server links (vless://, vmess://, trojan://, "
                                        "ss://, hy2://, tuic://, anytls://, naive+https://, wireguard://)"))
        self.link.returnPressed.connect(self.on_add)
        add.addWidget(self.link, 1)
        b = QPushButton(tr("Add"), objectName="primary")
        b.clicked.connect(self.on_add)
        add.addWidget(b)
        lay.addLayout(add)
        self.add_msg = QLabel(objectName="note")
        self.add_msg.setWordWrap(True)
        self.add_msg.hide()
        lay.addWidget(self.add_msg)

        subs = QHBoxLayout()
        self.subs = QListWidget()
        self.subs.setMaximumHeight(74)
        subs.addWidget(self.subs, 1)
        col = QVBoxLayout()
        for text, fn in ((tr("Update"), self.on_update_subs), (tr("Delete"), self.on_delete_sub)):
            sb = QPushButton(text, objectName="small")
            sb.clicked.connect(fn)
            col.addWidget(sb)
        col.addStretch()
        subs.addLayout(col)
        lay.addLayout(subs)

        flt = QHBoxLayout()
        flt.setSpacing(8)
        self.search = QLineEdit()
        self.search.setPlaceholderText(tr("Search by name or address"))
        self.search_timer = QTimer(self, interval=180, singleShot=True)
        self.search_timer.timeout.connect(self.filter_rows)
        self.search.textChanged.connect(lambda: self.search_timer.start())
        self.finished.connect(self.search_timer.stop)
        flt.addWidget(self.search, 2)
        self.country = QComboBox()
        self.country.currentIndexChanged.connect(self.filter_rows)
        flt.addWidget(self.country, 1)
        self.proto = QComboBox()
        self.proto.addItem(tr("All protocols"), "")
        for key, title in servers.PROTOCOLS.items():
            self.proto.addItem(title, key)
        self.proto.currentIndexChanged.connect(self.filter_rows)
        flt.addWidget(self.proto, 1)
        self.working = QCheckBox(tr("Only working"))
        self.working.toggled.connect(self.filter_rows)
        flt.addWidget(self.working)
        self.b_check = QPushButton(tr("Check ping"), objectName="primary")
        self.b_check.setToolTip(tr("A real request through every shown server: the ping is the time it takes, "
                                   "the real exit is where traffic comes out. Not a knock on the port."))
        self.b_check.clicked.connect(self.on_check)
        flt.addWidget(self.b_check)
        lay.addLayout(flt)

        self.table = QTableWidget(0, len(COLS))
        self.table.setHorizontalHeaderLabels([tr(c) if c else "" for c in COLS])
        self.table.horizontalHeaderItem(5).setToolTip(tr("Traffic through this server while XmelTunnel's VPN used it: ↓ received, ↑ sent."))
        self.table.horizontalHeaderItem(4).setToolTip(tr("Latency measured by sing-box. Click to sort."))
        self.table.verticalHeader().hide()
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setShowGrid(False)
        self.table.setAlternatingRowColors(False)
        self.table.setSortingEnabled(True)
        h = self.table.horizontalHeader()
        # Not ResizeToContents: it re-measures every row after every cell, which froze the window for
        # minutes on a 600-server subscription. Widths are measured once after filling (see fill).
        h.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        h.setStretchLastSection(True)  # spare room goes to the subscription name, not to an empty gap
        self.table.verticalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
        self.table.verticalHeader().setDefaultSectionSize(30)
        h.setSortIndicator(4, Qt.SortOrder.AscendingOrder)
        self.table.doubleClicked.connect(lambda _: self.on_use())
        lay.addWidget(self.table, 1)

        self.ping_auto = QCheckBox(tr("Check the ping by itself when this window opens"))
        self.ping_auto.setChecked(bool(engine.cfg.get("ping_auto", True)))
        self.ping_auto.toggled.connect(self.on_ping_auto)
        lay.addWidget(self.ping_auto)
        self.status = QLabel(objectName="note")
        self.status.setTextFormat(Qt.TextFormat.PlainText)
        self.status.setWordWrap(True)
        lay.addWidget(self.status)
        row = QHBoxLayout()
        rb = QPushButton(tr("Delete selected"), objectName="dangerSmall")
        rb.clicked.connect(self.on_delete)
        row.addWidget(rb)
        self.b_backup = QPushButton(tr("Backups…"), objectName="small")
        self.b_backup.clicked.connect(self.on_backups)
        row.addWidget(self.b_backup)
        row.addStretch()
        self.b_auto = QPushButton(objectName="small")
        self.b_auto.clicked.connect(self.on_auto)
        row.addWidget(self.b_auto)
        use = QPushButton(tr("Use the selected one"), objectName="primary")
        use.clicked.connect(self.on_use)
        row.addWidget(use)
        close = QPushButton(tr("Close"))
        close.clicked.connect(self.accept)
        row.addWidget(close)
        for w in (rb, self.b_backup, self.b_auto, use, close, self.b_check):
            w.setSizePolicy(QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Fixed)  # never squeezed
        lay.addLayout(row)

        self.timer = QTimer(self, interval=700)
        self.timer.timeout.connect(self.tick)
        self.finished.connect(self.timer.stop)
        self.finished.connect(self.deleteLater)
        self.timer.start()
        self.fill()
        self._auto_timer.start(400)

    def auto_check(self) -> None:
        """Check the shown servers by itself if their ping is missing or old (unless turned off)."""
        if not self.engine.cfg.get("ping_auto", True) or not self.isVisible():
            return
        checks = self._checks()
        stale = [s["id"] for s in self.visible()
                 if time.time() - (checks.get(s["id"]) or {}).get("at", 0) > RECHECK_AFTER]
        if stale:
            self.engine.check_servers(stale)
        self._auto_checked = True

    # --- data ---

    def _checks(self) -> dict:
        return dict(self.engine.cfg.get("server_checks") or {})  # a copy: the check thread writes the original

    def _country(self, s: dict) -> str:
        checks = getattr(self, "_checks_now", None) or {}
        return s.get("country") or (checks.get(s["id"]) or {}).get("exit_loc", "")

    def visible(self) -> list[dict]:
        q = self.search.text().strip().lower()
        cc, proto, only_ok = self.country.currentData(), self.proto.currentData(), self.working.isChecked()
        checks = self._checks()
        out = []
        for s in list(self.engine.cfg.get("servers") or []):
            if q and q not in s["name"].lower() and q not in s["host"].lower():
                continue
            if cc and self._country(s) != cc:
                continue
            if proto and s["protocol"] != proto:
                continue
            if only_ok and not (checks.get(s["id"]) or {}).get("ms"):
                continue
            out.append(s)
        return out

    def filter_rows(self) -> None:
        self.search_timer.stop()
        allowed = {s["id"] for s in self.visible()}
        self.table.setUpdatesEnabled(False)
        try:
            hidden = {i for i, (marker, _) in enumerate(self._traffic_items) if marker.sid not in allowed}
            if hidden != self._hidden:
                self.table.clearSelection()
                for i in self._hidden - hidden:
                    self.table.setRowHidden(self._traffic_items[i][0].row(), False)
                for i in hidden - self._hidden:
                    self.table.setRowHidden(self._traffic_items[i][0].row(), True)
                self._hidden = hidden
        finally:
            self.table.setUpdatesEnabled(True)
        self._shown = self.table.rowCount() - len(hidden)
        cc = self.country.currentData()
        self.b_auto.setText(tr("Automatically: fastest in {country}", country=country_name(cc)) if cc
                            else tr("Automatically: the fastest"))
        self.tick()

    def fill(self) -> None:
        self.search_timer.stop()
        cfg = self.engine.cfg
        signature = self._signature()
        if signature == self._sig:
            self.filter_rows()
            return
        # countries in the filter, with counts
        counts: dict[str, int] = {}
        self._checks_now = self._checks()
        for s in list(cfg.get("servers") or []):
            c = self._country(s)
            counts[c] = counts.get(c, 0) + 1
        keep = self.country.currentData()
        self.country.blockSignals(True)
        self.country.clear()
        self.country.addItem(tr("All countries"), "")
        for c in sorted(counts, key=lambda x: country_name(x) if x else "~"):
            if c:
                self.country.addItem(QIcon(flag_pixmap(c, 18, 13)), f"{country_name(c)} ({counts[c]})", c)
        self.country.setCurrentIndex(max(0, self.country.findData(keep)))
        self.country.blockSignals(False)

        subs = {s["id"]: (s.get("title") or tr("Subscription")) for s in cfg.get("subscriptions") or []}
        checks = self._checks()
        self._traffic = cfg.get("traffic")
        traffic = self._traffic or {}
        pick = cfg.get("vpn_server") or "auto"
        pick = cfg.get("_switched", {}).get(pick, pick)
        rows = list(cfg.get("servers") or [])
        self._pick = pick
        self.table.setUpdatesEnabled(False)
        self.table.clearSelection()
        for i in self._hidden:
            self.table.setRowHidden(self._traffic_items[i][0].row(), False)
        self._hidden.clear()
        self._traffic_items = []
        self.table.setSortingEnabled(False)
        self.table.setRowCount(len(rows))
        for r, s in enumerate(rows):
            chk = checks.get(s["id"])
            mark = "●" if s["id"] == pick else ""
            cc = self._country(s)
            text, level, key = ping_text(chk)
            exit_loc = (chk or {}).get("exit_loc", "")
            cells = [
                SortItem(mark, 0 if mark else 1),
                SortItem(country_name(cc) if cc else "—", country_name(cc) if cc else "~"),
                SortItem(servers.display_name(s["name"]), s["name"].lower()),
                SortItem(servers.PROTOCOLS.get(s["protocol"], s["protocol"]), s["protocol"]),
                SortItem(text, key),
                SortItem(fmt_traffic(traffic, "srv:" + s["id"]), -traffic.get("srv:" + s["id"], 0)),
                SortItem(f"{exit_loc} · {(chk or {}).get('exit_ip', '')}" if exit_loc else "—", exit_loc or "~"),
                SortItem(subs.get(s.get("sub"), tr("added by hand")), s.get("sub") or "~"),
            ]
            if cc:
                cells[1].setIcon(self._flag(cc))
            if exit_loc:
                cells[6].setIcon(self._flag(exit_loc))
                if cc and exit_loc != cc:
                    cells[6].setToolTip(tr("The name says {a}, but traffic really exits in {b}.",
                                           a=country_name(cc), b=country_name(exit_loc)))
            cells[4].setForeground(QColor(theme.level_color(level)))
            if chk and chk.get("error"):
                cells[4].setToolTip(chk["error"])
            cells[0].setForeground(QColor(theme.C["success"]))
            cells[0].sid = s["id"]
            self._traffic_items.append((cells[0], cells[5]))
            cells[0].setData(Qt.ItemDataRole.UserRole, s["id"])
            for c, item in enumerate(cells):
                self.table.setItem(r, c, item)
        self.table.setSortingEnabled(True)
        header = self.table.horizontalHeader()
        for c in range(len(COLS) - 1):  # once per fill; never narrower than the column's own title
            w = self.table.sizeHintForColumn(c) if len(rows) <= 200 else self._sample_width(c)
            w = max(w + 18, header.sectionSizeFromContents(c).width() + 12, 36)
            self.table.setColumnWidth(c, min(w, 420) if c == 2 else w)
        self.table.setUpdatesEnabled(True)

        self.subs.clear()
        for sub in cfg.get("subscriptions") or []:
            info = sub.get("info") or {}
            extra = ""
            if info.get("total"):
                used = (info.get("upload", 0) + info.get("download", 0)) / 2**30
                extra = " · " + tr("{used:.1f} of {total:.0f} GB", used=used, total=info["total"] / 2**30)
            if info.get("expire"):
                extra += " · " + tr("until {date}", date=time.strftime("%d.%m.%Y", time.localtime(info["expire"])))
            label = sub.get("title") or (tr("Subscription") + " · " + sub["id"][:6])
            text = f"{label} — " + tr("servers: {n}", n=sub.get("count", 0)) + \
                f" · {ago_short(sub.get('updated_at', 0))}{extra}"
            skipped = sub.get("skipped") or {}
            if skipped:
                text += " · " + tr("skipped: {n}", n=sum(skipped.values()))
            if sub.get("error"):
                text += "  ⚠ " + sub["error"]
            it = QListWidgetItem(text)
            it.setData(Qt.ItemDataRole.UserRole, sub["id"])
            tip = label
            if skipped:  # what the subscription had that XmelTunnel cannot use
                tip += "\n\n" + tr("Skipped servers:") + "\n" + "\n".join(
                    f"{skip_reason(r)}: {n}" for r, n in sorted(skipped.items(), key=lambda kv: -kv[1]))
            it.setToolTip(tip)
            self.subs.addItem(it)
        self._sig = signature
        self.filter_rows()

    def _sample_width(self, col: int) -> int:
        fm = self.table.fontMetrics()
        texts = {self.table.item(r, col).text() for r in range(self.table.rowCount()) if self.table.item(r, col)}
        icon = 26 if col in (1, 6) else 0
        return max((fm.horizontalAdvance(t) for t in texts), default=40) + icon

    def _flag(self, code: str) -> QIcon:
        cache = self.__dict__.setdefault("_icons", {})
        if code not in cache:
            cache[code] = QIcon(flag_pixmap(code, 18, 13))
        return cache[code]

    def _signature(self):
        cfg = self.engine.cfg
        # The engine replaces these collections when new data arrives.
        return (id(cfg.get("servers")), id(cfg.get("server_checks")),
                tuple((s["id"], s.get("updated_at")) for s in cfg.get("subscriptions") or []))

    def refresh_traffic(self) -> None:
        traffic = self.engine.cfg.get("traffic")
        pick = self.engine.cfg.get("vpn_server") or "auto"
        pick = self.engine.cfg.get("_switched", {}).get(pick, pick)
        if pick != self._pick:
            for marker, _ in self._traffic_items:
                if marker.sid in (pick, self._pick):
                    marker.key = 0 if marker.sid == pick else 1
                    marker.setText("●" if marker.key == 0 else "")
            self._pick = pick
        if traffic is self._traffic:
            return
        self._traffic = traffic
        for marker, item in self._traffic_items:
            key = "srv:" + marker.sid
            value = -(traffic or {}).get(key, 0)
            if item.key != value:
                item.key = value
                item.setText(fmt_traffic(traffic or {}, key))

    def tick(self) -> None:
        st = self.engine.snapshot()[0]["servers"]
        if self._signature() != self._sig and not st["checking"]:
            self.fill()
            return
        self.refresh_traffic()
        total = len(self.engine.cfg.get("servers") or [])
        pick = self.engine.cfg.get("vpn_server") or "auto"
        current = tr("automatically, the fastest") if pick == "auto" else \
            tr("automatically, the fastest in {country}", country=country_name(pick[5:])) if pick.startswith("auto:") \
            else next((servers.display_name(s["name"]) for s in self.engine.cfg["servers"] if s["id"] == pick),
                      tr("Server missing"))
        parts = [tr("Servers: {n}, shown: {m}", n=total, m=self._shown), tr("Primary · {name}", name=current)]
        cfg = self.engine.cfg
        self.b_backup.setEnabled(bool(total or cfg.get("vpn_backups")))
        switched = cfg.get("_switched", {}).get(pick)
        if switched:
            name = next((servers.display_name(s["name"]) for s in cfg["servers"] if s["id"] == switched), "—")
            parts.append(tr("Backup in use · {name}", name=name))
        elif cfg.get("vpn_backups"):
            parts.append(tr("Backup rules · {n}", n=len(cfg["vpn_backups"])))
        self.b_check.setEnabled(not st["checking"])
        self.b_check.setText(tr("Checking… {done} of {total}", done=st["done"], total=st["total"]) if st["checking"]
                             else tr("Check ping"))
        was = getattr(self, "_was_updating", False)
        self._was_updating = bool(st.get("updating"))
        if was and not st.get("updating"):
            self._auto_timer.start(300)  # a subscription brought new servers: show their ping
        if st["checking"]:
            parts.append(tr("Checking… {done} of {total}", done=st["done"], total=st["total"]))
        elif st.get("updating"):
            parts.append(tr("Updating subscriptions…"))
        elif st.get("error"):
            parts.append(tr("Check failed: {err}", err=st["error"]))
        self.status.setText("   ·   ".join(parts))

    # --- actions ---

    def on_add(self) -> None:
        text = self.link.text().strip()
        if not text:
            return
        n, errors = self.engine.add_servers_text(text)
        self.link.clear()
        if text.startswith("http"):
            msg = tr("Subscription added, loading its servers…")
        else:
            msg = tr("Servers added: {n}.", n=n) + (" " + tr("Not understood: {items}", items="; ".join(errors[:3]))
                                                     if errors else "")
        self.add_msg.setText(msg)
        self.add_msg.show()
        self.fill()

    def _selected_ids(self) -> list[str]:
        ids = []
        for idx in self.table.selectionModel().selectedRows():
            if self.table.isRowHidden(idx.row()):
                continue
            sid = self.table.item(idx.row(), 0).data(Qt.ItemDataRole.UserRole)
            if sid not in ids:
                ids.append(sid)
        return ids

    def on_ping_auto(self, on: bool) -> None:
        with self.engine.cfg_lock:
            self.engine.cfg["ping_auto"] = on
            self.engine.save()

    def on_use(self) -> None:
        if self.search_timer.isActive():
            return
        ids = self._selected_ids()
        if ids:
            self.engine.set_vpn_server(ids[0])
            self.fill()

    def on_backups(self):
        from xmeltunnel.ui.backups import BackupsDialog

        ids = [] if self.search_timer.isActive() else self._selected_ids()
        if BackupsDialog(self, self.engine, ids[0] if len(ids) == 1 else "").exec():
            self.tick()

    def on_auto(self) -> None:
        cc = self.country.currentData()
        self.engine.set_vpn_server(f"auto:{cc}" if cc else "auto")
        self.fill()

    def on_check(self) -> None:
        self.engine.check_servers([s["id"] for s in self.visible()])
        self.tick()

    def on_delete(self) -> None:
        if self.search_timer.isActive():
            return
        ids = self._selected_ids()
        if ids and confirm(self, tr("Delete"), tr("Delete the selected servers: {n}?", n=len(ids)), yes=tr("Delete"),
                           danger=True):
            self.engine.remove_servers(ids)
            self.fill()

    def _sub_id(self) -> str | None:
        it = self.subs.currentItem()
        return it.data(Qt.ItemDataRole.UserRole) if it else None

    def on_update_subs(self) -> None:
        sid = self._sub_id()
        self.engine.refresh_subscriptions([sid] if sid else None)
        self.tick()

    def on_delete_sub(self) -> None:
        sid = self._sub_id()
        if sid and confirm(self, tr("Delete"), tr("Delete the subscription and its servers?"), yes=tr("Delete"),
                           danger=True):
            self.engine.remove_subscription(sid)
            self.fill()
