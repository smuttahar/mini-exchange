
from datetime import datetime, timezone
from decimal import Decimal

import pytest

from src.orderbook import InstrumentConfig, Order, OrderBook


def test_limit_buy_partial_fill():
    book = OrderBook()
    book.add_limit_order(Order(1, "sell", 100, 2))
    incoming = Order(2, "buy", 100, 5)

    trades = book.add_limit_order(incoming)

    assert len(trades) == 1
    assert trades[0].quantity == 2
    assert book.bids[10_000].total_quantity() == 3
    assert incoming.remaining_quantity == 3
    assert incoming.filled_quantity == 2
    assert incoming.status == "partially_filled"


def test_market_buy_cancels_unfilled_quantity():
    book = OrderBook()
    book.add_limit_order(Order(1, "sell", 100, 2))
    market_order = Order(2, "buy", None, 5)

    trades = book.add_market_order(market_order)

    assert len(trades) == 1
    assert trades[0].quantity == 2
    assert market_order.filled_quantity == 2
    assert market_order.cancelled_quantity == 3
    assert market_order.remaining_quantity == 0
    assert market_order.status == "cancelled"


def test_market_sell_matches_highest_bids_first():
    book = OrderBook()
    book.add_limit_order(Order(1, "buy", 103, 2))
    book.add_limit_order(Order(2, "buy", 102, 3))

    trades = book.add_market_order(Order(3, "sell", None, 4))

    assert trades[0].price == 103
    assert trades[0].quantity == 2
    assert trades[1].price == 102
    assert trades[1].quantity == 2


def test_fifo_priority_at_same_price():
    book = OrderBook()
    book.add_limit_order(Order(1, "buy", 100, 2))
    book.add_limit_order(Order(2, "buy", 100, 3))

    trades = book.add_market_order(Order(3, "sell", None, 3))

    assert trades[0].buy_order_id == 1
    assert trades[0].quantity == 2
    assert trades[1].buy_order_id == 2
    assert trades[1].quantity == 1


def test_limit_sell_partial_fill():
    book = OrderBook()
    book.add_limit_order(Order(1, "buy", 100, 2))
    incoming = Order(2, "sell", 100, 5)

    trades = book.add_limit_order(incoming)

    assert len(trades) == 1
    assert trades[0].quantity == 2
    assert book.asks[10_000].total_quantity() == 3


def test_buy_limit_executes_at_resting_ask_price():
    book = OrderBook()
    book.add_limit_order(Order(1, "sell", 100, 2))

    incoming = Order(2, "buy", 105, 2)
    trades = book.add_limit_order(incoming)

    assert len(trades) == 1
    assert trades[0].price == Decimal("100.00")
    assert trades[0].buy_order_id == 2
    assert trades[0].sell_order_id == 1


def test_sell_limit_executes_at_resting_bid_price():
    book = OrderBook()
    book.add_limit_order(Order(1, "buy", 100, 2))

    incoming = Order(2, "sell", 95, 2)
    trades = book.add_limit_order(incoming)

    assert len(trades) == 1
    assert trades[0].price == Decimal("100.00")
    assert trades[0].buy_order_id == 1
    assert trades[0].sell_order_id == 2


def test_buy_limit_respects_price_cap():
    book = OrderBook()
    book.add_limit_order(Order(1, "sell", 100, 2))

    incoming = Order(2, "buy", 99, 2)
    trades = book.add_limit_order(incoming)

    assert trades == []
    assert incoming.filled_quantity == 0
    assert incoming.remaining_quantity == 2
    assert incoming.status == "open"
    assert book.best_bid() == Decimal("99.00")
    assert book.best_ask() == Decimal("100.00")


def test_sell_limit_respects_minimum_price():
    book = OrderBook()
    book.add_limit_order(Order(1, "buy", 100, 2))

    incoming = Order(2, "sell", 101, 2)
    trades = book.add_limit_order(incoming)

    assert trades == []
    assert incoming.filled_quantity == 0
    assert incoming.remaining_quantity == 2
    assert incoming.status == "open"
    assert book.best_bid() == Decimal("100.00")
    assert book.best_ask() == Decimal("101.00")


@pytest.mark.parametrize(
    "resting_side,incoming_side,resting_price,incoming_price",
    [
        ("sell", "buy", 100, 105),
        ("buy", "sell", 100, 95),
    ],
)
def test_exact_fill_completes_incoming_order(
    resting_side,
    incoming_side,
    resting_price,
    incoming_price,
):
    book = OrderBook()
    resting = Order(1, resting_side, resting_price, 2)
    incoming = Order(2, incoming_side, incoming_price, 2)

    book.add_limit_order(resting)
    trades = book.add_limit_order(incoming)

    assert len(trades) == 1
    assert trades[0].quantity == Decimal("2")
    assert trades[0].price == Decimal("100.00")

    assert incoming.filled_quantity == Decimal("2")
    assert incoming.remaining_quantity == Decimal("0")
    assert incoming.cancelled_quantity == Decimal("0")
    assert incoming.status == "filled"

    assert resting.filled_quantity == Decimal("2")
    assert resting.remaining_quantity == Decimal("0")
    assert resting.status == "filled"

    assert incoming.order_id not in book.orders_by_id
    assert resting.order_id not in book.orders_by_id
    assert book.best_bid() is None
    assert book.best_ask() is None
    assert book.assert_invariants() is True


@pytest.mark.parametrize("quantity", [-2, 0])
def test_reject_nonpositive_quantity(quantity):
    with pytest.raises(ValueError):
        Order(1, "buy", 100, quantity)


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
    remaining = list(book.bids[10_000].orders)
    assert len(remaining) == 1
    assert remaining[0].order_id == 2
    assert remaining[0].remaining_quantity == 3


def test_cancelled_order_removes_empty_price_level():
    book = OrderBook()
    book.add_limit_order(Order(1, "buy", 100, 2))
    assert book.cancel_order(1) is True
    assert 10_000 not in book.bids
    assert book.best_bid() is None


def test_cancel_partially_filled_order():
    book = OrderBook()
    book.add_limit_order(Order(1, "sell", 100, 2))
    incoming = Order(2, "buy", 100, 5)
    trades = book.add_limit_order(incoming)

    assert incoming.filled_quantity == 2
    assert incoming.remaining_quantity == 3
    assert book.cancel_order(2) is True
    assert incoming.filled_quantity == 2
    assert incoming.cancelled_quantity == 3
    assert incoming.remaining_quantity == 0
    assert incoming.status == "cancelled"
    assert len(trades) == 1
    assert trades[0].quantity == 2
    assert book.best_bid() is None


def test_cannot_cancel_nonexistent_order():
    assert OrderBook().cancel_order(999) is False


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
    resting = Order(1, "sell", 100, 5)
    book.add_limit_order(resting)
    book.add_limit_order(Order(2, "buy", 100, 2))
    assert resting.filled_quantity == 2
    assert resting.remaining_quantity == 3
    assert resting.status == "partially_filled"
    assert book.assert_invariants() is True


def test_integer_units_are_used_internally():
    book = OrderBook()
    order = Order(1, "buy", "47437.98", "0.50600457")
    book.add_limit_order(order)
    assert order.price_ticks == 4_743_798
    assert order.quantity_units == 50_600_457
    assert list(book.bids) == [4_743_798]
    assert order.price == Decimal("47437.98")
    assert order.quantity == Decimal("0.50600457")


def test_custom_instrument_increments():
    config = InstrumentConfig("0.05", "0.001")
    book = OrderBook(config)
    order = Order(1, "buy", "100.10", "0.125", instrument=config)
    book.add_limit_order(order)
    assert order.price_ticks == 2002
    assert order.quantity_units == 125
    assert book.best_bid() == Decimal("100.10")


@pytest.mark.parametrize(
    "price,quantity",
    [("100.001", "1"), ("100", "0.000000001")],
)
def test_reject_values_not_aligned_to_increments(price, quantity):
    with pytest.raises(ValueError):
        Order(1, "buy", price, quantity)


def test_order_and_book_configurations_must_match():
    book = OrderBook()
    other_config = InstrumentConfig("0.05", "0.001")
    order = Order(1, "buy", "100", "1", instrument=other_config)
    with pytest.raises(ValueError):
        book.add_limit_order(order)


def test_event_timestamp_and_aggressor_side_are_preserved():
    book = OrderBook()
    book.add_limit_order(Order(1, "sell", 100, 2))
    event_time = datetime(2026, 12, 7, 12, 0, tzinfo=timezone.utc)
    trades = book.add_market_order(
        Order(2, "buy", None, 1), timestamp=event_time
    )
    trade = trades[0]
    assert trade.timestamp is event_time
    assert trade.aggressor_side == "buy"
    assert trade.buy_order_id == 2
    assert trade.sell_order_id == 1


def test_add_methods_return_trades_without_persistent_trade_list():
    book = OrderBook()
    book.add_limit_order(Order(1, "sell", 100, 1))
    trades = book.add_market_order(Order(2, "buy", None, 1))
    assert len(trades) == 1
    assert not hasattr(book, "trades")


def test_trade_is_immutable():
    book = OrderBook()
    book.add_limit_order(Order(1, "sell", 100, 1))
    trade = book.add_market_order(Order(2, "buy", None, 1))[0]
    with pytest.raises((AttributeError, TypeError)):
        trade.price_ticks = 1


def test_spread_uses_integer_tick_difference():
    book = OrderBook()
    book.add_limit_order(Order(1, "buy", "100.01", 1))
    book.add_limit_order(Order(2, "sell", "100.03", 1))
    assert book.spread() == Decimal("0.02")

def test_trade_is_hashable():
    book = OrderBook()
    book.add_limit_order(Order(1, "sell", 100, 1))

    trade = book.add_market_order(Order(2, "buy", None, 1))[0]

    assert isinstance(hash(trade), int)
    assert trade in {trade}