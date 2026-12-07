import random

from src.orderbook import Order, OrderBook


def test_100000_random_orders_and_cancellations():
    rng = random.Random(42)
    book = OrderBook()
    active_candidates = []

    total_orders = 100_000
    for order_id in range(1, total_orders + 1):
        side = rng.choice(["buy", "sell"])
        price = rng.randint(95, 105)
        quantity = rng.randint(1, 100) / 100

        book.add_limit_order(
            Order(order_id=order_id, side=side, price=price, quantity=quantity)
        )
        active_candidates.append(order_id)

        if order_id % 5 == 0 and active_candidates:
            book.cancel_order(rng.choice(active_candidates))

        if order_id % 500 == 0:
            active_candidates = [
                candidate for candidate in active_candidates
                if candidate in book.orders_by_id
            ]

        if order_id % 10_000 == 0:
            assert book.assert_invariants() is True

    assert book.assert_invariants() is True
    assert len(book.used_order_ids) == total_orders
