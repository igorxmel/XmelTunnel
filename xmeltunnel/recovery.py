"""Local network changes only. Do not retain or log interface names or addresses outside this worker."""
from __future__ import annotations

import ctypes
import os
import socket
import struct

import psutil


def _gateways():
    """IPv4 default route identities (next hop, interface and metric) without running PowerShell."""
    if os.name != "nt":
        return ()
    size = ctypes.c_uint32(0)
    table = ctypes.windll.iphlpapi.GetIpForwardTable
    if table(None, ctypes.byref(size), False) != 122 or not 4 <= size.value <= 16_000_000:
        return ()
    data = ctypes.create_string_buffer(size.value)
    if table(data, ctypes.byref(size), False):
        return ()
    # MIB_IPFORWARDTABLE starts with a count followed by MIB_IPFORWARDROW (14 DWORDs).
    count = min(struct.unpack_from("<I", data)[0], (len(data) - 4) // 56)
    rows = (struct.unpack_from("<14I", data, 4 + 56 * i) for i in range(count))
    return tuple(sorted((r[2], r[3], r[9]) for r in rows if r[0] == r[1] == 0))


def signature():
    addresses = []
    for name, entries in psutil.net_if_addrs().items():
        if name.casefold().startswith(("xmeltunnel", "xt-route", "loopback")):
            continue
        addresses.extend((name, e.address) for e in entries if e.family == socket.AF_INET
                         and not e.address.startswith(("127.", "169.254.", "0.")))
    return (tuple(sorted(addresses)), _gateways()) if addresses else ()


class Watch:
    """Wait for a stable address after resume or a burst of network notifications."""
    def __init__(self):
        self.last = self.previous = None
        self.pending = False
        self.due = 0

    def observe(self, now, identity, resumed=False):
        gap = self.previous is not None and now - self.previous > 18
        changed = self.last is not None and self.last != identity
        self.previous, self.last = now, identity
        if changed or resumed or gap:
            self.pending = True
            self.due = now + 4
            return "settling"
        if self.pending and identity and now >= self.due:
            self.pending = False
            return "ready"
        return "wait"
