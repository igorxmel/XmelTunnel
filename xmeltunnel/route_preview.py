"""Read-only prediction of TUN routes. Never resolve a name or send traffic to the supplied site."""
from __future__ import annotations

import ipaddress
import ntpath
import os
import re
import subprocess
from dataclasses import dataclass
from functools import lru_cache
from urllib.parse import urlsplit

from xmeltunnel import routing


@dataclass(frozen=True)
class Query:
    program: str
    host: str

    @classmethod
    def parse(cls, program="", site=""):
        program = program.strip().strip('"').strip()
        if program:
            program = ntpath.normpath(os.path.expandvars(program)).casefold()
            if not program.endswith(".exe") or ntpath.basename(program) == ".exe" or any(
                    ch in program for ch in '<>"|?*'):
                raise ValueError("Enter an .exe name or its full path.")
        host = ""
        if site.strip():
            try:
                raw = site.strip()
                try:
                    host = str(ipaddress.ip_address(raw))
                except ValueError:
                    url = urlsplit(raw if "://" in raw else "//" + raw)
                    if url.scheme not in ("", "http", "https") or url.username is not None:
                        raise ValueError
                    _ = url.port
                    host = (url.hostname or "").rstrip(".").encode("idna").decode("ascii").lower()
                try:
                    host = str(ipaddress.ip_address(host))
                    if "%" in host:
                        raise ValueError
                except ValueError:
                    if (len(host) > 253 or not host or re.fullmatch(r"[0-9.]+", host) or
                            any(not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label)
                                for label in host.split("."))):
                        raise ValueError
            except (ValueError, UnicodeError):
                raise ValueError("Enter a domain, web address or IP without credentials.") from None
        return cls(program, host)

    def accepts(self, conn):
        meta = conn.get("metadata") or {}
        if self.program:
            path = ntpath.normpath(meta.get("processPath") or "").casefold()
            if self.program != (path if ntpath.dirname(self.program) else ntpath.basename(path)):
                return False
        if not self.host:
            return True
        for value in (meta.get("host"), meta.get("destinationIP")):
            if not value:
                continue
            value = value.rstrip(".").lower()
            if value == self.host:
                return True
            try:
                if ":" in value and str(ipaddress.ip_address(value)) == self.host:
                    return True
                if not value.isascii() and value.encode("idna").decode("ascii") == self.host:
                    return True
            except (ValueError, UnicodeError):
                continue
        return False


@dataclass(frozen=True)
class Match:
    target: str
    profile: str = ""
    entry: str = ""
    sid: str = ""
    reason: str = ""


@dataclass(frozen=True)
class Forecast:
    first: Match
    other: Match | None = None
    incomplete: tuple = ()
    pac: str = ""
    ip_dependent: bool = False
    path_dependent: bool = False


@lru_cache(maxsize=2)
def _checked_executable(path, signature):
    return routing.file_sha256(path) == routing.SING_BOX_EXE_SHA256


def _stamp(path):
    stat = os.stat(path)
    return stat.st_size, stat.st_mtime_ns


@lru_cache(maxsize=64)
def _list_match(exe, path, stamp, host):
    # The binary matcher supports regexes, suffixes and IP networks. Only a normalized host is passed.
    res = subprocess.run([exe, "rule-set", "match", "-f", "binary", path, host, "--disable-color"],
                         capture_output=True, timeout=4, check=True, creationflags=routing.NO_WINDOW)
    response = (res.stdout + res.stderr).strip()
    if response and b"match rules." not in response:
        raise ValueError("Unknown rule-set result")
    return bool(response)


def in_list(data, tag, host):
    path = os.path.join(routing.lists_dir(data), tag + ".srs")
    stamp = _stamp(path)
    exe = routing.sing_box_path(data)
    if not _checked_executable(exe, _stamp(exe)):
        raise ValueError("Unverified rule-set reader")
    return _list_match(exe, path, stamp, host)


def _domain(host, domains):
    return next((d for d in domains if host == d or host.endswith("." + d)), "")


def _explicit(parsed, program, host, ip):
    if program:
        for key in ("paths", "folders", "procs"):
            for raw in parsed[key]:
                value = raw.casefold()
                if (key == "paths" and program == value or key == "folders" and program.startswith(value)
                        or key == "procs" and ntpath.basename(program) == value):
                    return raw
    if ip:
        return next((net for net in parsed["cidrs"] if ip in ipaddress.ip_network(net)), "")
    return _domain(host, parsed["domains"])


def predict(cfg, query, data, server_ip="", adapter=None, *, lookup=in_list, cancelled=lambda: False):
    """Use the generator's fixed priority tiers, including its exceptions before profile rules."""
    try:
        ip = ipaddress.ip_address(query.host)
    except ValueError:
        ip = None
    if ip:
        if ip.is_loopback or ip.is_link_local or any(ip in net for net in _LOCAL):
            return Forecast(Match("direct", reason="local"))
        if ip.version == 6:
            return Forecast(Match("block", reason="ipv6"))
        if ip in _FAKE:
            return Forecast(Match("unknown", reason="fakeip"))

    builtin = cfg.get("vpn_source") == "servers"
    available = {s["id"] for s in cfg.get("servers") or []} if builtin else set()
    main = bool(routing.chosen_servers(cfg)) if builtin else bool(adapter)
    pick = cfg.get("vpn_server") or "auto"
    primary = routing.effective_server(cfg, pick, available) if builtin and not pick.startswith("auto") else ""
    if not server_ip:
        server_ip = cfg.get("server", "").split("@")[-1] if cfg.get("server_mode") != "link" else ""
    try:
        server_ip = str(ipaddress.IPv4Address(server_ip))
    except ValueError:
        server_ip = ""
    if ip and query.host == server_ip:
        via = cfg.get("require_vpn")
        return Forecast(Match(("vpn" if main else "block") if via else "direct",
                              sid=primary if via and main else "", reason="transport"))
    server = bool(routing._server_link(cfg) or (cfg.get("ss_key") and server_ip))
    server_ready = server and cfg.get("server_enabled", True) and (main or not cfg.get("require_vpn"))

    def destination(target, pid="", entry="", pin=""):
        if target == "vpn":
            pin = routing.effective_server(cfg, pin, available)
            if pin and pin not in available:
                return Match("block", pid, entry, reason="pin")
            if not pin and not main:
                return Match("block", pid, entry, reason="vpn")
            return Match("vpn", pid, entry, pin or primary)
        if target == "server" and not server_ready:
            return Match("block", pid, entry, reason="server")
        return Match(target, pid, entry)

    first = other = None
    missing = []
    pac = ""
    by_ip = by_path = False
    enabled = sorted((p for p in cfg["profiles"] if p.get("enabled")), key=routing.profile_priority)
    for p in enabled:
        if cancelled():
            return None
        parsed = routing.parse_list(p["entries"])
        if p["target"] == "server":
            if not pac and cfg.get("server_enabled", True) and _domain(query.host, parsed["domains"]):
                pac = p["id"]
            if not server:
                continue
        if other:
            continue
        entry = _explicit(parsed, query.program, query.host, ip)
        path_possible = ip_possible = False
        if not entry and not first:
            if query.program and not ntpath.dirname(query.program):
                path_possible = bool(parsed["folders"] or any(
                    ntpath.basename(x).casefold() == query.program for x in parsed["paths"]))
            if query.host and not ip:
                ip_possible = bool(parsed["cidrs"] or any(routing.LISTS[lid].get("geoip") for lid in parsed["lists"]))
        if query.host and not entry:
            for lid in parsed["lists"]:
                for tag, _ in routing.list_rule_sets(lid):
                    if tag.startswith("geoip-") != bool(ip):
                        continue
                    if cancelled():
                        return None
                    try:
                        if lookup(data, tag, query.host):
                            entry = "list:" + lid
                            break
                    except (OSError, ValueError, subprocess.SubprocessError):
                        if not first and lid not in missing:
                            missing.append(lid)
                if entry:
                    break
        if not entry:
            by_path |= path_possible
            by_ip |= ip_possible
            continue
        match = destination(p["target"], p["id"], entry, p.get("vpn_server"))
        if not first:
            first = match
        elif (first.target, first.sid) != (match.target, match.sid):
            other = match
    first = first or destination(cfg.get("route_default") or "direct")
    return Forecast(first, other, tuple(missing), pac, by_ip, by_path)


_LOCAL = tuple(ipaddress.ip_network(net) for net in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "fc00::/7"))
_FAKE = ipaddress.ip_network("198.18.0.0/15")
