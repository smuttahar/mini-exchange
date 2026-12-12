
from decimal import Decimal

from src.feed_parser import BookSnapshotEvent, LevelUpdateEvent


class MarketBook:
    """Local representation of an external Level 2 market order book."""

    def __init__(self, product_id: str):
        if not isinstance(product_id, str) or not product_id:
            raise ValueError("product_id must be a non-empty string.")

        self.product_id = product_id
        self.bids: dict[Decimal, Decimal] = {}
        self.asks: dict[Decimal, Decimal] = {}
        self.sequence_num: int | None = None
        self.timestamp: str | None = None
        self.initialized = False

    def apply_snapshot(self, event: BookSnapshotEvent) -> None:
        """Replace the current book with a complete snapshot."""

        if not isinstance(event, BookSnapshotEvent):
            raise TypeError("event must be a BookSnapshotEvent.")

        if event.product_id != self.product_id:
            raise ValueError("Snapshot product_id does not match the book.")

        new_bids = {}
        new_asks = {}

        for level in event.levels:
            if level.side == "bid":
                target = new_bids
            elif level.side == "offer":
                target = new_asks
            else:
                raise ValueError(f"Unsupported book side: {level.side}")

            if level.price <= 0:
                raise ValueError("Price must be greater than zero.")

            if level.quantity < 0:
                raise ValueError("Quantity cannot be negative.")

            if level.quantity == 0:
                target.pop(level.price, None)
            else:
                target[level.price] = level.quantity

        self.bids = new_bids
        self.asks = new_asks
        self.sequence_num = event.sequence_num
        self.timestamp = event.timestamp
        self.initialized = True

    def apply_update(self, event: LevelUpdateEvent) -> None:
        """Apply one replacement-quantity update to the book."""

        if not isinstance(event, LevelUpdateEvent):
            raise TypeError("event must be a LevelUpdateEvent.")

        if not self.initialized:
            raise RuntimeError("Cannot apply updates before a snapshot.")

        if event.product_id != self.product_id:
            raise ValueError("Update product_id does not match the book.")

        if event.side == "bid":
            target = self.bids
        elif event.side == "offer":
            target = self.asks
        else:
            raise ValueError(f"Unsupported book side: {event.side}")

        if event.price <= 0:
            raise ValueError("Price must be greater than zero.")

        if event.new_quantity < 0:
            raise ValueError("Quantity cannot be negative.")

        if event.new_quantity == 0:
            target.pop(event.price, None)
        else:
            target[event.price] = event.new_quantity

        if event.sequence_num is not None:
            self.sequence_num = event.sequence_num

        if event.timestamp is not None:
            self.timestamp = event.timestamp

    @property
    def best_bid(self) -> Decimal | None:
        """Return the highest bid price."""

        if not self.bids:
            return None

        return max(self.bids)

    @property
    def best_ask(self) -> Decimal | None:
        """Return the lowest ask price."""

        if not self.asks:
            return None

        return min(self.asks)

    @property
    def spread(self) -> Decimal | None:
        """Return the difference between best ask and best bid."""

        if self.best_bid is None or self.best_ask is None:
            return None

        return self.best_ask - self.best_bid

    def is_valid(self) -> bool:
        """Check whether the initialized book is non-crossed."""

        if not self.initialized:
            return False

        if self.best_bid is None or self.best_ask is None:
            return False

        return self.best_bid < self.best_ask
