"""Bounded local network history. Persist only timestamps, fixed codes and opaque node references."""
from __future__ import annotations

import hashlib
import json
import os
import re
import socket
import ssl
import threading
import time
import urllib.error
from collections import deque
from typing import NamedTuple

LIMIT = 150
KINDS = {
    "switch", "return", "selection", "observed", "missing", "exhausted", "available",
    "failed", "answered", "offline", "network", "resume", "settled", "rebound",
    "adapter", "helper", "start", "rights", "tunnel", "process", "empty", "control",
}
SCOPES = {"vpn", "profile", "server", "network"}
CAUSES = {"", "timeout", "dns", "refused", "closed", "tls", "unreachable", "http", "unknown"}


def reference(sid):
    return hashlib.sha256(sid.encode()).hexdigest()[:16] if sid else ""


def cause(exc):
    """Classify a probe failure without keeping raw exception text, URLs or host names."""
    if isinstance(exc, urllib.error.HTTPError):
        return "http"
    err = getattr(exc, "reason", exc)
    if isinstance(err, socket.gaierror):
        return "dns"
    if isinstance(err, ssl.SSLError):
        return "tls"
    code = getattr(err, "winerror", None) or getattr(err, "errno", None)
    if isinstance(err, TimeoutError) or code in (10060, 110):
        return "timeout"
    if isinstance(err, ConnectionRefusedError) or code in (10061, 111):
        return "refused"
    if isinstance(err, (ConnectionResetError, BrokenPipeError, ConnectionAbortedError)) or code in (10054, 10053):
        return "closed"
    if code in (10050, 10051, 10065, 101, 113):
        return "unreachable"
    return "unknown"


class Event(NamedTuple):
    at: int
    kind: str
    scope: str
    primary: str
    old: str
    new: str
    reason: str

    def valid(self):
        return (type(self.at) is int and 0 <= self.at < 4102444800
                and all(isinstance(s, str) for s in self[1:])
                and self.kind in KINDS and self.scope in SCOPES and self.reason in CAUSES
                and all(not s or re.fullmatch("[0-9a-f]{16}", s) for s in self[3:6]))


class Journal:
    def __init__(self):
        self._lock = threading.Lock()
        self._rows = deque(maxlen=LIMIT)
        self._dirty = threading.Event()
        self._closed = threading.Event()
        self._cleared = False
        self._revision = 0
        self._error = False

    def record(self, kind, scope="vpn", primary="", old="", new="", reason=""):
        item = Event(int(time.time()), kind, scope, reference(primary), reference(old), reference(new), reason)
        if self._closed.is_set() or not item.valid():
            return
        with self._lock:
            if self._rows and self._rows[-1][1:] == item[1:] and 0 <= item.at - self._rows[-1].at < 30:
                return
            self._rows.append(item)
            self._revision += 1
            self._dirty.set()

    def clear(self):
        with self._lock:
            self._cleared = True
            self._rows.clear()
            self._revision += 1
            self._dirty.set()

    def snapshot(self):
        with self._lock:
            return self._revision, tuple(reversed(self._rows)), self._error

    def _read(self, path):
        try:
            with open(path, encoding="utf-8") as f:
                rows = json.loads(f.read(128 * 1024))
        except (OSError, ValueError, RecursionError):
            return
        if not isinstance(rows, list):
            return
        events = [Event(*row) for row in rows[-LIMIT:] if isinstance(row, list) and len(row) == len(Event._fields)]
        with self._lock:
            if not self._cleared:
                self._rows = deque([e for e in events if e.valid()] + list(self._rows), maxlen=LIMIT)
                self._revision += 1

    def close(self):
        self._closed.set()
        self._dirty.set()

    def run(self, folder):
        """One writer, never called on the GUI thread. Coalesce bursts such as wake + adapter changes."""
        path = os.path.join(folder, "network-events.json")
        self._read(path)
        while True:
            self._dirty.wait()
            self._closed.wait(.15)
            with self._lock:
                self._dirty.clear()
                saved = self._revision
                rows = tuple(self._rows)
            try:
                with open(path + ".tmp", "w", encoding="utf-8") as stream:
                    json.dump(rows, stream, separators=(",", ":"))
                os.replace(path + ".tmp", path)
                failed = False
            except OSError:
                failed = True
            with self._lock:
                self._error = failed
                if self._closed.is_set() and self._revision == saved:
                    return


class Health:
    """One outage and one recovery per route. Discard samples from an old path or network."""
    def __init__(self):
        self.reset()

    def reset(self):
        self.failed = 0
        self.last = 0
        self.reason = ""

    def sample(self, journal, scope, sid, now, reason):
        if now - self.last > 25:
            self.reset()
        self.last = now
        if reason:
            self.reason = reason if not self.failed or self.reason == reason else "unknown"
            self.failed += 1
            if self.failed == 3:
                journal.record("failed", scope, sid, reason=self.reason)
        else:
            if self.failed >= 3:
                journal.record("answered", scope, sid)
            self.reset()
