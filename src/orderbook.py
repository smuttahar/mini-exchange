
from dataclasses import dataclass, field
from collections import deque
from datetime import datetime, timezone
import math

from src.trade import Trade


@dataclass
class Order:
    order_id: int
    side: str
    price: float | None
    quantity: float

    remaining_quantity: float = field(init=False)
    filled_quantity: float = field(default=0.0, init=False)
    cancelled_quantity: float = field(default=0.0, init=False)
    status: str = field(default="new", init=False)

    def __post_init__(self):
        self.remaining_quantity = self.quantity


class PriceLevel:

    def __init__(self, price):
        self.price = price
        self.orders = deque()

    def add_order(self, order):
        self.orders.append(order)

    def total_quantity(self):
        return sum(
            order.remaining_quantity
            for order in self.orders
        )


class OrderBook:

    def __init__(self):
        self.bids = {}
        self.asks = {}
        self.trades = []

        # Currently resting orders, indexed by order ID
        self.orders_by_id = {}

        # All IDs used during this order book's lifetime
        self.used_order_ids = set()

    def best_bid(self):

        if not self.bids:
            return None

        return max(self.bids.keys())

    def best_ask(self):

        if not self.asks:
            return None

        return min(self.asks.keys())

    def spread(self):

        bid = self.best_bid()
        ask = self.best_ask()

        if bid is None or ask is None:
            return None

        return ask - bid

    def _validate_order(self, order, is_market):

        if order.side not in ("buy", "sell"):
            raise ValueError("Side must be 'buy' or 'sell'")

        if order.quantity <= 0:
            raise ValueError("Quantity must be positive")

        if is_market:

            if order.price is not None:
                raise ValueError("Market order price must be None")

        else:

            if order.price is None or order.price <= 0:
                raise ValueError("Limit order price must be positive")

        if order.order_id in self.used_order_ids:
            raise ValueError("Order ID has already been used")

        self.used_order_ids.add(order.order_id)

    def add_limit_order(self, order):

        self._validate_order(order, is_market=False)

        remaining = order.remaining_quantity

        if order.side == "buy":
            remaining = self._match_buy(order, remaining)
        else:
            remaining = self._match_sell(order, remaining)

        if remaining > 0:

            order.remaining_quantity = remaining

            if order.side == "buy":
                book_side = self.bids
            else:
                book_side = self.asks

            if order.price not in book_side:
                book_side[order.price] = PriceLevel(order.price)

            book_side[order.price].add_order(order)
            self.orders_by_id[order.order_id] = order

            if order.filled_quantity > 0:
                order.status = "partially_filled"
            else:
                order.status = "open"

        else:
            order.remaining_quantity = 0
            order.status = "filled"

    def add_market_order(self, order):

        self._validate_order(order, is_market=True)

        if order.side == "buy":
            remaining = self._match_buy(
                order,
                order.remaining_quantity
            )
        else:
            remaining = self._match_sell(
                order,
                order.remaining_quantity
            )

        if remaining > 0:

            # Unfilled market-order quantity is cancelled
            order.cancelled_quantity = remaining
            order.remaining_quantity = 0
            order.status = "cancelled"

        else:
            order.remaining_quantity = 0
            order.status = "filled"

    def cancel_order(self, order_id):

        order = self.orders_by_id.get(order_id)

        if order is None:
            return False

        if order.side == "buy":
            book_side = self.bids
        else:
            book_side = self.asks

        price_level = book_side[order.price]

        # Remove the order from its FIFO queue
        price_level.orders.remove(order)

        # Cancel only the unfilled quantity
        order.cancelled_quantity = order.remaining_quantity
        order.remaining_quantity = 0
        order.status = "cancelled"

        del self.orders_by_id[order_id]

        # Delete empty price levels
        if not price_level.orders:
            del book_side[order.price]

        return True

    def assert_invariants(self):
        """
        Check that the internal order book structures are consistent.

        Raises AssertionError if an invariant is violated.
        Returns True if all checks pass.
        """

        seen_orders = {}

        for expected_side, book_side in (
            ("buy", self.bids),
            ("sell", self.asks)
        ):

            for price, price_level in book_side.items():

                assert price_level.price == price, (
                    "Price level key does not match its price"
                )

                assert len(price_level.orders) > 0, (
                    "Empty price level found"
                )

                for order in price_level.orders:

                    assert order.order_id not in seen_orders, (
                        "Duplicate order found in the book"
                    )

                    seen_orders[order.order_id] = order

                    assert order.side == expected_side, (
                        "Order is stored on the wrong side"
                    )

                    assert order.price == price, (
                        "Order price does not match its price level"
                    )

                    assert order.remaining_quantity > 0, (
                        "Resting order has no remaining quantity"
                    )

                    assert order.status in (
                        "open",
                        "partially_filled"
                    ), "Resting order has an invalid status"

                    assert order.order_id in self.used_order_ids, (
                        "Resting order ID was never registered"
                    )

                    accounted_quantity = (
                        order.filled_quantity
                        + order.remaining_quantity
                        + order.cancelled_quantity
                    )

                    assert math.isclose(
                        order.quantity,
                        accounted_quantity,
                        rel_tol=1e-9,
                        abs_tol=1e-9
                    ), "Order quantities do not add up"

        # Every resting order must appear in the ID dictionary
        assert set(seen_orders.keys()) == set(
            self.orders_by_id.keys()
        ), "Order book and order ID dictionary do not match"

        # Both structures must refer to the same order objects
        for order_id, order in seen_orders.items():

            assert self.orders_by_id[order_id] is order, (
                "Order ID dictionary points to a different object"
            )

        # A valid continuous order book cannot be crossed
        best_bid = self.best_bid()
        best_ask = self.best_ask()

        if best_bid is not None and best_ask is not None:

            assert best_bid < best_ask, (
                "Order book is crossed or locked"
            )

        return True

    def _match_buy(self, incoming_order, remaining):

        while remaining > 0:

            best_ask = self.best_ask()

            if best_ask is None:
                break

            # A limit buy cannot pay more than its limit price
            if (
                incoming_order.price is not None
                and best_ask > incoming_order.price
            ):
                break

            price_level = self.asks[best_ask]
            resting_order = price_level.orders[0]

            traded_quantity = min(
                remaining,
                resting_order.remaining_quantity
            )

            self.trades.append(
                Trade(
                    price=best_ask,
                    quantity=traded_quantity,
                    buy_order_id=incoming_order.order_id,
                    sell_order_id=resting_order.order_id,
                    timestamp=datetime.now(timezone.utc)
                )
            )

            remaining -= traded_quantity
            incoming_order.filled_quantity += traded_quantity

            resting_order.remaining_quantity -= traded_quantity
            resting_order.filled_quantity += traded_quantity

            if resting_order.remaining_quantity == 0:

                price_level.orders.popleft()
                resting_order.status = "filled"

                del self.orders_by_id[resting_order.order_id]

            else:
                resting_order.status = "partially_filled"

            if not price_level.orders:
                del self.asks[best_ask]

        return remaining

    def _match_sell(self, incoming_order, remaining):

        while remaining > 0:

            best_bid = self.best_bid()

            if best_bid is None:
                break

            # A limit sell cannot accept less than its limit price
            if (
                incoming_order.price is not None
                and best_bid < incoming_order.price
            ):
                break

            price_level = self.bids[best_bid]
            resting_order = price_level.orders[0]

            traded_quantity = min(
                remaining,
                resting_order.remaining_quantity
            )

            self.trades.append(
                Trade(
                    price=best_bid,
                    quantity=traded_quantity,
                    buy_order_id=resting_order.order_id,
                    sell_order_id=incoming_order.order_id,
                    timestamp=datetime.now(timezone.utc)
                )
            )

            remaining -= traded_quantity
            incoming_order.filled_quantity += traded_quantity

            resting_order.remaining_quantity -= traded_quantity
            resting_order.filled_quantity += traded_quantity

            if resting_order.remaining_quantity == 0:

                price_level.orders.popleft()
                resting_order.status = "filled"

                del self.orders_by_id[resting_order.order_id]

            else:
                resting_order.status = "partially_filled"

            if not price_level.orders:
                del self.bids[best_bid]

        return remaining
