"""Paper and live trader implementations with a common interface."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from logger import get_logger
from mirror import CopyPlan
from state import CopyOrder, State


log = get_logger("trader")


@dataclass
class TradeResult:
    status: str  # "filled" | "submitted" | "failed"
    note: str = ""
    order_id: str = ""


class Trader(Protocol):
    mode: str

    def place(self, plan: CopyPlan, state: State) -> TradeResult: ...


class PaperTrader:
    """Simulates a fill at the limit price and logs it."""

    mode = "paper"

    def place(self, plan: CopyPlan, state: State) -> TradeResult:
        log.info(
            "[PAPER] %s %s size=%.4f USDC @ limit=%.4f market=%s",
            plan.side,
            plan.token_id,
            plan.size_usdc,
            plan.limit_price,
            plan.market_id,
        )
        state.record_copy(
            CopyOrder(
                source_tx_hash=plan.source_tx_hash,
                market_id=plan.market_id,
                token_id=plan.token_id,
                side=plan.side,
                size_usdc=plan.size_usdc,
                price=plan.limit_price,
                mode="paper",
                status="filled",
                note="simulated fill at limit price",
            )
        )
        return TradeResult(status="filled", note="paper")


class LiveTrader:
    """Submits real orders through py-clob-client.

    Import of py-clob-client is deferred so the paper-only default runs even
    if the SDK isn't installed. Any failure in live mode is caught and
    reported — the bot logs and keeps running rather than crashing.
    """

    mode = "live"

    def __init__(self, clob_api: str, private_key: str, proxy_address: str):
        try:
            from py_clob_client.client import ClobClient  # type: ignore
            from py_clob_client.clob_types import OrderArgs  # type: ignore
        except ImportError as exc:
            raise RuntimeError(
                "py-clob-client is not installed — cannot run in live mode"
            ) from exc

        self._OrderArgs = OrderArgs
        self._client = ClobClient(
            host=clob_api,
            key=private_key,
            chain_id=137,
            signature_type=2,
            funder=proxy_address,
        )
        try:
            api_creds = self._client.create_or_derive_api_creds()
            self._client.set_api_creds(api_creds)
        except Exception as exc:  # noqa: BLE001 — any SDK error is fatal for setup
            raise RuntimeError(f"failed to initialise Polymarket API creds: {exc}") from exc

    def place(self, plan: CopyPlan, state: State) -> TradeResult:
        try:
            args = self._OrderArgs(
                price=plan.limit_price,
                size=plan.size_usdc / plan.limit_price,
                side=plan.side,
                token_id=plan.token_id,
            )
            signed = self._client.create_order(args)
            resp = self._client.post_order(signed)
            order_id = str(resp.get("orderID") or resp.get("id") or "")
            status = "filled" if resp.get("status") == "matched" else "submitted"
            note = f"resp={resp}"[:500]
        except Exception as exc:  # noqa: BLE001
            log.exception("live order failed: %s", exc)
            state.record_copy(
                CopyOrder(
                    source_tx_hash=plan.source_tx_hash,
                    market_id=plan.market_id,
                    token_id=plan.token_id,
                    side=plan.side,
                    size_usdc=plan.size_usdc,
                    price=plan.limit_price,
                    mode="live",
                    status="failed",
                    note=str(exc)[:500],
                )
            )
            return TradeResult(status="failed", note=str(exc))

        log.info(
            "[LIVE] %s %s size=%.4f USDC @ limit=%.4f status=%s",
            plan.side,
            plan.token_id,
            plan.size_usdc,
            plan.limit_price,
            status,
        )
        state.record_copy(
            CopyOrder(
                source_tx_hash=plan.source_tx_hash,
                market_id=plan.market_id,
                token_id=plan.token_id,
                side=plan.side,
                size_usdc=plan.size_usdc,
                price=plan.limit_price,
                mode="live",
                status=status,
                note=note,
            )
        )
        return TradeResult(status=status, note=note, order_id=order_id)
