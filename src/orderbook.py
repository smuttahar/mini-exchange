
from dataclasses import dataclass
from collections import deque
from datetime import datetime, timezone

from src.trade import Trade


@dataclass
class Order:
    order_id: int
    side: str
    price: float
    quantity: float


class PriceLevel:

    def __init__(self, price):
        self.price = price
        self.orders = deque()

    def add_order(self, order):
        self.orders.append(order)

    def total_quantity(self):
        return sum(order.quantity for order in self.orders)


class OrderBook:

    def __init__(self):
        self.bids = {}
        self.asks = {}
        self.trades = []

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

    def add_limit_order(self, order):

        if order.side not in ("buy", "sell"):
            raise ValueError("Side must be 'buy' or 'sell'")

        if order.price <= 0 or order.quantity <= 0:
            raise ValueError("Price and quantity must be positive")

        remaining = order.quantity

        if order.side == "buy":
            remaining = self._match_buy(order, remaining)
        else:
            remaining = self._match_sell(order, remaining)

        # Add any unfilled quantity to the order book
        if remaining > 0:

            order.quantity = remaining

            if order.side == "buy":
                book_side = self.bids
            else:
                book_side = self.asks

            if order.price not in book_side:
                book_side[order.price] = PriceLevel(order.price)

            book_side[order.price].add_order(order)

    def add_market_order(self, order):

        if order.side not in ("buy", "sell"):
            raise ValueError("Side must be 'buy' or 'sell'")

        if order.quantity <= 0:
            raise ValueError("Quantity must be positive")

        if order.side == "buy":
            self._match_buy(order, order.quantity)
        else:
            self._match_sell(order, order.quantity)

        # Any unfilled market-order quantity is cancelled

    def _match_buy(self, incoming_order, remaining):

        while remaining > 0:

            best_ask = self.best_ask()

            if best_ask is None:
                break

            # A limit buy cannot pay more than its limit price
            if incoming_order.price is not None and best_ask > incoming_order.price:
                break

            price_level = self.asks[best_ask]
            resting_order = price_level.orders[0]

            traded_quantity = min(
                remaining,
                resting_order.quantity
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
            resting_order.quantity -= traded_quantity

            if resting_order.quantity == 0:
                price_level.orders.popleft()

            if not price_level.orders:
                del self.asks[best_ask]

        return remaining

    def _match_sell(self, incoming_order, remaining):

        while remaining > 0:

            best_bid = self.best_bid()

            if best_bid is None:
                break

            # A limit sell cannot accept less than its limit price
            if incoming_order.price is not None and best_bid < incoming_order.price:
                break

            price_level = self.bids[best_bid]
            resting_order = price_level.orders[0]

            traded_quantity = min(
                remaining,
                resting_order.quantity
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
            resting_order.quantity -= traded_quantity

            if resting_order.quantity == 0:
                price_level.orders.popleft()

            if not price_level.orders:
                del self.bids[best_bid]

        return remaining
