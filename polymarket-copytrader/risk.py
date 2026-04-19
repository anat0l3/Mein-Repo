"""Pre-trade risk gates."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass
class TargetTrade:
    """Minimal trade shape used by the risk gate and mirror logic."""

    tx_hash: str
    market_id: str
    token_id: str
    side: str  # "BUY" or "SELL"
    size_usdc: float
    price: float


@dataclass
class RiskDecision:
    allowed: bool
    reason: str = ""


class RiskGate:
    def __init__(
        self,
        max_daily_usdc: float,
        min_trade_usdc: float,
        blacklist_markets: frozenset[str],
        kill_file: Path,
    ):
        self.max_daily_usdc = max_daily_usdc
        self.min_trade_usdc = min_trade_usdc
        self.blacklist_markets = blacklist_markets
        self.kill_file = kill_file

    def check(self, trade: TargetTrade, current_daily_usdc: float) -> RiskDecision:
        if self.kill_file.exists():
            return RiskDecision(False, "kill-switch file present")

        if trade.market_id in self.blacklist_markets:
            return RiskDecision(False, f"market {trade.market_id} on blacklist")

        if trade.size_usdc < self.min_trade_usdc:
            return RiskDecision(
                False,
                f"target trade {trade.size_usdc:.2f} USDC below minimum "
                f"{self.min_trade_usdc:.2f}",
            )

        if current_daily_usdc >= self.max_daily_usdc:
            return RiskDecision(
                False,
                f"daily volume cap reached ({current_daily_usdc:.2f} / "
                f"{self.max_daily_usdc:.2f} USDC)",
            )

        if trade.side.upper() not in {"BUY", "SELL"}:
            return RiskDecision(False, f"unknown side {trade.side!r}")

        if trade.price <= 0 or trade.price >= 1:
            return RiskDecision(
                False, f"price {trade.price} outside (0, 1) — not a Polymarket quote"
            )

        return RiskDecision(True)
