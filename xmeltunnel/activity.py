"""Attribute a snapshot of local sing-box connections to profiles without doing I/O."""
from __future__ import annotations

import ipaddress
import ntpath
import re
from collections import defaultdict
from functools import lru_cache

from xmeltunnel import profiles, routing


def site_of(conn: dict) -> str:
    meta = conn.get("metadata") or {}
    return (meta.get("host") or meta.get("destinationIP") or "").rstrip(".").lower()


def program_of(conn: dict) -> str:
    return ntpath.basename((conn.get("metadata") or {}).get("processPath") or "")


@lru_cache(maxsize=256)
def _criteria(lines: tuple):
    parsed = routing.parse_list(lines)
    return (set(parsed["domains"]), {x.lower() for x in parsed["procs"]},
            {x.lower() for x in parsed["paths"]}, tuple(x.lower() for x in parsed["folders"]),
            tuple(ipaddress.ip_network(x, strict=False) for x in parsed["cidrs"]),
            {tag for lid in parsed["lists"] for tag, _ in routing.list_rule_sets(lid)})


def _destination(conn: dict):
    meta = conn.get("metadata") or {}
    host = site_of(conn)
    suffixes = []
    while host:
        suffixes.append(host)
        host = host.partition(".")[2]
    rule = conn.get("rule") or ""
    tags = re.findall(r"geo(?:site|ip)-[\w-]+", rule) if "geo" in rule else ()
    return suffixes, meta.get("destinationIP") or (suffixes[0] if suffixes else ""), tags


def _match_app(criteria, path: str) -> bool:
    _, procs, paths, folders, _, _ = criteria
    return bool(path in paths or (procs and ntpath.basename(path) in procs) or (folders and path.startswith(folders)))


def _match_site(criteria, dest) -> bool:
    domains, _, _, _, networks, tags = criteria
    suffixes, address, rule_tags = dest
    if not domains.isdisjoint(suffixes) or not tags.isdisjoint(rule_tags):
        return True
    if networks:
        try:
            ip = ipaddress.ip_address(address)
            return any(ip in net for net in networks)
        except ValueError:
            pass
    return False


def matches(profile: dict, conn: dict) -> bool:
    criteria = _criteria(tuple(profile["entries"]))
    path = ((conn.get("metadata") or {}).get("processPath") or "").lower()
    return _match_app(criteria, path) or _match_site(criteria, _destination(conn))


def matching_profile(conn: dict, cfg: dict) -> dict | None:
    path = routing.connection_path(conn)
    chain = conn.get("chains") or []
    # Existing connections can outlive a switch. Attribute them to their original selector.
    sid = next((t[4:] for t in chain if t.startswith("pin-")), None)
    if not sid:
        sid = cfg.get("vpn_server") if "vpn" in chain else routing.connection_server(conn, cfg)
    fallback = None
    proc = ((conn.get("metadata") or {}).get("processPath") or "").lower()
    dest = _destination(conn)
    for p in cfg.get("profiles") or []:
        if not p.get("enabled") or p.get("target") != path:
            continue
        pin = p.get("vpn_server")
        if pin and pin != sid:
            continue
        criteria = _criteria(tuple(p["entries"]))
        if _match_app(criteria, proc) or _match_site(criteria, dest):
            if pin:
                return p
            if fallback is None:
                fallback = p
    return fallback


def attach(cfg: dict, apps: dict, connections: list[dict], watched_profiles=None) -> dict:
    """Attach observed routes to watched processes. Other matching programs appear under sites/lists."""
    if not connections:
        return {}
    by_path = defaultdict(list)
    for c in connections:
        if "inbound=check-" in (c.get("rule") or ""):
            continue
        path = (c.get("metadata") or {}).get("processPath") or ""
        by_path[path].append((_destination(c), (routing.connection_path(c), routing.connection_server(c, cfg))))
    more = {}
    if watched_profiles is None:
        watched_profiles = [(p, profiles.watched_apps(p)) for p in cfg["profiles"]]
    for p, watchers in watched_profiles:
        pid = p["id"]
        criteria = _criteria(tuple(p["entries"]))
        extra = defaultdict(set)
        for path, group in by_path.items():
            watched = [apps[(pid, i)] for i, app in enumerate(watchers) if profiles.app_matches(app, path)]
            if not watched and not p["enabled"]:
                continue
            match_all = _match_app(criteria, path.lower())
            matches_here = {route for dest, route in group if match_all or _match_site(criteria, dest)}
            if not matches_here:
                continue
            if not watched:
                extra[ntpath.basename(path)].update(matches_here)
            for a in watched:
                a.setdefault("routes", set()).update(matches_here)
        if extra:
            more[pid] = dict(extra)
    return more
