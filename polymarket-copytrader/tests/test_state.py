from pathlib import Path

from state import CopyOrder, State


def _order(**overrides) -> CopyOrder:
    base = dict(
        source_tx_hash="0xabc",
        market_id="m1",
        token_id="t1",
        side="BUY",
        size_usdc=10.0,
        price=0.5,
        mode="paper",
        status="filled",
        note="",
    )
    base.update(overrides)
    return CopyOrder(**base)


def test_processed_trades_roundtrip(tmp_path: Path):
    db = State(tmp_path / "s.db")
    assert db.has_processed("0x1") is False
    db.mark_processed("0x1")
    assert db.has_processed("0x1") is True
    db.mark_processed("0x1")  # idempotent
    assert db.has_processed("0x1") is True
    db.close()


def test_copy_order_insert_and_daily_volume(tmp_path: Path):
    db = State(tmp_path / "s.db")
    oid = db.record_copy(_order(size_usdc=15))
    assert oid >= 1
    assert db.daily_volume() == 0.0
    db.add_daily_volume(15)
    db.add_daily_volume(5)
    assert db.daily_volume() == 20.0
    db.close()
