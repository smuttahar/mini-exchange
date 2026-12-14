
from decimal import Decimal

import pytest

from src.book_validation import compare_book_to_snapshot
from src.feed_parser import BookLevel, BookSnapshotEvent
from src.market_book import MarketBook


def make_snapshot(
    bids=None,
    asks=None,
    product_id="BTC-USD",
):
    levels = []

    for price, quantity in bids or []:
        levels.append(
            BookLevel(
                side="bid",
                event_time="10:00:00",
                price=Decimal(price),
                quantity=Decimal(quantity),
            )
        )

    for price, quantity in asks or []:
        levels.append(
            BookLevel(
                side="offer",
                event_time="10:00:00",
                price=Decimal(price),
                quantity=Decimal(quantity),
            )
        )

    return BookSnapshotEvent(
        product_id=product_id,
        sequence_num=10,
        timestamp="2026-12-14T10:00:00Z",
        levels=tuple(levels),
    )


def make_book():
    book = MarketBook("BTC-USD")
    book.apply_snapshot(
        make_snapshot(
            bids=[("50000", "1.5"), ("49999", "2.0")],
            asks=[("50001", "1.2"), ("50002", "0.8")],
        )
    )
    return book


def test_identical_books_match():
    book = make_book()

    snapshot = make_snapshot(
        bids=[("50000", "1.5"), ("49999", "2.0")],
        asks=[("50001", "1.2"), ("50002", "0.8")],
    )

    result = compare_book_to_snapshot(book, snapshot)

    assert result.is_match is True
    assert result.bids.is_match is True
    assert result.asks.is_match is True


def test_detects_missing_bid_level():
    book = make_book()

    snapshot = make_snapshot(
        bids=[("50000", "1.5")],
        asks=[("50001", "1.2"), ("50002", "0.8")],
    )

    result = compare_book_to_snapshot(book, snapshot)

    assert result.is_match is False
    assert result.bids.missing_from_local == ()
    assert result.bids.extra_in_local == (Decimal("49999"),)


def test_detects_extra_bid_level():
    book = make_book()

    snapshot = make_snapshot(
        bids=[
            ("50000", "1.5"),
            ("49999", "2.0"),
            ("49998", "3.0"),
        ],
        asks=[("50001", "1.2"), ("50002", "0.8")],
    )

    result = compare_book_to_snapshot(book, snapshot)

    assert result.bids.missing_from_local == (Decimal("49998"),)


def test_detects_missing_ask_level():
    book = make_book()

    snapshot = make_snapshot(
        bids=[("50000", "1.5"), ("49999", "2.0")],
        asks=[("50001", "1.2")],
    )

    result = compare_book_to_snapshot(book, snapshot)

    assert result.asks.extra_in_local == (Decimal("50002"),)


def test_detects_extra_ask_level():
    book = make_book()

    snapshot = make_snapshot(
        bids=[("50000", "1.5"), ("49999", "2.0")],
        asks=[
            ("50001", "1.2"),
            ("50002", "0.8"),
            ("50003", "1.0"),
        ],
    )

    result = compare_book_to_snapshot(book, snapshot)

    assert result.asks.missing_from_local == (Decimal("50003"),)


def test_detects_quantity_mismatch():
    book = make_book()

    snapshot = make_snapshot(
        bids=[("50000", "1.7"), ("49999", "2.0")],
        asks=[("50001", "1.2"), ("50002", "0.8")],
    )

    result = compare_book_to_snapshot(book, snapshot)

    assert result.is_match is False
    assert len(result.bids.quantity_mismatches) == 1

    mismatch = result.bids.quantity_mismatches[0]

    assert mismatch.price == Decimal("50000")
    assert mismatch.local_quantity == Decimal("1.5")
    assert mismatch.snapshot_quantity == Decimal("1.7")


def test_detects_multiple_differences():
    book = make_book()

    snapshot = make_snapshot(
        bids=[("50000", "1.7"), ("49998", "3.0")],
        asks=[("50001", "1.2"), ("50003", "1.0")],
    )

    result = compare_book_to_snapshot(book, snapshot)

    assert result.is_match is False
    assert result.bids.missing_from_local == (Decimal("49998"),)
    assert result.bids.extra_in_local == (Decimal("49999"),)
    assert len(result.bids.quantity_mismatches) == 1
    assert result.asks.missing_from_local == (Decimal("50003"),)
    assert result.asks.extra_in_local == (Decimal("50002"),)


def test_rejects_uninitialized_book():
    book = MarketBook("BTC-USD")
    snapshot = make_snapshot()

    with pytest.raises(RuntimeError):
        compare_book_to_snapshot(book, snapshot)


def test_rejects_wrong_product():
    book = make_book()
    snapshot = make_snapshot(product_id="ETH-USD")

    with pytest.raises(ValueError):
        compare_book_to_snapshot(book, snapshot)


def test_rejects_invalid_book_type():
    snapshot = make_snapshot()

    with pytest.raises(TypeError):
        compare_book_to_snapshot("not a book", snapshot)


def test_rejects_invalid_snapshot_type():
    book = make_book()

    with pytest.raises(TypeError):
        compare_book_to_snapshot(book, {})


def test_comparison_does_not_modify_local_book():
    book = make_book()

    original_bids = book.bids.copy()
    original_asks = book.asks.copy()
    original_sequence = book.sequence_num
    original_timestamp = book.timestamp

    snapshot = make_snapshot(
        bids=[("50000", "9.0")],
        asks=[("50001", "8.0")],
    )

    compare_book_to_snapshot(book, snapshot)

    assert book.bids == original_bids
    assert book.asks == original_asks
    assert book.sequence_num == original_sequence
    assert book.timestamp == original_timestamp
