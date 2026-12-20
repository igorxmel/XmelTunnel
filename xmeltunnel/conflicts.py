"""Static overlaps between explicit TUN rules. No DNS, downloads or changes to the profiles."""
from __future__ import annotations

import ipaddress
import ntpath
from collections import defaultdict
from dataclasses import dataclass

from xmeltunnel import routing


@dataclass(frozen=True)
class Overlap:
    entry: str
    winner: str
    other: str
    winner_rule: str
    other_rule: str


def _parents(kind, key, prefixes):
    """The rule itself and all broader rules that include this exact intersection."""
    yield kind, key
    if kind == "domains":
        while "." in key:
            key = key.partition(".")[2]
            yield kind, key
    elif kind in ("paths", "folders"):
        if kind == "paths":
            yield "procs", ntpath.basename(key)
        for i, char in enumerate(key[:-1]):
            if char == "\\":
                yield "folders", key[:i + 1]
    elif kind == "cidrs":
        for length in prefixes[key.version]:
            if length < key.prefixlen:
                yield kind, key.supernet(new_prefix=length)


def _destination(p, cfg, available):
    if p["target"] != "vpn":
        return p["target"]
    sid = p.get("vpn_server")
    if sid and routing.effective_server(cfg, sid, available) not in available:
        return "block"
    if cfg.get("vpn_source") == "servers":
        return "vpn:" + (sid or cfg.get("vpn_server") or "auto")
    return "vpn"


def find(cfg: dict, draft: dict | None = None) -> list[Overlap]:
    """Substitute an edited profile in place. A new draft goes last, just like upsert_profile."""
    ps = list(cfg.get("profiles") or [])
    if draft:
        index = next((i for i, p in enumerate(ps) if p["id"] == draft["id"]), len(ps))
        ps[index:index + 1] = [draft]
    enabled = sorted((p for p in ps if p.get("enabled")), key=routing.profile_priority)
    available = {s["id"] for s in cfg.get("servers") or []} if cfg.get("vpn_source") == "servers" else set()
    routes = [_destination(p, cfg, available) for p in enabled]
    if len(set(routes)) < 2:
        return []
    has_server = bool(cfg.get("ss_key") or routing._server_link(cfg))
    rules = defaultdict(dict)
    prefixes = defaultdict(set)
    for i, p in enumerate(enabled):
        if p["target"] == "server" and not has_server:
            continue  # PAC is evaluated by an application, outside the TUN rule order.
        for kind, entries in routing.parse_list(p["entries"]).items():
            if kind == "bad":
                continue
            for raw in entries:
                shown = "list:" + raw if kind == "lists" else raw
                key = raw.casefold()
                if kind == "cidrs":
                    key = ipaddress.ip_network(key)
                    prefixes[key.version].add(key.prefixlen)
                rules[kind, key][i] = shown
    overlaps = []
    for (kind, key), exact in rules.items():
        matches = {}
        for parent in _parents(kind, key, prefixes):
            for i, entry in rules.get(parent, {}).items():
                matches.setdefault(i, entry)
        first = min(matches)
        for i in sorted(matches):
            # Two broader rules are handled at their own intersection.
            if routes[i] == routes[first] or (i not in exact and first not in exact):
                continue
            overlaps.append(Overlap(next(iter(exact.values())), enabled[first]["id"], enabled[i]["id"],
                                    matches[first], matches[i]))
    return overlaps
