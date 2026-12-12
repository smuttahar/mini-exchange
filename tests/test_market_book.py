
from decimal import Decimal

import pytest

from src.feed_parser import (
    BookLevel,
    BookSnapshotEvent,
    LevelUpdateEvent,
)
from src.market_book import MarketBook


def make_snapshot():
    return BookSnapshotEvent(
        product_id="BTC-USD",
        sequence_num=1,
        timestamp="2026-12-12T10:00:00Z",
        levels=(
            BookLevel("bid", "10:00:00", Decimal("50000"), Decimal("1.5")),
            BookLevel("bid", "10:00:00", Decimal("49999"), Decimal("2.0")),
            BookLevel("offer", "10:00:00", Decimal("50001"), Decimal("1.2")),
            BookLevel("offer", "10:00:00", Decimal("50002"), Decimal("0.8")),
        ),
    )


def make_update(side, price, quantity, sequence_num=2):
    return LevelUpdateEvent(
        product_id="BTC-USD",
        sequence_num=sequence_num,
        timestamp="2026-12-12T10:00:01Z",
        side=side,
        event_time="10:00:01",
        price=Decimal(price),
        new_quantity=Decimal(quantity),
    )


def test_snapshot_initializes_book():
    book = MarketBook("BTC-USD")
    book.apply_snapshot(make_snapshot())

    assert book.initialized is True
    assert len(book.bids) == 2
    assert len(book.asks) == 2
    assert book.sequence_num == 1


def test_best_bid_and_ask():
    book = MarketBook("BTC-USD")
    book.apply_snapshot(make_snapshot())

    assert book.best_bid == Decimal("50000")
    assert book.best_ask == Decimal("50001")


def test_spread():
    book = MarketBook("BTC-USD")
    book.apply_snapshot(make_snapshot())

    assert book.spread == Decimal("1")


def test_snapshot_produces_valid_book():
    book = MarketBook("BTC-USD")
    book.apply_snapshot(make_snapshot())

    assert book.is_valid() is True


def test_update_replaces_existing_quantity():
    book = MarketBook("BTC-USD")
    book.apply_snapshot(make_snapshot())

    book.apply_update(make_update("bid", "50000", "2.5"))

    assert book.bids[Decimal("50000")] == Decimal("2.5")
    assert book.sequence_num == 2


def test_zero_quantity_removes_bid_level():
    book = MarketBook("BTC-USD")
    book.apply_snapshot(make_snapshot())

    book.apply_update(make_update("bid", "50000", "0"))

    assert Decimal("50000") not in book.bids
    assert book.best_bid == Decimal("49999")


def test_zero_quantity_removes_ask_level():
    book = MarketBook("BTC-USD")
    book.apply_snapshot(make_snapshot())

    book.apply_update(make_update("offer", "50001", "0"))

    assert Decimal("50001") not in book.asks
    assert book.best_ask == Decimal("50002")


def test_update_adds_new_price_level():
    book = MarketBook("BTC-USD")
    book.apply_snapshot(make_snapshot())

    book.apply_update(make_update("bid", "49998", "3.0"))

    assert book.bids[Decimal("49998")] == Decimal("3.0")
    assert len(book.bids) == 3


def test_crossed_book_is_detected():
    book = MarketBook("BTC-USD")
    book.apply_snapshot(make_snapshot())

    book.apply_update(make_update("bid", "50000", "0"))
    book.apply_update(make_update("bid", "50002", "1.0"))

    assert book.best_bid == Decimal("50002")
    assert book.best_ask == Decimal("50001")
    assert book.is_valid() is False


def test_update_before_snapshot_is_rejected():
    book = MarketBook("BTC-USD")

    with pytest.raises(RuntimeError):
        book.apply_update(make_update("bid", "50000", "1.0"))


def test_wrong_product_snapshot_is_rejected():
    book = MarketBook("BTC-USD")

    wrong_snapshot = BookSnapshotEvent(
        product_id="ETH-USD",
        sequence_num=1,
        timestamp="2026-12-12T10:00:00Z",
        levels=(),
    )

    with pytest.raises(ValueError):
        book.apply_snapshot(wrong_snapshot)
