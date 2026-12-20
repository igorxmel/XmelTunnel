"""Opt-in ordered failover for sing-box selectors. Only new connections change routes."""
from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass

from xmeltunnel import pinger, routing

FAILURES = 3
HOLD = 60
RECHECK = 20


class Selectors:
    def __init__(self, port):
        self.port = port
        self.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))

    def _url(self, tag):
        return f"http://127.0.0.1:{self.port}/proxies/{urllib.parse.quote(tag, safe='')}"

    def selected(self, tag, members):
        with self.opener.open(self._url(tag), timeout=2) as response:
            data = json.load(response)
        expected = ["srv-" + sid for sid in members]
        if data.get("all") != expected or data.get("now") not in expected:
            raise ValueError("Selector configuration changed")
        return data["now"][4:]

    def select(self, tag, members, sid):
        if sid not in members:
            raise ValueError("Not a configured backup")
        request = urllib.request.Request(self._url(tag), data=json.dumps({"name": "srv-" + sid}).encode(),
                                         headers={"Content-Type": "application/json"}, method="PUT")
        with self.opener.open(request, timeout=2):
            pass
        if self.selected(tag, members) != sid:
            raise ValueError("Selector did not change")

    def delay(self, sid):
        try:
            return pinger._delay(self.port, "srv-" + sid, routing.LIVE_URL)
        except urllib.error.HTTPError as error:
            if error.code in (408, 503, 504):
                return None
            raise  # a local API error must not count as a failed server


@dataclass
class Policy:
    current: str = ""
    fails: int = 0
    restored: int = 0
    since: float = 0
    checked: float = 0
    last_sample: float = -1
    exhausted: bool = False

    def reset(self, sid, now):
        self.current = sid
        self.fails = self.restored = 0
        self.since = now
        self.checked = now - RECHECK
        self.last_sample = -1
        self.exhausted = False

    def consider(self, members, sample, now, probe):
        """One count per distinct measurement. A working alternative must be verified before switching."""
        at, delay = sample
        if at <= self.last_sample or now - at > 20:
            return
        if self.last_sample >= 0 and at - self.last_sample > 45:
            self.fails = self.restored = 0
        self.last_sample = at
        if delay is None:
            self.restored = 0
            self.fails += 1
            if self.fails < FAILURES or (self.exhausted and now - self.checked < RECHECK):
                return
            self.checked = now
            for sid in members:
                if sid != self.current and probe(sid) is not None:
                    return sid
            self.exhausted = True
            return
        self.fails = 0
        self.exhausted = False
        preferred = members[0]
        if self.current == preferred or now - self.checked < RECHECK:
            return
        self.checked = now
        self.restored = self.restored + 1 if probe(preferred) is not None else 0
        if self.restored >= 2 and now - self.since >= HOLD:
            return preferred


class Controller:
    """One bounded worker runs the groups in turn. No requests for unassigned subscription entries."""
    def __init__(self, api):
        self.api = api
        self.policies = {}
        self.due = {}
        self.last_switch = None

    def poll(self, groups, now, main_sample, valid, record):
        self.last_switch = None
        self.contacted = False
        for sid in list(self.policies):
            if sid not in groups or self.policies[sid][0] != groups[sid]:
                del self.policies[sid]
                self.due.pop(sid, None)
        if not groups:
            return
        primary = min(groups, key=lambda sid: self.due.get(sid, 0))
        if self.due.get(primary, 0) > now:
            return
        tag, members = groups[primary]
        self.due[primary] = now + (4 if tag == "vpn" else 10)
        state = self.policies.setdefault(primary, (groups[primary], Policy()))[1]
        selected = self.api.selected(tag, members)
        self.contacted = True
        if not valid():
            return
        if selected != state.current:
            state.reset(selected, now)
            if tag == "vpn" and main_sample:
                state.last_sample = main_sample[0]  # may belong to a previous selection

        def probe(sid):
            if not valid():
                raise InterruptedError
            value = self.api.delay(sid)
            if valid():
                record(sid, value)
            return value

        sample = main_sample if tag == "vpn" else (now, probe(selected))
        if not sample:
            return
        target = state.consider(members, sample, now, probe)
        if target and valid() and self.api.selected(tag, members) == selected and valid():
            self.api.select(tag, members, target)
            self.last_switch = (primary, selected, target, "return" if sample[1] is not None else "switch")
            state.reset(target, now)
            if tag == "vpn":
                state.last_sample = sample[0]

    def observed(self, primary):
        return primary in self.policies and bool(self.policies[primary][1].current)

    def snapshot(self):
        changed = {sid: p.current for sid, (_, p) in self.policies.items() if p.current and p.current != sid}
        failed = tuple(sid for sid, (_, p) in self.policies.items() if p.exhausted)
        return changed, failed
