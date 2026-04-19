from pathlib import Path

import pytest

from risk import RiskGate, TargetTrade


@pytest.fixture
def gate(tmp_path: Path) -> RiskGate:
    return RiskGate(
        max_daily_usdc=100,
        min_trade_usdc=20,
        blacklist_markets=frozenset({"banned-market"}),
        kill_file=tmp_path / "KILL",
    )


def _trade(**overrides) -> TargetTrade:
    base = dict(
        tx_hash="0xabc",
        market_id="ok-market",
        token_id="ok-token",
        side="BUY",
        size_usdc=50.0,
        price=0.5,
    )
    base.update(overrides)
    return TargetTrade(**base)


def test_allows_healthy_trade(gate: RiskGate):
    assert gate.check(_trade(), current_daily_usdc=0).allowed is True


def test_rejects_when_kill_file_exists(gate: RiskGate, tmp_path: Path):
    (tmp_path / "KILL").write_text("stop")
    decision = gate.check(_trade(), current_daily_usdc=0)
    assert decision.allowed is False
    assert "kill" in decision.reason.lower()


def test_rejects_blacklisted_market(gate: RiskGate):
    decision = gate.check(_trade(market_id="banned-market"), current_daily_usdc=0)
    assert decision.allowed is False
    assert "blacklist" in decision.reason


def test_rejects_trade_below_minimum(gate: RiskGate):
    decision = gate.check(_trade(size_usdc=10), current_daily_usdc=0)
    assert decision.allowed is False
    assert "below minimum" in decision.reason


def test_rejects_when_daily_cap_reached(gate: RiskGate):
    decision = gate.check(_trade(), current_daily_usdc=100)
    assert decision.allowed is False
    assert "daily volume cap" in decision.reason


def test_rejects_unknown_side(gate: RiskGate):
    decision = gate.check(_trade(side="HOLD"), current_daily_usdc=0)
    assert decision.allowed is False
    assert "side" in decision.reason


def test_rejects_out_of_range_price(gate: RiskGate):
    assert gate.check(_trade(price=0), current_daily_usdc=0).allowed is False
    assert gate.check(_trade(price=1), current_daily_usdc=0).allowed is False
    assert gate.check(_trade(price=1.5), current_daily_usdc=0).allowed is False
