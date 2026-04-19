"""Entry point: loads config, starts the polling loop."""

from __future__ import annotations

import signal
import sys
import time
from pathlib import Path

from config import Config, ConfigError, load_config
from logger import get_logger, setup_logging
from mirror import plan_copy
from monitor import Monitor
from risk import RiskGate
from state import State
from trader import LiveTrader, PaperTrader, Trader


BASE_DIR = Path(__file__).resolve().parent
LOG_DIR = BASE_DIR / "logs"
DATA_DIR = BASE_DIR / "data"
KILL_FILE = LOG_DIR / "KILL"
DB_PATH = DATA_DIR / "state.db"


def build_trader(cfg: Config) -> Trader:
    if cfg.paper_trading:
        return PaperTrader()
    return LiveTrader(
        clob_api=cfg.polymarket_clob_api,
        private_key=cfg.my_private_key,
        proxy_address=cfg.my_proxy_address,
    )


def run(cfg: Config) -> int:
    log = get_logger("main")
    log.info("starting bot: %s", cfg.summary())
    if not cfg.paper_trading:
        log.warning("LIVE MODE ACTIVE — real funds at risk")

    state = State(DB_PATH)
    monitor = Monitor(cfg.polymarket_data_api, cfg.target_wallet, state)
    risk = RiskGate(
        max_daily_usdc=cfg.max_daily_usdc,
        min_trade_usdc=cfg.min_trade_usdc,
        blacklist_markets=cfg.blacklist_markets,
        kill_file=KILL_FILE,
    )
    trader = build_trader(cfg)

    stop = {"flag": False}

    def _handle_signal(signum, _frame):
        log.info("signal %s received, shutting down after current cycle", signum)
        stop["flag"] = True

    signal.signal(signal.SIGINT, _handle_signal)
    signal.signal(signal.SIGTERM, _handle_signal)

    last_heartbeat = 0.0
    while not stop["flag"]:
        cycle_start = time.monotonic()
        try:
            _cycle(cfg, monitor, risk, trader, state)
        except Exception as exc:  # noqa: BLE001 — never crash the loop
            log.exception("cycle failed: %s", exc)

        now = time.monotonic()
        if now - last_heartbeat > 60:
            log.info("heartbeat — daily volume so far: %.2f USDC", state.daily_volume())
            last_heartbeat = now

        elapsed = time.monotonic() - cycle_start
        sleep_for = max(1.0, cfg.poll_interval_seconds - elapsed)
        _interruptible_sleep(sleep_for, stop)

    state.close()
    log.info("bot stopped cleanly")
    return 0


def _cycle(
    cfg: Config,
    monitor: Monitor,
    risk: RiskGate,
    trader: Trader,
    state: State,
) -> None:
    log = get_logger("cycle")
    for trade in monitor.fetch_new_trades():
        decision = risk.check(trade, state.daily_volume())
        if not decision.allowed:
            log.info(
                "skip tx=%s size=%.2f reason=%s",
                trade.tx_hash[:10],
                trade.size_usdc,
                decision.reason,
            )
            state.mark_processed(trade.tx_hash)
            continue

        plan = plan_copy(
            trade,
            copy_ratio=cfg.copy_ratio,
            max_trade_usdc=cfg.max_trade_usdc,
            min_trade_usdc=cfg.min_trade_usdc,
            max_slippage=cfg.max_slippage,
        )
        if plan is None:
            log.info(
                "skip tx=%s — computed size below minimum after scaling",
                trade.tx_hash[:10],
            )
            state.mark_processed(trade.tx_hash)
            continue

        result = trader.place(plan, state)
        if result.status != "failed":
            state.add_daily_volume(plan.size_usdc)
        state.mark_processed(trade.tx_hash)


def _interruptible_sleep(seconds: float, stop: dict) -> None:
    end = time.monotonic() + seconds
    while not stop["flag"] and time.monotonic() < end:
        time.sleep(min(0.5, end - time.monotonic()))


def main() -> int:
    setup_logging(LOG_DIR)
    try:
        cfg = load_config()
    except ConfigError as exc:
        print(f"configuration error: {exc}", file=sys.stderr)
        return 2
    return run(cfg)


if __name__ == "__main__":
    sys.exit(main())
