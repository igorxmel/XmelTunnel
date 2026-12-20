"""«Connections»: what goes where right now, like a task manager. sing-box's live connections (clash API)
grouped by program: each program with its total traffic and speed, under it the sites it talks to, their
protocol, path and the profile that sent them there. Any row can be put into a profile or closed."""

from __future__ import annotations

import ipaddress
import ntpath
import time

from PyQt6.QtCore import QFileInfo, Qt, QTimer
from PyQt6.QtGui import QColor, QCursor, QIcon
from PyQt6.QtWidgets import (QAbstractItemView, QComboBox, QFileIconProvider, QHBoxLayout, QHeaderView, QLabel,
                             QLineEdit, QMenu, QPushButton, QSizePolicy, QTreeWidget, QTreeWidgetItem, QVBoxLayout)

from xmeltunnel import activity, conflicts, core, route_preview, routing, servers
from xmeltunnel.activity import program_of, site_of
from xmeltunnel.routing import connection_path as path_of
from xmeltunnel.i18n import language, tr
from xmeltunnel.sharing import fmt_bytes
from xmeltunnel.ui import theme
from xmeltunnel.ui.dialogs import TARGET_SHORT, run_bg
from xmeltunnel.ui.frameless import FramelessDialog

COLS = ("Program / where to", "Protocol", "Path", "Why", "Traffic", "Speed")
C_NAME, C_PROTO, C_PATH, C_WHY, C_TRAFFIC, C_SPEED = range(len(COLS))
SECOND_LEVEL = {"co", "com", "net", "org", "gov", "edu", "ac", "msk", "spb"}
PORTS = {80: "http", 443: "https", 53: "dns", 853: "dot", 3478: "stun", 5222: "xmpp", 993: "imaps", 22: "ssh"}
SYSTEM = "~system"  # connections whose program sing-box could not find


def protocol_of(conn: dict) -> str:
    """«TCP · https», «UDP · quic»: the transport and what the port usually is."""
    m = conn.get("metadata") or {}
    net = (m.get("network") or "").lower()
    try:
        port = int(m.get("destinationPort") or 0)
    except ValueError:
        port = 0
    name = "quic" if net == "udp" and port == 443 else PORTS.get(port, str(port) if port else "")
    return " · ".join(x for x in (net.upper(), name) if x)


def base_domain(host: str) -> str:
    """www.youtube.com -> youtube.com, news.bbc.co.uk -> bbc.co.uk (enough for a profile line)."""
    parts = host.split(".")
    if len(parts) >= 3 and parts[-2] in SECOND_LEVEL and len(parts[-1]) == 2:
        return ".".join(parts[-3:])
    return ".".join(parts[-2:]) if len(parts) >= 2 else host


def is_ip(text: str) -> bool:
    try:
        ipaddress.ip_address(text)
        return True
    except ValueError:
        return False


def why_of(conn: dict, cfg: dict) -> str:
    """The profile (or list, or «everything else») that sent a connection its way, in the user's words.
    sing-box only says which rule matched; the profile is found again by what that rule holds."""
    rule = conn.get("rule") or ""
    if not rule or rule.startswith("final"):
        return tr("Everything else")
    if "inbound=" in rule:
        return tr("XmelTunnel's own check")
    if "ip_is_private" in rule:
        return tr("Local network")
    profile = activity.matching_profile(conn, cfg)
    if profile:
        return profile["name"]
    return rule


def speed_text(down: float, up: float) -> str:
    if down < 1 and up < 1:
        return "—"
    return f"↓ {fmt_bytes(int(down))}/{tr('s')}  ↑ {fmt_bytes(int(up))}/{tr('s')}"


def traffic_text(down: int, up: int) -> str:
    return f"↓ {fmt_bytes(down)}  ↑ {fmt_bytes(up)}"


class Item(QTreeWidgetItem):
    """Sorts by hidden keys (bytes, speed), not by the shown text."""

    def __init__(self):
        super().__init__()
        self.keys: dict[int, object] = {}

    def __lt__(self, other):  # noqa: D105
        tree = self.treeWidget()
        col = tree.sortColumn() if tree else 0
        a = self.keys[col] if col in self.keys else self.text(col).lower()
        b = other.keys[col] if col in other.keys else other.text(col).lower()
        try:
            return a < b
        except TypeError:
            return str(a) < str(b)


class ConnectionsDialog(FramelessDialog):
    def __init__(self, parent, engine: core.Engine, select="", title="", query=None):
        super().__init__(parent, tr("Connections"))
        self.engine = engine
        self.win = parent
        self.route_query = None
        self.setMinimumSize(920, 560)
        self.resize(1180, 720)
        self._prev: dict[str, tuple[float, int, int]] = {}  # id -> (when, up, down): for the speed
        self._speed: dict[str, tuple[float, float]] = {}
        self._conns: list[dict] = []
        self._groups: dict[str, Item] = {}
        self._rows: dict[str, Item] = {}
        self._details = {}
        self._rules = None
        self._members = {}
        self._server_source = None
        self._endpoints = {}
        self._icons: dict[str, QIcon] = {}
        self._icon_provider = QFileIconProvider()
        self._sample = None
        lay = QVBoxLayout(self.body)
        lay.setContentsMargins(24, 16, 24, 16)
        lay.setSpacing(10)
        note = QLabel(tr("What goes where right now, program by program. If something goes the wrong way, select it "
                         "and add it to a profile."), objectName="note")
        note.setWordWrap(True)
        lay.addWidget(note)
        self.query = query
        if query:
            row = QHBoxLayout()
            value = "  +  ".join(s for s in (query.program, query.host) if s)
            match = QLabel()
            match.setTextFormat(Qt.TextFormat.PlainText)
            match.setText(value)
            match.setToolTip(value)
            match.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
            row.addWidget(match, 1)
            clear = QPushButton(tr("Clear route filter"), objectName="small")

            def clear_query():
                self.query = None
                match.hide()
                clear.hide()
                self.fill()

            clear.clicked.connect(clear_query)
            row.addWidget(clear)
            lay.addLayout(row)

        flt = QHBoxLayout()
        flt.setSpacing(8)
        self.search = QLineEdit()
        self.search.setPlaceholderText(tr("Search by program or site"))
        self.search.textChanged.connect(self.fill)
        flt.addWidget(self.search, 2)
        self.path = QComboBox()
        self.path.addItem(tr("All paths"), "")
        for key, label in TARGET_SHORT:
            if key != "block":  # refused connections never show up here
                self.path.addItem(tr(label), key)
        if select.startswith("srv:"):
            self.path.addItem("VPN · " + title, select)
        self.path.setCurrentIndex(max(0, self.path.findData(select)))
        self.path.currentIndexChanged.connect(self.fill)
        flt.addWidget(self.path, 1)
        b_open = QPushButton(tr("Expand all"), objectName="small")
        b_open.clicked.connect(lambda: self.tree.expandAll())
        flt.addWidget(b_open)
        b_shut = QPushButton(tr("Collapse all"), objectName="small")
        b_shut.clicked.connect(lambda: self.tree.collapseAll())
        flt.addWidget(b_shut)
        lay.addLayout(flt)

        self.tree = QTreeWidget()
        self.tree.setColumnCount(len(COLS))
        self.tree.setHeaderLabels([tr(c) for c in COLS])
        self.tree.headerItem().setToolTip(C_WHY, tr("The profile or list that sent it this way."))
        self.tree.headerItem().setToolTip(C_TRAFFIC, tr("↓ received, ↑ sent while the connection is open."))
        self.tree.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.tree.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.tree.setUniformRowHeights(True)
        self.tree.setAlternatingRowColors(False)
        self.tree.setSortingEnabled(True)
        self.tree.setAnimated(False)
        h = self.tree.header()
        h.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        h.setStretchLastSection(False)
        h.setSectionResizeMode(C_NAME, QHeaderView.ResizeMode.Stretch)
        for col, w in ((C_PROTO, 110), (C_PATH, 165), (C_WHY, 165), (C_TRAFFIC, 170), (C_SPEED, 190)):
            self.tree.setColumnWidth(col, w)
        self.tree.sortByColumn(C_SPEED, Qt.SortOrder.DescendingOrder)
        self.tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self.context_menu)
        self.tree.itemSelectionChanged.connect(self.show_buttons)
        self.tree.itemExpanded.connect(self.populate_group)
        lay.addWidget(self.tree, 1)

        self.status = QLabel(objectName="note")
        lay.addWidget(self.status)
        row = QHBoxLayout()
        self.b_close_conn = QPushButton(tr("Close connection"), objectName="small")
        self.b_close_conn.setToolTip(tr("The program opens it again, by the current profiles."))
        self.b_close_conn.clicked.connect(self.on_close_conn)
        row.addWidget(self.b_close_conn)
        row.addStretch()
        self.b_route = QPushButton(tr("Check route"), objectName="small")
        self.b_route.clicked.connect(self.on_route)
        row.addWidget(self.b_route)
        self.b_add = QPushButton(tr("Add to a profile…"), objectName="primary")
        self.b_add.clicked.connect(self.on_add)
        row.addWidget(self.b_add)
        close = QPushButton(tr("Close"))
        close.clicked.connect(self.accept)
        row.addWidget(close)
        for w in (self.b_close_conn, self.b_route, self.b_add, close):
            w.setSizePolicy(QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Fixed)
        lay.addLayout(row)

        self.timer = QTimer(self, interval=1500)
        self.timer.timeout.connect(self.poll)
        self.timer.start()
        self.show_buttons()
        self.poll()

    # --- data ---

    def poll(self) -> None:
        sample = self.engine.connections()
        if sample is not self._sample:
            self._sample = sample
            self.take(sample, getattr(self.engine, "_sampled_at", None) if sample else None)

    def take(self, conns: list[dict], sampled_at: float | None = None) -> None:
        now = sampled_at if sampled_at is not None else time.monotonic()
        speed, prev = {}, {}
        for c in conns:
            cid, up, down = c.get("id", ""), int(c.get("upload", 0)), int(c.get("download", 0))
            if cid in self._prev:
                t, u0, d0 = self._prev[cid]
                dt = max(now - t, 0.1)
                speed[cid] = (max(down - d0, 0) / dt, max(up - u0, 0) / dt)
            prev[cid] = (now, up, down)
        self._prev, self._speed, self._conns = prev, speed, conns
        self.fill()

    def visible(self) -> list[dict]:
        q = self.search.text().strip().lower()
        want = self.path.currentData()

        def matches(c):
            if self.query and not self.query.accepts(c):
                return False
            if want and want.startswith("srv:"):
                return routing.connection_server(c, self.engine.cfg) == want[4:]
            return not want or path_of(c) == want

        return [c for c in self._conns if matches(c)
                and (not q or q in site_of(c) or q in program_of(c).lower())]

    def icon_for(self, path: str) -> QIcon:
        if path.startswith(("\\\\", "//")):  # shell icon lookup on an unreachable network path may hang
            return QIcon()
        if path not in self._icons:
            self._icons[path] = self._icon_provider.icon(QFileInfo(path)) if path else QIcon()
        return self._icons[path]

    def fill(self) -> None:
        cfg = self.engine.cfg
        names = dict((k, tr(t)) for k, t in TARGET_SHORT)
        colors = {k: QColor(theme.C["t_" + k]) for k, _ in TARGET_SHORT}
        rows = self.visible()
        groups: dict[str, list[dict]] = {}
        for c in rows:
            groups.setdefault(program_of(c).lower() or SYSTEM, []).append(c)
        # A counter change does not change the route, program, site or reason.
        rules = (cfg.get("vpn_source"), cfg.get("vpn_server"), language(), tuple(
            (p["id"], p["name"], p["enabled"], p["target"], p.get("vpn_server"), tuple(p["entries"]))
            for p in cfg["profiles"]))
        if rules != self._rules or self._server_source is not cfg.get("servers"):
            self._server_source = cfg.get("servers")
            self._endpoints = {s["id"]: servers.display_name(s["name"]) for s in self._server_source or []}
            self._rules = rules
            self._details.clear()
        details = {}
        for c in rows:
            cid = c["id"]
            m = c.get("metadata") or {}
            signature = (m.get("processPath"), m.get("host"), m.get("destinationIP"), m.get("destinationPort"),
                         m.get("network"), c.get("rule"), tuple(c.get("chains") or []))
            old = self._details.get(cid)
            if old and old[0] == signature:
                details[cid] = old
            else:
                details[cid] = (signature, why_of(c, cfg), path_of(c), routing.connection_server(c, cfg))
        self._details, self._members = details, groups
        self._names, self._colors = names, colors
        self.tree.setSortingEnabled(False)
        # drop what is gone; the rest is updated in place, so expanded programs and the selection stay
        # A detached Qt parent owns its children. Detach stale rows before removing their parent.
        owners = {c["id"]: key for key, group in groups.items() for c in group}
        for cid, item in list(self._rows.items()):
            parent = item.parent()
            if cid not in owners or parent is not self._groups.get(owners[cid]):
                del self._rows[cid]
                if parent is not None:
                    parent.removeChild(item)
        for key in [k for k in self._groups if k not in groups]:
            self.tree.takeTopLevelItem(self.tree.indexOfTopLevelItem(self._groups.pop(key)))
        total_down = total_up = 0.0
        for key, conns in groups.items():
            g = self._groups.get(key)
            if g is None:
                g = self._groups[key] = Item()
                g.setData(0, Qt.ItemDataRole.UserRole, ("group", key))
                g.setChildIndicatorPolicy(QTreeWidgetItem.ChildIndicatorPolicy.ShowIndicator)
                f = g.font(C_NAME)
                f.setBold(True)
                g.setFont(C_NAME, f)
                self.tree.addTopLevelItem(g)
            proc_path = (conns[0].get("metadata") or {}).get("processPath") or ""
            title = program_of(conns[0]) or tr("System and unknown")
            g.setText(C_NAME, f"{title}  ({len(conns)})")
            g.setIcon(C_NAME, self.icon_for(proc_path))
            g.setToolTip(C_NAME, proc_path or tr("sing-box could not tell which program this is (often Windows itself)."))
            g.keys[C_NAME] = title.lower()
            paths = sorted({details[c["id"]][2] for c in conns})
            g.setText(C_PATH, ", ".join(names.get(p, p) for p in paths))
            g.setForeground(C_PATH, colors.get(paths[0], QColor(theme.C["text"])) if len(paths) == 1
                            else QColor(theme.C["text_dim"]))
            whys = sorted({details[c["id"]][1] for c in conns})
            g.setText(C_WHY, whys[0] if len(whys) == 1 else tr("{n} reasons", n=len(whys)))
            g.setToolTip(C_WHY, "\n".join(whys))
            down = sum(int(c.get("download", 0)) for c in conns)
            up = sum(int(c.get("upload", 0)) for c in conns)
            s_down = sum(self._speed.get(c.get("id", ""), (0, 0))[0] for c in conns)
            s_up = sum(self._speed.get(c.get("id", ""), (0, 0))[1] for c in conns)
            total_down, total_up = total_down + s_down, total_up + s_up
            g.setText(C_TRAFFIC, traffic_text(down, up))
            g.keys[C_TRAFFIC] = down + up
            g.setText(C_SPEED, speed_text(s_down, s_up))
            g.keys[C_SPEED] = s_down + s_up
            g.keys[C_PROTO] = ""
            if g.isExpanded():
                self.populate_group(g)
        self.tree.setSortingEnabled(True)
        running = self.engine.state["route"]["status"] == "running"
        self.status.setText(tr("Programs: {p} · connections: {n} · ↓ {down}/s ↑ {up}/s", p=len(groups),
                               n=len(rows), down=fmt_bytes(int(total_down)), up=fmt_bytes(int(total_up)))
                            if running else tr("The VPN is not connected: nothing to show."))
        self.show_buttons()

    def populate_group(self, g: Item) -> None:
        kind, key = g.data(0, Qt.ItemDataRole.UserRole) or ("", "")
        if kind != "group":
            return
        for c in self._members.get(key, ()):
            cid = c["id"]
            it = self._rows.get(cid)
            if it is None:
                it = self._rows[cid] = Item()
                it.setData(0, Qt.ItemDataRole.UserRole, ("conn", cid))
                g.addChild(it)
            detail = self._details[cid]
            if getattr(it, "detail", None) is not detail:
                it.detail = detail
                _, why, path, sid = detail
                meta = c.get("metadata") or {}
                site = site_of(c)
                port = meta.get("destinationPort")
                it.setText(C_NAME, f"{site}:{port}" if port and is_ip(site) else site or "—")
                it.setToolTip(C_NAME, f"→ {meta.get('destinationIP') or site}:{port}")
                it.keys[C_NAME] = site
                it.setText(C_PROTO, protocol_of(c))
                node = self._endpoints.get(sid)
                label = self._names.get(path, path) + (" · " + node if node else "")
                it.setText(C_PATH, label)
                it.setToolTip(C_PATH, label)
                it.setForeground(C_PATH, self._colors.get(path) or QColor(theme.C["text"]))
                it.setText(C_WHY, why)
                it.setToolTip(C_WHY, c.get("rule") or "")
            counts = int(c.get("download", 0)), int(c.get("upload", 0))
            if getattr(it, "counts", None) != counts:
                it.counts = counts
                it.keys[C_TRAFFIC] = sum(counts)
                it.setText(C_TRAFFIC, traffic_text(*counts))
            speeds = self._speed.get(cid, (0.0, 0.0))
            if getattr(it, "speeds", None) != speeds:
                it.speeds = speeds
                it.keys[C_SPEED] = sum(speeds)
                it.setText(C_SPEED, speed_text(*speeds))

    def selected(self) -> tuple[str, list[dict]]:
        """("group" | "conn" | "", the connections of the selected row)."""
        items = self.tree.selectedItems()
        if not items:
            return "", []
        kind, key = items[0].data(0, Qt.ItemDataRole.UserRole) or ("", "")
        if kind == "conn":
            return kind, [c for c in self._conns if c.get("id") == key]
        return kind, [c for c in self._conns if (program_of(c).lower() or SYSTEM) == key]

    def show_buttons(self) -> None:
        kind, conns = self.selected()
        self.b_add.setEnabled(bool(conns) and not (kind == "group" and not program_of(conns[0])))
        self.b_close_conn.setEnabled(bool(conns))
        self.b_route.setEnabled(self.query_for(kind, conns) is not None)
        self.b_close_conn.setText(tr("Close all of the program") if kind == "group" else tr("Close connection"))

    @staticmethod
    def query_for(kind, conns):
        if not conns:
            return None
        meta = conns[0].get("metadata") or {}
        program = program_of(conns[0]) if kind == "group" else meta.get("processPath") or ""
        site = site_of(conns[0]) if kind == "conn" else ""
        for field in ("program", "site"):
            value = program if field == "program" else site
            try:
                route_preview.Query.parse(**{field: value})
            except ValueError:
                if field == "program":
                    program = ""
                else:
                    site = meta.get("destinationIP") or ""
                    try:
                        route_preview.Query.parse(site=site)
                    except ValueError:
                        site = ""
        return route_preview.Query.parse(program, site) if program or site else None

    def on_route(self):
        self.route_query = self.query_for(*self.selected())
        if self.route_query:
            self.accept()

    def context_menu(self, pos):
        item = self.tree.itemAt(pos)
        if item is None:
            return
        self.tree.setCurrentItem(item)
        menu = QMenu(self)
        check = menu.addAction(tr("Check route"))
        check.setEnabled(self.b_route.isEnabled())
        check.triggered.connect(self.on_route)
        add = menu.addAction(tr("Add to a profile…"))
        add.setEnabled(self.b_add.isEnabled())
        add.triggered.connect(self.on_add)
        menu.exec(self.tree.viewport().mapToGlobal(pos))
        menu.deleteLater()

    # --- actions ---

    def on_close_conn(self) -> None:
        _, conns = self.selected()
        ids = [c["id"] for c in conns if c.get("id")]

        def close_all():
            for cid in ids:
                self.engine.close_connection(cid)

        if ids:
            run_bg(self, close_all, lambda _: self.poll())

    def lines_for(self, kind: str, conns: list[dict]) -> list[tuple[str, str]]:
        """(menu title, profile line) of what the selection can be added as."""
        out = []
        prog = program_of(conns[0]) if conns else ""
        if kind == "conn":
            site = site_of(conns[0])
            if site and is_ip(site):
                out.append((tr("Address {ip}", ip=site), site))
            elif site:
                base = base_domain(site)
                out.append((tr("Site {site} (with subdomains)", site=base), base))
                if base != site:
                    out.append((tr("Only {site}", site=site), site))
        if prog:
            out.append((tr("Program {name} (all its traffic)", name=prog), prog))
        return out

    def on_add(self) -> None:
        kind, conns = self.selected()
        lines = self.lines_for(kind, conns) if conns else []
        if not lines:
            return
        names = dict((k, tr(t)) for k, t in TARGET_SHORT)
        menu = QMenu(self)
        for title, line in lines:
            sub = menu.addMenu(title)
            for p in self.engine.cfg["profiles"]:
                label = f"{p['name']}  →  {names.get(p['target'], p['target'])}"
                if not p.get("enabled"):
                    label += "  (" + tr("off") + ")"
                sub.addAction(label).triggered.connect(lambda _=False, pid=p["id"], ln=line: self.add_to(pid, ln))
            sub.addSeparator()
            sub.addAction(tr("New profile…")).triggered.connect(lambda _=False, ln=line: self.new_profile(ln))
        menu.exec(QCursor.pos())

    def add_to(self, pid: str, line: str) -> None:
        p = next((x for x in self.engine.cfg["profiles"] if x["id"] == pid), None)
        if not p:
            return
        draft = dict(p, entries=p["entries"] + [line])
        hits = conflicts.find(self.engine.cfg, draft)
        if hits and set(hits).difference(conflicts.find(self.engine.cfg)):
            from xmeltunnel.ui.dialogs import ProfileDialog

            editor = ProfileDialog(self, self.engine, draft)
            if editor.exec():
                self.win.refresh()
            return
        if self.engine.add_entry(pid, line):
            self.status.setText(tr("Added {line} to «{name}». Open connections keep their way until they reconnect.",
                                   line=line, name=p["name"]))
        else:
            self.status.setText(tr("{line} is already in «{name}».", line=line, name=p["name"]))
        self.win.refresh()

    def new_profile(self, line: str) -> None:
        from xmeltunnel.ui.dialogs import ProfileDialog

        d = ProfileDialog(self, self.engine)
        d.name.setText(line)
        d.entries.setPlainText(line)
        d.exec()
        self.win.refresh()

    def done(self, r):  # noqa: D102
        self.timer.stop()
        if not getattr(self, "_jobs", []):
            self.deleteLater()
        super().done(r)
