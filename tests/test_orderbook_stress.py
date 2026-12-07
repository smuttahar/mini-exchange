
import random

from src.orderbook import Order, OrderBook


def test_100000_random_orders_and_cancellations():

    rng = random.Random(42)
    book = OrderBook()

    active_candidates = []

    total_orders = 100_000
    cancellation_interval = 5
    cleanup_interval = 500
    invariant_interval = 10_000

    for order_id in range(1, total_orders + 1):

        side = rng.choice(["buy", "sell"])
        price = rng.randint(95, 105)
        quantity = rng.randint(1, 100) / 100

        order = Order(
            order_id=order_id,
            side=side,
            price=price,
            quantity=quantity
        )

        book.add_limit_order(order)

        # Keep possible IDs for later cancellation
        active_candidates.append(order_id)

        # Attempt a cancellation every five new orders
        if order_id % cancellation_interval == 0:

            if active_candidates:

                candidate_id = rng.choice(active_candidates)
                book.cancel_order(candidate_id)

        # Remove IDs that are no longer active
        if order_id % cleanup_interval == 0:

            active_candidates = [
                candidate_id
                for candidate_id in active_candidates
                if candidate_id in book.orders_by_id
            ]

        # Periodically check the entire book
        if order_id % invariant_interval == 0:

            assert book.assert_invariants() is True

    # Final consistency check
    assert book.assert_invariants() is True

    # Confirm that the test actually processed all orders
    assert len(book.used_order_ids) == total_orders
