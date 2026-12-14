
from dataclasses import dataclass
from decimal import Decimal

from src.feed_parser import BookSnapshotEvent
from src.market_book import MarketBook


@dataclass(frozen=True)
class QuantityMismatch:
    price: Decimal
    local_quantity: Decimal
    snapshot_quantity: Decimal


@dataclass(frozen=True)
class SideComparison:
    missing_from_local: tuple[Decimal, ...]
    extra_in_local: tuple[Decimal, ...]
    quantity_mismatches: tuple[QuantityMismatch, ...]

    @property
    def is_match(self) -> bool:
        return (
            not self.missing_from_local
            and not self.extra_in_local
            and not self.quantity_mismatches
        )


@dataclass(frozen=True)
class BookComparison:
    bids: SideComparison
    asks: SideComparison

    @property
    def is_match(self) -> bool:
        return self.bids.is_match and self.asks.is_match


def _compare_side(
    local_levels: dict[Decimal, Decimal],
    snapshot_levels: dict[Decimal, Decimal],
    descending: bool,
) -> SideComparison:
    local_prices = set(local_levels)
    snapshot_prices = set(snapshot_levels)

    missing = snapshot_prices - local_prices
    extra = local_prices - snapshot_prices
    common = local_prices & snapshot_prices

    mismatches = tuple(
        QuantityMismatch(
            price=price,
            local_quantity=local_levels[price],
            snapshot_quantity=snapshot_levels[price],
        )
        for price in sorted(common, reverse=descending)
        if local_levels[price] != snapshot_levels[price]
    )

    return SideComparison(
        missing_from_local=tuple(sorted(missing, reverse=descending)),
        extra_in_local=tuple(sorted(extra, reverse=descending)),
        quantity_mismatches=mismatches,
    )


def compare_book_to_snapshot(
    book: MarketBook,
    snapshot: BookSnapshotEvent,
) -> BookComparison:
    """Compare a local market book with a complete external snapshot."""

    if not isinstance(book, MarketBook):
        raise TypeError("book must be a MarketBook.")

    if not isinstance(snapshot, BookSnapshotEvent):
        raise TypeError("snapshot must be a BookSnapshotEvent.")

    if not book.initialized:
        raise RuntimeError("Cannot compare an uninitialized book.")

    if snapshot.product_id != book.product_id:
        raise ValueError("Snapshot product_id does not match the book.")

    reference_book = MarketBook(book.product_id)
    reference_book.apply_snapshot(snapshot)

    return BookComparison(
        bids=_compare_side(book.bids, reference_book.bids, descending=True),
        asks=_compare_side(book.asks, reference_book.asks, descending=False),
    )
