"""Poll Polymarket's data API for new trades by the target wallet."""

from __future__ import annotations

from typing import Iterator

import requests

from logger import get_logger
from risk import TargetTrade
from state import State


log = get_logger("monitor")


class Monitor:
    def __init__(
        self,
        data_api: str,
        target_wallet: str,
        state: State,
        timeout_seconds: float = 10.0,
    ):
        self._base = data_api.rstrip("/")
        self._target = target_wallet
        self._state = state
        self._timeout = timeout_seconds

    def fetch_new_trades(self, limit: int = 50) -> Iterator[TargetTrade]:
        """Yield trades we have not yet processed.

        We let the server return the most recent N, then skip any whose
        transactionHash is already in processed_trades.
        """
        url = f"{self._base}/trades"
        params = {"user": self._target, "limit": limit}
        try:
            resp = requests.get(url, params=params, timeout=self._timeout)
            resp.raise_for_status()
        except requests.RequestException as exc:
            log.warning("data-api request failed: %s", exc)
            return

        payload = resp.json()
        items = payload if isinstance(payload, list) else payload.get("data", [])

        for item in reversed(items):
            trade = _parse_trade(item)
            if trade is None:
                continue
            if self._state.has_processed(trade.tx_hash):
                continue
            yield trade


def _parse_trade(raw: dict) -> TargetTrade | None:
    """Normalize a raw data-api trade into a TargetTrade.

    The schema varies slightly between endpoints and versions, so we look up
    a handful of plausible field names and skip anything we cannot parse.
    """
    tx_hash = raw.get("transactionHash") or raw.get("tx_hash") or raw.get("hash")
    if not tx_hash:
        return None

    market_id = (
        raw.get("conditionId")
        or raw.get("condition_id")
        or raw.get("market")
        or raw.get("marketId")
    )
    token_id = (
        raw.get("asset")
        or raw.get("tokenId")
        or raw.get("token_id")
        or raw.get("outcomeTokenId")
    )
    side = raw.get("side") or raw.get("type") or ""

    try:
        price = float(raw.get("price") or raw.get("p") or 0)
    except (TypeError, ValueError):
        return None

    size_tokens_raw = raw.get("size") or raw.get("shares") or raw.get("amount")
    size_usdc_raw = raw.get("usdcSize") or raw.get("usdValue") or raw.get("size_usdc")

    try:
        if size_usdc_raw is not None:
            size_usdc = float(size_usdc_raw)
        elif size_tokens_raw is not None and price > 0:
            size_usdc = float(size_tokens_raw) * price
        else:
            return None
    except (TypeError, ValueError):
        return None

    if not market_id or not token_id or not side or price <= 0 or size_usdc <= 0:
        return None

    return TargetTrade(
        tx_hash=str(tx_hash),
        market_id=str(market_id),
        token_id=str(token_id),
        side=str(side).upper(),
        size_usdc=size_usdc,
        price=price,
    )
