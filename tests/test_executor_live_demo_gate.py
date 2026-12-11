"""Demo-only gate: paper/live may trade ONLY on a demo MT5 server.

2026-12-11: the executor previously refused ``live`` unconditionally, which
made the operator-approved live mode dead code. The gate now allows live
exclusively when MT5_SERVER is a demo server; a real-money server is refused
in every mode. These tests pin both directions plus fail-closed unknowns.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import services.nexus_executor.main as ex


def _gate(monkeypatch, mode, server):
    monkeypatch.setenv("NEXUS_TRADING_MODE", mode)
    monkeypatch.setenv("MT5_SERVER", server)
    return ex._paper_demo_order_allowed()


def test_paper_on_demo_allowed(monkeypatch):
    ok, _ = _gate(monkeypatch, "paper", "OneRoyal-Demo")
    assert ok is True


def test_live_on_demo_allowed(monkeypatch):
    ok, reason = _gate(monkeypatch, "live", "OneRoyal-Demo")
    assert ok is True, reason


def test_live_on_real_server_refused(monkeypatch):
    ok, reason = _gate(monkeypatch, "live", "OneRoyal-Real")
    assert ok is False
    assert "NON_DEMO" in reason


def test_paper_on_real_server_refused(monkeypatch):
    ok, reason = _gate(monkeypatch, "paper", "OneRoyal-Real")
    assert ok is False
    assert "NON_DEMO" in reason


def test_unknown_mode_fails_closed(monkeypatch):
    ok, reason = _gate(monkeypatch, "sometimes", "OneRoyal-Demo")
    assert ok is False
    assert "Unknown trading mode" in reason


def test_mode_is_case_insensitive(monkeypatch):
    ok, _ = _gate(monkeypatch, "LIVE", "oneroyal-demo")
    assert ok is True


def test_empty_server_refused(monkeypatch):
    ok, reason = _gate(monkeypatch, "live", "")
    assert ok is False
    assert "NON_DEMO" in reason
