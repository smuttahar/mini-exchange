
from dataclasses import dataclass
from collections import deque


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

    def add_limit_order(self, order):

        if order.side == "buy":
            book_side = self.bids

        elif order.side == "sell":
            book_side = self.asks

        else:
            raise ValueError("Side must be 'buy' or 'sell'")

        if order.price not in book_side:
            book_side[order.price] = PriceLevel(order.price)

        book_side[order.price].add_order(order)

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
