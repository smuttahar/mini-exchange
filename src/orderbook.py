
from collections import deque
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Optional

from src.trade import Trade


def _as_decimal(value, field_name: str) -> Decimal:
    """Convert user input without importing binary-float representation noise."""
    try:
        result = value if isinstance(value, Decimal) else Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise ValueError(f"{field_name} must be a finite decimal number") from exc

    if not result.is_finite():
        raise ValueError(f"{field_name} must be a finite decimal number")
    return result


@dataclass(frozen=True, init=False)
class InstrumentConfig:
    """
    Defines the external decimal increments for one trading instrument.

    The order book stores prices as integer ticks and quantities as integer
    quantity units. Decimal values are used only at the API boundary.

    Frozen dataclass behavior makes configurations immutable and hashable.
    """

    price_tick_size: Decimal
    quantity_step_size: Decimal

    def __init__(
        self,
        price_tick_size=Decimal("0.01"),
        quantity_step_size=Decimal("0.00000001"),
    ):
        price_tick_size = _as_decimal(price_tick_size, "price_tick_size")
        quantity_step_size = _as_decimal(
            quantity_step_size, "quantity_step_size"
        )

        if price_tick_size <= 0:
            raise ValueError("price_tick_size must be positive")
        if quantity_step_size <= 0:
            raise ValueError("quantity_step_size must be positive")

        object.__setattr__(self, "price_tick_size", price_tick_size)
        object.__setattr__(self, "quantity_step_size", quantity_step_size)

    def price_to_ticks(self, price) -> int:
        value = _as_decimal(price, "price")
        if value <= 0:
            raise ValueError("Price must be positive")

        value_num, value_den = value.as_integer_ratio()
        step_num, step_den = self.price_tick_size.as_integer_ratio()

        numerator = value_num * step_den
        denominator = value_den * step_num

        ticks, remainder = divmod(numerator, denominator)

        if remainder:
            raise ValueError(
                f"Price {value} is not a multiple of tick size "
                f"{self.price_tick_size}"
            )

        return ticks

    def quantity_to_units(self, quantity) -> int:
        value = _as_decimal(quantity, "quantity")
        if value <= 0:
            raise ValueError("Quantity must be positive")

        value_num, value_den = value.as_integer_ratio()
        step_num, step_den = self.quantity_step_size.as_integer_ratio()

        numerator = value_num * step_den
        denominator = value_den * step_num

        units, remainder = divmod(numerator, denominator)

        if remainder:
            raise ValueError(
                f"Quantity {value} is not a multiple of quantity step "
                f"{self.quantity_step_size}"
            )

        return units

    def ticks_to_price(self, ticks: int) -> Decimal:
        return Decimal(ticks) * self.price_tick_size

    def units_to_quantity(self, units: int) -> Decimal:
        return Decimal(units) * self.quantity_step_size


class Order:
    """An order whose public decimal values are backed by integer units."""

    def __init__(
        self,
        order_id: int,
        side: str,
        price,
        quantity,
        instrument: Optional[InstrumentConfig] = None,
    ):
        self.order_id = order_id
        self.side = side
        self.instrument = instrument or InstrumentConfig()

        self._price_ticks = (
            None if price is None else self.instrument.price_to_ticks(price)
        )
        self._quantity_units = self.instrument.quantity_to_units(quantity)
        self._remaining_units = self._quantity_units
        self._filled_units = 0
        self._cancelled_units = 0
        self.status = "new"

    @property
    def price_ticks(self):
        return self._price_ticks

    @property
    def quantity_units(self):
        return self._quantity_units

    @property
    def remaining_units(self):
        return self._remaining_units

    @property
    def filled_units(self):
        return self._filled_units

    @property
    def cancelled_units(self):
        return self._cancelled_units

    @property
    def price(self):
        if self._price_ticks is None:
            return None
        return self.instrument.ticks_to_price(self._price_ticks)

    @property
    def quantity(self):
        return self.instrument.units_to_quantity(self._quantity_units)

    @property
    def remaining_quantity(self):
        return self.instrument.units_to_quantity(self._remaining_units)

    @property
    def filled_quantity(self):
        return self.instrument.units_to_quantity(self._filled_units)

    @property
    def cancelled_quantity(self):
        return self.instrument.units_to_quantity(self._cancelled_units)


class PriceLevel:
    def __init__(self, price_ticks: int, instrument: InstrumentConfig):
        self.price_ticks = price_ticks
        self.instrument = instrument
        self.orders = deque()

    @property
    def price(self):
        return self.instrument.ticks_to_price(self.price_ticks)

    def add_order(self, order: Order):
        self.orders.append(order)

    def total_quantity_units(self) -> int:
        return sum(order.remaining_units for order in self.orders)

    def total_quantity(self) -> Decimal:
        return self.instrument.units_to_quantity(self.total_quantity_units())


class OrderBook:
    def __init__(self, instrument: Optional[InstrumentConfig] = None):
        self.instrument = instrument or InstrumentConfig()

        # Keys are integer price ticks; FIFO queues hold resting orders.
        self.bids: dict[int, PriceLevel] = {}
        self.asks: dict[int, PriceLevel] = {}

        # Only currently resting orders are indexed here.
        self.orders_by_id: dict[int, Order] = {}
        self.used_order_ids: set[int] = set()

    def best_bid_ticks(self):
        return max(self.bids) if self.bids else None

    def best_ask_ticks(self):
        return min(self.asks) if self.asks else None

    def best_bid(self):
        ticks = self.best_bid_ticks()
        return None if ticks is None else self.instrument.ticks_to_price(ticks)

    def best_ask(self):
        ticks = self.best_ask_ticks()
        return None if ticks is None else self.instrument.ticks_to_price(ticks)

    def spread(self):
        bid = self.best_bid_ticks()
        ask = self.best_ask_ticks()

        if bid is None or ask is None:
            return None

        return self.instrument.ticks_to_price(ask - bid)

    def _validate_order(self, order: Order, is_market: bool):
        if not isinstance(order, Order):
            raise TypeError("order must be an Order instance")

        if order.instrument != self.instrument:
            raise ValueError(
                "Order and order book instrument configurations differ"
            )

        if order.side not in ("buy", "sell"):
            raise ValueError("Side must be 'buy' or 'sell'")

        if order.quantity_units <= 0:
            raise ValueError("Quantity must be positive")

        if is_market:
            if order.price_ticks is not None:
                raise ValueError("Market order price must be None")
        elif order.price_ticks is None or order.price_ticks <= 0:
            raise ValueError("Limit order price must be positive")

        if order.order_id in self.used_order_ids:
            raise ValueError("Order ID has already been used")

        self.used_order_ids.add(order.order_id)

    @staticmethod
    def _event_timestamp(timestamp):
        if timestamp is None:
            return datetime.now(timezone.utc)

        if not isinstance(timestamp, datetime):
            raise TypeError("timestamp must be a datetime")

        if timestamp.tzinfo is None or timestamp.utcoffset() is None:
            raise ValueError("timestamp must be timezone-aware")

        return timestamp

    def add_limit_order(self, order: Order, timestamp=None) -> list[Trade]:
        event_time = self._event_timestamp(timestamp)
        self._validate_order(order, is_market=False)

        trades, remaining = self._match(
            order, order.remaining_units, event_time
        )

        if remaining > 0:
            order._remaining_units = remaining
            book_side = self.bids if order.side == "buy" else self.asks
            price_ticks = order.price_ticks

            if price_ticks not in book_side:
                book_side[price_ticks] = PriceLevel(
                    price_ticks, self.instrument
                )

            book_side[price_ticks].add_order(order)
            self.orders_by_id[order.order_id] = order

            order.status = (
                "partially_filled" if order.filled_units > 0 else "open"
            )
        else:
            order._remaining_units = 0
            order.status = "filled"

        return trades

    def add_market_order(self, order: Order, timestamp=None) -> list[Trade]:
        event_time = self._event_timestamp(timestamp)
        self._validate_order(order, is_market=True)

        trades, remaining = self._match(
            order, order.remaining_units, event_time
        )

        if remaining > 0:
            order._cancelled_units = remaining
            order._remaining_units = 0
            order.status = "cancelled"
        else:
            order._remaining_units = 0
            order.status = "filled"

        return trades

    def cancel_order(self, order_id: int) -> bool:
        order = self.orders_by_id.get(order_id)

        if order is None:
            return False

        book_side = self.bids if order.side == "buy" else self.asks
        price_level = book_side[order.price_ticks]

        # deque.remove is O(n); acceptable for this educational implementation.
        # We can replace this with an indexed intrusive queue if profiling warrants it.
        price_level.orders.remove(order)

        order._cancelled_units = order.remaining_units
        order._remaining_units = 0
        order.status = "cancelled"

        del self.orders_by_id[order_id]

        if not price_level.orders:
            del book_side[order.price_ticks]

        return True

    def _match(self, incoming_order: Order, remaining_units: int, timestamp):
        """Match either side using one shared price-time-priority algorithm."""
        trades = []
        opposite_book = self.asks if incoming_order.side == "buy" else self.bids

        while remaining_units > 0 and opposite_book:
            best_opposite_ticks = (
                min(opposite_book)
                if incoming_order.side == "buy"
                else max(opposite_book)
            )

            if incoming_order.price_ticks is not None:
                crosses = (
                    best_opposite_ticks <= incoming_order.price_ticks
                    if incoming_order.side == "buy"
                    else best_opposite_ticks >= incoming_order.price_ticks
                )

                if not crosses:
                    break

            price_level = opposite_book[best_opposite_ticks]
            resting_order = price_level.orders[0]

            traded_units = min(
                remaining_units, resting_order.remaining_units
            )

            if incoming_order.side == "buy":
                buy_order_id = incoming_order.order_id
                sell_order_id = resting_order.order_id
            else:
                buy_order_id = resting_order.order_id
                sell_order_id = incoming_order.order_id

            trades.append(
                Trade(
                    price_ticks=best_opposite_ticks,
                    quantity_units=traded_units,
                    buy_order_id=buy_order_id,
                    sell_order_id=sell_order_id,
                    timestamp=timestamp,
                    aggressor_side=incoming_order.side,
                    instrument=self.instrument,
                )
            )

            remaining_units -= traded_units
            incoming_order._filled_units += traded_units

            resting_order._remaining_units -= traded_units
            resting_order._filled_units += traded_units

            if resting_order.remaining_units == 0:
                price_level.orders.popleft()
                resting_order.status = "filled"
                del self.orders_by_id[resting_order.order_id]
            else:
                resting_order.status = "partially_filled"

            if not price_level.orders:
                del opposite_book[best_opposite_ticks]

        return trades, remaining_units

    def assert_invariants(self) -> bool:
        seen_orders = {}

        for expected_side, book_side in (
            ("buy", self.bids),
            ("sell", self.asks),
        ):
            for price_ticks, price_level in book_side.items():
                assert isinstance(price_ticks, int)
                assert price_level.price_ticks == price_ticks
                assert price_level.orders

                for order in price_level.orders:
                    assert order.order_id not in seen_orders
                    seen_orders[order.order_id] = order

                    assert order.side == expected_side
                    assert order.price_ticks == price_ticks
                    assert order.remaining_units > 0
                    assert order.status in ("open", "partially_filled")
                    assert order.order_id in self.used_order_ids

                    accounted = (
                        order.filled_units
                        + order.remaining_units
                        + order.cancelled_units
                    )
                    assert order.quantity_units == accounted

        assert set(seen_orders) == set(self.orders_by_id)

        for order_id, order in seen_orders.items():
            assert self.orders_by_id[order_id] is order

        best_bid = self.best_bid_ticks()
        best_ask = self.best_ask_ticks()

        if best_bid is not None and best_ask is not None:
            assert best_bid < best_ask, "Order book is crossed or locked"

        return True
