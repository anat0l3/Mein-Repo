"""Load and validate bot configuration from environment / .env file."""

from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from pathlib import Path


_ADDRESS_RE = re.compile(r"^0x[0-9a-fA-F]{40}$")
_PRIVKEY_RE = re.compile(r"^(0x)?[0-9a-fA-F]{64}$")


class ConfigError(Exception):
    pass


def _as_bool(raw: str, default: bool) -> bool:
    if raw is None or raw == "":
        return default
    return raw.strip().lower() in {"1", "true", "yes", "y", "on"}


def _as_float(raw: str, default: float, name: str) -> float:
    if raw is None or raw == "":
        return default
    try:
        return float(raw)
    except ValueError as exc:
        raise ConfigError(f"{name} must be a number, got {raw!r}") from exc


def _as_int(raw: str, default: int, name: str) -> int:
    if raw is None or raw == "":
        return default
    try:
        return int(raw)
    except ValueError as exc:
        raise ConfigError(f"{name} must be an integer, got {raw!r}") from exc


def _as_address(raw: str, name: str, required: bool) -> str:
    if raw is None or raw == "":
        if required:
            raise ConfigError(f"{name} is required")
        return ""
    if not _ADDRESS_RE.match(raw):
        raise ConfigError(f"{name} is not a valid 0x address: {raw!r}")
    return raw


@dataclass
class Config:
    target_wallet: str
    paper_trading: bool
    my_proxy_address: str
    my_private_key: str
    polygon_rpc_url: str
    polymarket_data_api: str
    polymarket_clob_api: str
    copy_ratio: float
    max_trade_usdc: float
    max_daily_usdc: float
    min_trade_usdc: float
    max_slippage: float
    poll_interval_seconds: int
    blacklist_markets: frozenset[str] = field(default_factory=frozenset)

    def summary(self) -> str:
        mode = "PAPER" if self.paper_trading else "LIVE"
        return (
            f"mode={mode} target={self.target_wallet} "
            f"ratio={self.copy_ratio} max_trade={self.max_trade_usdc} "
            f"max_daily={self.max_daily_usdc} min_trade={self.min_trade_usdc} "
            f"poll={self.poll_interval_seconds}s"
        )


def load_config(env_path: Path | None = None) -> Config:
    """Read configuration from the environment.

    If a .env file is present, it is loaded first via python-dotenv, but
    existing environment variables take precedence.
    """
    if env_path is None:
        env_path = Path(__file__).resolve().parent / ".env"
    try:
        from dotenv import load_dotenv
    except ImportError:
        load_dotenv = None
    if load_dotenv is not None and env_path.exists():
        load_dotenv(env_path, override=False)

    paper = _as_bool(os.getenv("PAPER_TRADING"), default=True)
    target = _as_address(os.getenv("TARGET_WALLET", ""), "TARGET_WALLET", required=True)

    my_proxy = os.getenv("MY_PROXY_ADDRESS", "").strip()
    my_key = os.getenv("MY_PRIVATE_KEY", "").strip()

    if not paper:
        my_proxy = _as_address(my_proxy, "MY_PROXY_ADDRESS", required=True)
        if not _PRIVKEY_RE.match(my_key):
            raise ConfigError(
                "MY_PRIVATE_KEY is required and must be 32 bytes hex when PAPER_TRADING=false"
            )

    blacklist_raw = os.getenv("BLACKLIST_MARKETS", "")
    blacklist = frozenset(
        item.strip() for item in blacklist_raw.split(",") if item.strip()
    )

    cfg = Config(
        target_wallet=target,
        paper_trading=paper,
        my_proxy_address=my_proxy,
        my_private_key=my_key,
        polygon_rpc_url=os.getenv("POLYGON_RPC_URL", "https://polygon-rpc.com"),
        polymarket_data_api=os.getenv(
            "POLYMARKET_DATA_API", "https://data-api.polymarket.com"
        ).rstrip("/"),
        polymarket_clob_api=os.getenv(
            "POLYMARKET_CLOB_API", "https://clob.polymarket.com"
        ).rstrip("/"),
        copy_ratio=_as_float(os.getenv("COPY_RATIO"), 0.05, "COPY_RATIO"),
        max_trade_usdc=_as_float(os.getenv("MAX_TRADE_USDC"), 25.0, "MAX_TRADE_USDC"),
        max_daily_usdc=_as_float(os.getenv("MAX_DAILY_USDC"), 100.0, "MAX_DAILY_USDC"),
        min_trade_usdc=_as_float(os.getenv("MIN_TRADE_USDC"), 20.0, "MIN_TRADE_USDC"),
        max_slippage=_as_float(os.getenv("MAX_SLIPPAGE"), 0.02, "MAX_SLIPPAGE"),
        poll_interval_seconds=_as_int(
            os.getenv("POLL_INTERVAL_SECONDS"), 10, "POLL_INTERVAL_SECONDS"
        ),
        blacklist_markets=blacklist,
    )

    if cfg.copy_ratio <= 0 or cfg.copy_ratio > 1:
        raise ConfigError("COPY_RATIO must be in (0, 1]")
    if cfg.max_trade_usdc <= 0:
        raise ConfigError("MAX_TRADE_USDC must be positive")
    if cfg.max_daily_usdc < cfg.max_trade_usdc:
        raise ConfigError("MAX_DAILY_USDC must be >= MAX_TRADE_USDC")
    if cfg.min_trade_usdc < 0:
        raise ConfigError("MIN_TRADE_USDC must be >= 0")
    if cfg.max_slippage < 0 or cfg.max_slippage > 0.5:
        raise ConfigError("MAX_SLIPPAGE must be in [0, 0.5]")
    if cfg.poll_interval_seconds < 1:
        raise ConfigError("POLL_INTERVAL_SECONDS must be >= 1")

    return cfg
