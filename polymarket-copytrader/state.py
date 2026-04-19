"""SQLite persistence: processed target trades, copy orders, daily volume."""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Iterator


SCHEMA = """
CREATE TABLE IF NOT EXISTS processed_trades (
    tx_hash      TEXT PRIMARY KEY,
    seen_at      TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS copy_orders (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    source_tx_hash  TEXT NOT NULL,
    market_id       TEXT NOT NULL,
    token_id        TEXT NOT NULL,
    side            TEXT NOT NULL,
    size_usdc       REAL NOT NULL,
    price           REAL NOT NULL,
    mode            TEXT NOT NULL,
    status          TEXT NOT NULL,
    created_at      TEXT NOT NULL,
    note            TEXT
);

CREATE TABLE IF NOT EXISTS daily_volume (
    day          TEXT PRIMARY KEY,
    total_usdc   REAL NOT NULL
);
"""


@dataclass
class CopyOrder:
    source_tx_hash: str
    market_id: str
    token_id: str
    side: str
    size_usdc: float
    price: float
    mode: str  # "paper" | "live"
    status: str  # "filled" | "submitted" | "failed"
    note: str = ""


class State:
    def __init__(self, db_path: Path):
        db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(db_path, isolation_level=None)
        self._conn.row_factory = sqlite3.Row
        self._conn.executescript(SCHEMA)

    def close(self) -> None:
        self._conn.close()

    @contextmanager
    def _cursor(self) -> Iterator[sqlite3.Cursor]:
        cur = self._conn.cursor()
        try:
            yield cur
        finally:
            cur.close()

    def has_processed(self, tx_hash: str) -> bool:
        with self._cursor() as cur:
            cur.execute(
                "SELECT 1 FROM processed_trades WHERE tx_hash = ?", (tx_hash,)
            )
            return cur.fetchone() is not None

    def mark_processed(self, tx_hash: str) -> None:
        with self._cursor() as cur:
            cur.execute(
                "INSERT OR IGNORE INTO processed_trades(tx_hash, seen_at) VALUES (?, ?)",
                (tx_hash, _now_iso()),
            )

    def record_copy(self, order: CopyOrder) -> int:
        with self._cursor() as cur:
            cur.execute(
                """
                INSERT INTO copy_orders(
                    source_tx_hash, market_id, token_id, side, size_usdc,
                    price, mode, status, created_at, note
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    order.source_tx_hash,
                    order.market_id,
                    order.token_id,
                    order.side,
                    order.size_usdc,
                    order.price,
                    order.mode,
                    order.status,
                    _now_iso(),
                    order.note,
                ),
            )
            return int(cur.lastrowid)

    def add_daily_volume(self, amount_usdc: float, day: date | None = None) -> float:
        key = (day or date.today()).isoformat()
        with self._cursor() as cur:
            cur.execute(
                """
                INSERT INTO daily_volume(day, total_usdc) VALUES (?, ?)
                ON CONFLICT(day) DO UPDATE SET total_usdc = total_usdc + excluded.total_usdc
                """,
                (key, amount_usdc),
            )
            cur.execute("SELECT total_usdc FROM daily_volume WHERE day = ?", (key,))
            row = cur.fetchone()
            return float(row["total_usdc"]) if row else 0.0

    def daily_volume(self, day: date | None = None) -> float:
        key = (day or date.today()).isoformat()
        with self._cursor() as cur:
            cur.execute("SELECT total_usdc FROM daily_volume WHERE day = ?", (key,))
            row = cur.fetchone()
            return float(row["total_usdc"]) if row else 0.0


def _now_iso() -> str:
    return datetime.now(tz=timezone.utc).isoformat()
