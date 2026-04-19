"""Translate a target trade into our own copy order."""

from __future__ import annotations

from dataclasses import dataclass

from risk import TargetTrade


@dataclass
class CopyPlan:
    market_id: str
    token_id: str
    side: str
    size_usdc: float
    limit_price: float
    source_tx_hash: str


def compute_copy_size(
    target_size_usdc: float,
    copy_ratio: float,
    max_trade_usdc: float,
    min_trade_usdc: float,
    equity_usdc: float | None = None,
) -> float | None:
    """Return the USDC size to use for our copy, or None to skip the trade.

    Rules, in order:
      1. Scale target size by copy_ratio.
      2. Clamp to max_trade_usdc.
      3. Never use more than 10% of current equity on a single trade.
      4. If the result is below min_trade_usdc, skip (return None).
    """
    if target_size_usdc <= 0 or copy_ratio <= 0:
        return None

    size = target_size_usdc * copy_ratio
    size = min(size, max_trade_usdc)

    if equity_usdc is not None and equity_usdc > 0:
        size = min(size, equity_usdc * 0.10)

    if size < min_trade_usdc:
        return None

    return round(size, 4)


def compute_limit_price(market_price: float, side: str, max_slippage: float) -> float:
    """Add slippage tolerance to the reference price, clamped to (0, 1)."""
    side = side.upper()
    if side == "BUY":
        price = market_price * (1 + max_slippage)
    elif side == "SELL":
        price = market_price * (1 - max_slippage)
    else:
        raise ValueError(f"unknown side {side!r}")
    return max(0.01, min(0.99, round(price, 4)))


def plan_copy(
    trade: TargetTrade,
    copy_ratio: float,
    max_trade_usdc: float,
    min_trade_usdc: float,
    max_slippage: float,
    equity_usdc: float | None = None,
) -> CopyPlan | None:
    size = compute_copy_size(
        trade.size_usdc, copy_ratio, max_trade_usdc, min_trade_usdc, equity_usdc
    )
    if size is None:
        return None

    limit = compute_limit_price(trade.price, trade.side, max_slippage)
    return CopyPlan(
        market_id=trade.market_id,
        token_id=trade.token_id,
        side=trade.side.upper(),
        size_usdc=size,
        limit_price=limit,
        source_tx_hash=trade.tx_hash,
    )
