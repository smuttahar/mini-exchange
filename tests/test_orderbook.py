
import pytest

from src.orderbook import Order, OrderBook


def test_limit_buy_partial_fill():

    book = OrderBook()

    book.add_limit_order(Order(1, "sell", 100, 2))
    book.add_limit_order(Order(2, "buy", 100, 5))

    assert len(book.trades) == 1
    assert book.trades[0].quantity == 2

    assert book.bids[100].total_quantity() == 3
    assert book.orders_by_id[2].remaining_quantity == 3
    assert book.orders_by_id[2].filled_quantity == 2
    assert book.orders_by_id[2].status == "partially_filled"


def test_market_buy_cancels_unfilled_quantity():

    book = OrderBook()

    book.add_limit_order(Order(1, "sell", 100, 2))

    market_order = Order(2, "buy", None, 5)
    book.add_market_order(market_order)

    assert len(book.trades) == 1
    assert book.trades[0].quantity == 2

    assert market_order.filled_quantity == 2
    assert market_order.cancelled_quantity == 3
    assert market_order.remaining_quantity == 0
    assert market_order.status == "cancelled"


def test_market_sell_matches_highest_bids_first():

    book = OrderBook()

    book.add_limit_order(Order(1, "buy", 103, 2))
    book.add_limit_order(Order(2, "buy", 102, 3))

    market_order = Order(3, "sell", None, 4)
    book.add_market_order(market_order)

    assert book.trades[0].price == 103
    assert book.trades[0].quantity == 2

    assert book.trades[1].price == 102
    assert book.trades[1].quantity == 2


def test_fifo_priority_at_same_price():

    book = OrderBook()

    book.add_limit_order(Order(1, "buy", 100, 2))
    book.add_limit_order(Order(2, "buy", 100, 3))

    market_order = Order(3, "sell", None, 3)
    book.add_market_order(market_order)

    assert book.trades[0].buy_order_id == 1
    assert book.trades[0].quantity == 2

    assert book.trades[1].buy_order_id == 2
    assert book.trades[1].quantity == 1


def test_limit_sell_partial_fill():

    book = OrderBook()

    book.add_limit_order(Order(1, "buy", 100, 2))
    book.add_limit_order(Order(2, "sell", 100, 5))

    assert len(book.trades) == 1
    assert book.trades[0].quantity == 2

    assert book.asks[100].total_quantity() == 3


def test_reject_negative_limit_quantity():

    book = OrderBook()

    with pytest.raises(ValueError):
        book.add_limit_order(Order(1, "buy", 100, -2))


def test_reject_zero_limit_quantity():

    book = OrderBook()

    with pytest.raises(ValueError):
        book.add_limit_order(Order(1, "buy", 100, 0))


def test_reject_invalid_order_side():

    book = OrderBook()

    with pytest.raises(ValueError):
        book.add_limit_order(Order(1, "hold", 100, 2))


def test_cancel_order():

    book = OrderBook()

    book.add_limit_order(Order(1, "buy", 100, 2))
    book.add_limit_order(Order(2, "buy", 100, 3))

    assert book.cancel_order(1) is True

    assert 1 not in book.orders_by_id
    assert 2 in book.orders_by_id

    remaining_orders = list(book.bids[100].orders)

    assert len(remaining_orders) == 1
    assert remaining_orders[0].order_id == 2
    assert remaining_orders[0].remaining_quantity == 3


def test_cancelled_order_removes_empty_price_level():

    book = OrderBook()

    book.add_limit_order(Order(1, "buy", 100, 2))

    assert book.cancel_order(1) is True

    assert 100 not in book.bids
    assert book.best_bid() is None


def test_cancel_partially_filled_order():

    book = OrderBook()

    book.add_limit_order(Order(1, "sell", 100, 2))

    incoming_order = Order(2, "buy", 100, 5)
    book.add_limit_order(incoming_order)

    assert incoming_order.quantity == 5
    assert incoming_order.filled_quantity == 2
    assert incoming_order.remaining_quantity == 3

    assert book.cancel_order(2) is True

    assert incoming_order.filled_quantity == 2
    assert incoming_order.cancelled_quantity == 3
    assert incoming_order.remaining_quantity == 0
    assert incoming_order.status == "cancelled"

    assert len(book.trades) == 1
    assert book.trades[0].quantity == 2

    assert book.best_bid() is None


def test_cannot_cancel_nonexistent_order():

    book = OrderBook()

    assert book.cancel_order(999) is False


def test_cannot_reuse_order_id():

    book = OrderBook()

    book.add_limit_order(Order(1, "buy", 100, 2))
    book.cancel_order(1)

    with pytest.raises(ValueError):
        book.add_limit_order(Order(1, "buy", 99, 3))


def test_invariants_after_order_operations():

    book = OrderBook()

    book.add_limit_order(Order(1, "buy", 100, 5))
    book.add_limit_order(Order(2, "buy", 100, 3))
    book.add_limit_order(Order(3, "sell", 105, 4))

    assert book.assert_invariants() is True

    book.add_limit_order(Order(4, "sell", 100, 2))

    assert book.assert_invariants() is True

    book.cancel_order(2)

    assert book.assert_invariants() is True


def test_resting_order_status_changes_after_partial_fill():

    book = OrderBook()

    resting_order = Order(1, "sell", 100, 5)
    book.add_limit_order(resting_order)

    incoming_order = Order(2, "buy", 100, 2)
    book.add_limit_order(incoming_order)

    assert resting_order.filled_quantity == 2
    assert resting_order.remaining_quantity == 3
    assert resting_order.status == "partially_filled"

    assert book.assert_invariants() is True
