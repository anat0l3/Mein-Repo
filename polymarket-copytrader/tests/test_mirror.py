import pytest

from mirror import compute_copy_size, compute_limit_price, plan_copy
from risk import TargetTrade


class TestComputeCopySize:
    def test_proportional_scaling_applies(self):
        # 200 USDC * 5% = 10 USDC (above 1 USDC min)
        size = compute_copy_size(
            target_size_usdc=200,
            copy_ratio=0.05,
            max_trade_usdc=25,
            min_trade_usdc=1,
        )
        assert size == 10.0

    def test_capped_by_max_trade(self):
        # 1000 * 0.1 = 100, but cap is 25
        size = compute_copy_size(
            target_size_usdc=1000,
            copy_ratio=0.1,
            max_trade_usdc=25,
            min_trade_usdc=1,
        )
        assert size == 25.0

    def test_capped_by_equity(self):
        # Normal calc would give 50, but 10% of 200 equity = 20
        size = compute_copy_size(
            target_size_usdc=1000,
            copy_ratio=0.05,
            max_trade_usdc=100,
            min_trade_usdc=1,
            equity_usdc=200,
        )
        assert size == 20.0

    def test_below_min_returns_none(self):
        # 10 * 0.05 = 0.5, below min of 1 → skip
        size = compute_copy_size(
            target_size_usdc=10,
            copy_ratio=0.05,
            max_trade_usdc=25,
            min_trade_usdc=1,
        )
        assert size is None

    def test_zero_target_size(self):
        assert (
            compute_copy_size(
                target_size_usdc=0,
                copy_ratio=0.05,
                max_trade_usdc=25,
                min_trade_usdc=1,
            )
            is None
        )

    def test_zero_ratio(self):
        assert (
            compute_copy_size(
                target_size_usdc=1000,
                copy_ratio=0,
                max_trade_usdc=25,
                min_trade_usdc=1,
            )
            is None
        )


class TestComputeLimitPrice:
    def test_buy_adds_slippage(self):
        assert compute_limit_price(0.50, "BUY", 0.02) == 0.51

    def test_sell_subtracts_slippage(self):
        assert compute_limit_price(0.50, "SELL", 0.02) == 0.49

    def test_case_insensitive(self):
        assert compute_limit_price(0.50, "buy", 0.02) == 0.51

    def test_clamps_to_market_bounds(self):
        # 0.99 buy with 5% slippage would exceed 1; must clamp to 0.99
        assert compute_limit_price(0.99, "BUY", 0.05) == 0.99
        assert compute_limit_price(0.01, "SELL", 0.5) == 0.01

    def test_invalid_side(self):
        with pytest.raises(ValueError):
            compute_limit_price(0.5, "HOLD", 0.02)


class TestPlanCopy:
    def test_returns_none_when_size_too_small(self):
        trade = TargetTrade(
            tx_hash="0xabc",
            market_id="m1",
            token_id="t1",
            side="BUY",
            size_usdc=5,
            price=0.5,
        )
        plan = plan_copy(
            trade,
            copy_ratio=0.05,
            max_trade_usdc=25,
            min_trade_usdc=1,
            max_slippage=0.02,
        )
        assert plan is None

    def test_builds_plan_for_valid_trade(self):
        trade = TargetTrade(
            tx_hash="0xdef",
            market_id="market-1",
            token_id="token-1",
            side="BUY",
            size_usdc=400,
            price=0.45,
        )
        plan = plan_copy(
            trade,
            copy_ratio=0.05,
            max_trade_usdc=25,
            min_trade_usdc=1,
            max_slippage=0.02,
        )
        assert plan is not None
        assert plan.size_usdc == 20.0
        assert plan.side == "BUY"
        assert plan.limit_price == 0.459
        assert plan.market_id == "market-1"
        assert plan.token_id == "token-1"
        assert plan.source_tx_hash == "0xdef"
