"""Live per-route counters and on-demand latency samples for pinned and observed VPN nodes."""
from __future__ import annotations

import http.client
import threading
import time
import urllib.error
from collections import deque

from xmeltunnel import pinger, routing


def manual_id(cfg: dict, available=None) -> str:
    pick = cfg.get("vpn_server") or "auto"
    if cfg.get("vpn_source") != "servers" or pick.startswith("auto"):
        return ""
    if available is not None:
        return routing.effective_server(cfg, pick, available)
    return cfg.get("_switched", {}).get(pick, pick)


def targets(cfg: dict, counts: dict) -> set[str]:
    if cfg.get("vpn_source") != "servers":
        return set()
    ids = {p["vpn_server"] for p in routing.pinned_profiles(cfg)}
    ids.update(k[4:] for k in counts if k.startswith("srv:"))
    ids.discard(manual_id(cfg))  # the existing primary HTTPS worker already tests it
    for primary, (_, members) in routing.backup_groups(cfg).items():
        ids.discard(primary)
        ids.discard(cfg.get("_switched", {}).get(primary, members[0]))
    return ids.intersection(s["id"] for s in cfg.get("servers") or [])


class NodeMonitor:
    """One writer for traffic. No network I/O on the UI thread, no polling of an entire subscription."""
    def __init__(self):
        self._lock = threading.Lock()
        self._visible = False
        self._epoch = 0
        self._pending = set()
        self._due = {}
        self._history = {}
        self._sample = (0, {})
        self._recent = {}

    def set_visible(self, visible):
        with self._lock:
            self._visible = visible
            if not visible:
                self._invalidate()

    def _invalidate(self):
        self._epoch += 1
        self._history.clear()
        self._due.clear()

    def stopped(self):
        with self._lock:
            if self._sample[0]:
                self._invalidate()
                self._recent.clear()
                self._sample = (0, {})

    def record_probe(self, sid, ms):
        """Reuse policy measurements, including while the monitor is closed."""
        with self._lock:
            self._recent[sid] = (time.monotonic(), ms)
            if self._visible:
                self._history.setdefault(sid, deque(maxlen=32)).append(self._recent[sid])

    def overview(self):
        with self._lock:
            return (*self._sample, dict(self._recent))

    def snapshot(self):
        with self._lock:
            return (*self._sample, {sid: tuple(samples) for sid, samples in self._history.items()})

    def publish(self, cfg, now, counts, add):
        jobs = []
        with self._lock:
            last = self._sample[0]
            dt = now - last

            def rate(key):
                return int(add.get(key, 0) / dt) if last and 0 < dt <= 8 else None

            self._sample = now, {key: (n, rate(key + ":down"), rate(key + ":up")) for key, n in counts.items()}
            self._recent = {sid: value for sid, value in self._recent.items() if now - value[0] <= 35}
            if not self._visible:
                return
            active = targets(cfg, counts)
            for sid in self._due.keys() - active:
                del self._due[sid]
                self._history.pop(sid, None)
            for sid in list(self._history):
                if self._history[sid][-1][0] < now - 300:
                    del self._history[sid]
            for sid in sorted(active, key=lambda s: (self._due.get(s, 0), s)):
                if len(self._pending) >= 2:
                    break
                if sid in self._pending or self._due.get(sid, 0) > now:
                    continue
                self._pending.add(sid)
                self._due[sid] = now + 15
                jobs.append((sid, self._epoch))
        for job in jobs:
            threading.Thread(target=self._probe, args=job, daemon=True).start()

    def _probe(self, sid, epoch):
        record = False
        ms = None
        try:
            ms = pinger._delay(routing.STATS_PORT, "srv-" + sid, routing.LIVE_URL)
            record = True
        except urllib.error.HTTPError as ex:
            record = ex.code in (408, 503, 504)
        except (OSError, http.client.HTTPException, KeyError, TypeError, ValueError):
            pass  # local API unavailable or reloading, not evidence that the remote server is down
        finally:
            with self._lock:
                self._pending.discard(sid)
                if record and epoch == self._epoch and sid in self._due:
                    self._recent[sid] = (time.monotonic(), ms)
                    self._history.setdefault(sid, deque(maxlen=24)).append(self._recent[sid])
