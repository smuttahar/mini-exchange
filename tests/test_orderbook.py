
import pytest

from src.orderbook import OrderBook, Order


def test_limit_buy_partial_fill():

    book = OrderBook()

    book.add_limit_order(Order(10, "sell", 105, 3))
    book.add_limit_order(Order(11, "sell", 106, 4))
    book.add_limit_order(Order(20, "buy", 106, 5))

    assert len(book.trades) == 2
    assert book.trades[0].price == 105
    assert book.trades[0].quantity == 3
    assert book.trades[1].price == 106
    assert book.trades[1].quantity == 2

    assert book.best_ask() == 106
    assert book.asks[106].total_quantity() == 2
    assert book.best_bid() is None


def test_market_buy_cancels_unfilled_quantity():

    book = OrderBook()

    book.add_limit_order(Order(10, "sell", 105, 2))
    book.add_limit_order(Order(11, "sell", 106, 1))
    book.add_market_order(Order(20, "buy", None, 5))

    assert len(book.trades) == 2

    total_cost = sum(
        trade.price * trade.quantity
        for trade in book.trades
    )

    assert total_cost == 316
    assert book.best_ask() is None
    assert book.best_bid() is None


def test_market_sell_matches_highest_bids_first():

    book = OrderBook()

    book.add_limit_order(Order(1, "buy", 103, 2))
    book.add_limit_order(Order(2, "buy", 102, 3))
    book.add_market_order(Order(3, "sell", None, 4))

    assert len(book.trades) == 2
    assert book.trades[0].price == 103
    assert book.trades[0].quantity == 2
    assert book.trades[1].price == 102
    assert book.trades[1].quantity == 2

    assert book.best_bid() == 102
    assert book.bids[102].total_quantity() == 1


def test_fifo_priority_at_same_price():

    book = OrderBook()

    book.add_limit_order(Order(10, "sell", 105, 2))
    book.add_limit_order(Order(11, "sell", 105, 3))
    book.add_limit_order(Order(20, "buy", 105, 3))

    assert len(book.trades) == 2
    assert book.trades[0].sell_order_id == 10
    assert book.trades[0].quantity == 2
    assert book.trades[1].sell_order_id == 11
    assert book.trades[1].quantity == 1

    assert book.best_ask() == 105
    assert book.asks[105].total_quantity() == 2


def test_limit_sell_partial_fill():

    book = OrderBook()

    book.add_limit_order(Order(1, "buy", 103, 2))
    book.add_limit_order(Order(2, "buy", 102, 3))
    book.add_limit_order(Order(3, "sell", 102, 6))

    assert len(book.trades) == 2
    assert book.trades[0].price == 103
    assert book.trades[0].quantity == 2
    assert book.trades[1].price == 102
    assert book.trades[1].quantity == 3

    assert book.best_ask() == 102
    assert book.asks[102].total_quantity() == 1
    assert book.best_bid() is None


def test_reject_negative_limit_quantity():

    book = OrderBook()

    with pytest.raises(ValueError):
        book.add_limit_order(Order(30, "buy", 100, -5))


def test_reject_zero_limit_quantity():

    book = OrderBook()

    with pytest.raises(ValueError):
        book.add_limit_order(Order(31, "buy", 100, 0))


def test_reject_invalid_order_side():

    book = OrderBook()

    with pytest.raises(ValueError):
        book.add_limit_order(Order(32, "hold", 100, 5))
