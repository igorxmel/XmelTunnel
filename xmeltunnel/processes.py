"""Read the Windows process list once, resolving paths only for the requested names."""
from __future__ import annotations

import os
from functools import lru_cache

import psutil


@lru_cache(maxsize=1)
def _win_api():
    import ctypes as ct
    from ctypes import wintypes as w

    class Entry(ct.Structure):
        _fields_ = [
            ("size", w.DWORD), ("usage", w.DWORD), ("pid", w.DWORD), ("heap", ct.c_size_t),
            ("module", w.DWORD), ("threads", w.DWORD), ("parent", w.DWORD), ("priority", w.LONG),
            ("flags", w.DWORD), ("exe", w.WCHAR * 260),
        ]

    kernel = ct.WinDLL("kernel32", use_last_error=True)

    def bind(name, result, *args):
        fn = getattr(kernel, name)
        fn.argtypes, fn.restype = args, result
        return fn

    snapshot = bind("CreateToolhelp32Snapshot", w.HANDLE, w.DWORD, w.DWORD)
    first = bind("Process32FirstW", w.BOOL, w.HANDLE, ct.POINTER(Entry))
    advance = bind("Process32NextW", w.BOOL, w.HANDLE, ct.POINTER(Entry))
    close = bind("CloseHandle", w.BOOL, w.HANDLE)
    query = bind("QueryFullProcessImageNameW", w.BOOL, w.HANDLE, w.DWORD, w.LPWSTR, w.LPDWORD)
    open_process = bind("OpenProcess", w.HANDLE, w.DWORD, w.BOOL, w.DWORD)
    return Entry, snapshot, first, advance, close, query, open_process


def _windows_list(names: set[str] | None) -> list[tuple[int, str]]:
    import ctypes as ct
    from ctypes import wintypes as w

    Entry, snapshot, first, advance, close, query, open_process = _win_api()
    handle = snapshot(0x2, 0)  # TH32CS_SNAPPROCESS
    if handle == w.HANDLE(-1).value:
        raise ct.WinError(ct.get_last_error())
    rows = []
    try:
        entry = Entry(size=ct.sizeof(Entry))
        buf = ct.create_unicode_buffer(32768)
        ok = first(handle, ct.byref(entry))
        while ok:
            name = entry.exe
            if entry.pid and name and (names is None or name.lower() in names):
                # The snapshot still gives a usable basename for protected processes.
                proc = open_process(0x1000, False, entry.pid)  # PROCESS_QUERY_LIMITED_INFORMATION
                if proc:
                    try:
                        size = w.DWORD(len(buf))
                        if query(proc, 0, buf, ct.byref(size)):
                            name = buf.value
                    finally:
                        close(proc)
                rows.append((entry.pid, name))
            ok = advance(handle, ct.byref(entry))
        if ct.get_last_error() != 18:  # ERROR_NO_MORE_FILES
            raise ct.WinError(ct.get_last_error())
    finally:
        close(handle)
    return rows


def quick_list(names: set[str] | None = None) -> list[tuple[int, str]]:
    if os.name == "nt":
        try:
            return _windows_list(names)
        except (OSError, AttributeError):
            pass
    return [(p.pid, p.info.get("exe") or p.info["name"]) for p in psutil.process_iter(["exe", "name"])
            if p.info.get("name") and (names is None or p.info["name"].lower() in names)]
