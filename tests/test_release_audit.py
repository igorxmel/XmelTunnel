"""Regression checks for the final review. No TUN or system settings."""
import copy
import json
import os
import subprocess

import pytest

from xmeltunnel import core, profiles, route_preview, routing


@pytest.mark.parametrize("body", ["", "ip=?\nloc=?", "ip=192.0.2.1", "ip=no\nloc=FI",
                                  "ip=192.0.2.1\nloc=<html>"])
def test_malformed_trace_cannot_be_verified(body):
    with pytest.raises(ValueError):
        routing.parse_exit_trace(body)


def test_route_checks_keep_original_time_on_failure(monkeypatch, tmp_path):
    cfg = copy.deepcopy(core.DEFAULTS)
    cfg.update(vpn_source="servers", route_enabled=True, servers=[])
    engine = core.Engine(cfg)
    engine._route_set(status="running")
    turns = [0]
    def wait(_):
        turns[0] += 1
        if turns[0] == 3:
            engine.running = False
    def check(name):
        if turns[0] == 2:
            raise TimeoutError
        return ("192.0.2.1", "FI")
    monkeypatch.setattr(core, "data_dir", lambda: str(tmp_path))
    monkeypatch.setattr(routing, "read_state", lambda _: {"status": "running"})
    monkeypatch.setattr(routing, "helper_alive", lambda _: True)
    monkeypatch.setattr(engine._route_check, "wait", wait)
    monkeypatch.setattr(routing, "check_path", check)
    monkeypatch.setattr(core.time, "time", lambda: turns[0] * 100)
    engine._route_checker()
    route = engine.snapshot()[0]["route"]
    assert route["checks"]["vpn"] == ("TimeoutError", None)
    assert route["last_exits"]["vpn"] == ("192.0.2.1", "FI", 100)


def test_trace_normalization():
    assert routing.parse_exit_trace("ip=2001:0db8::1\nloc=fi") == ("2001:db8::1", "FI")


@pytest.mark.parametrize("enabled,required,missing", [(False, False, False), (True, True, True),
                                                       (True, True, False), (True, False, True)])
def test_personal_server_disconnect_and_required_vpn(enabled, required, missing, tmp_path):
    cfg = copy.deepcopy(core.DEFAULTS)
    cfg.update(vpn_source="servers", vpn_server="a", route_default="vpn", require_vpn=required,
               server_enabled=enabled, server="demo@192.0.2.7", ss_key="demo",
               servers=[] if missing else [{"id": "a", "outbound": {"type": "http", "server": "127.0.0.1",
                                                                    "server_port": 9000}}])
    cfg["profiles"] = [profiles.normalize(dict(id="p", name="Personal", target="server",
                                               enabled=True, entries=["site.invalid"]))]
    conf = routing.build_config(cfg, "192.0.2.7", "Demo", None)
    ready = enabled and (not required or not missing)
    server = next(o for o in conf["outbounds"] if o["tag"] == "server")
    assert (server["type"] != "block") == ready
    result = route_preview.predict(cfg, route_preview.Query.parse(site="site.invalid"), str(tmp_path))
    assert result.first.target == ("server" if ready else "block") and result.first.profile == "p"
    remote = next(s for s in conf["dns"]["servers"] if s["tag"] == "dns-remote")
    assert remote["detour"] == "vpn"
    if required and missing:
        transport = route_preview.predict(cfg, route_preview.Query.parse(site="192.0.2.7"), str(tmp_path))
        assert transport.first.target == "block"
    exe = os.environ.get("XMELTUNNEL_TEST_SING_BOX")
    if exe:
        # Use a valid dummy key only for offline config checking.
        if ready:
            server["password"] = "AAAAAAAAAAAAAAAAAAAAAA==:AAAAAAAAAAAAAAAAAAAAAA=="
        result = subprocess.run([exe, "check", "-c", "stdin"], input=json.dumps(conf).encode(),
                                capture_output=True, timeout=10)
        assert result.returncode == 0, result.stderr.decode(errors="replace")[-350:]
