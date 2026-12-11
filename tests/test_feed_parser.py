
import json
from decimal import Decimal

import pytest

from src.feed_parser import (
    BookSnapshotEvent,
    LevelUpdateEvent,
    TradeEvent,
    parse_message,
)


def test_parse_book_snapshot():
    message = {
        "channel": "l2_data",
        "timestamp": "2026-12-09T18:53:20.346095474Z",
        "sequence_num": 0,
        "events": [
            {
                "type": "snapshot",
                "product_id": "BTC-USD",
                "updates": [
                    {
                        "side": "bid",
                        "event_time": "2026-12-09T18:53:20.024326Z",
                        "price_level": "50895.95",
                        "new_quantity": "0.13046851",
                    },
                    {
                        "side": "offer",
                        "event_time": "2026-12-09T18:53:20.024326Z",
                        "price_level": "50896.10",
                        "new_quantity": "0.25",
                    },
                ],
            }
        ],
    }

    events = parse_message(message)

    assert len(events) == 1
    assert isinstance(events[0], BookSnapshotEvent)

    snapshot = events[0]

    assert snapshot.product_id == "BTC-USD"
    assert snapshot.sequence_num == 0
    assert snapshot.timestamp == "2026-12-09T18:53:20.346095474Z"
    assert len(snapshot.levels) == 2

    assert snapshot.levels[0].side == "bid"
    assert snapshot.levels[0].price == Decimal("50895.95")
    assert snapshot.levels[0].quantity == Decimal("0.13046851")

    assert snapshot.levels[1].side == "offer"
    assert snapshot.levels[1].price == Decimal("50896.10")


def test_parse_multiple_level_updates():
    message = {
        "channel": "l2_data",
        "timestamp": "2026-12-09T18:53:20.37220766Z",
        "sequence_num": 1,
        "events": [
            {
                "type": "update",
                "product_id": "BTC-USD",
                "updates": [
                    {
                        "side": "bid",
                        "event_time": "2026-12-09T18:53:20.372Z",
                        "price_level": "50893.62",
                        "new_quantity": "0",
                    },
                    {
                        "side": "bid",
                        "event_time": "2026-12-09T18:53:20.372Z",
                        "price_level": "50842",
                        "new_quantity": "0.1",
                    },
                ],
            }
        ],
    }

    events = parse_message(message)

    assert len(events) == 2
    assert all(isinstance(event, LevelUpdateEvent) for event in events)

    assert events[0].price == Decimal("50893.62")
    assert events[0].new_quantity == Decimal("0")

    assert events[1].price == Decimal("50842")
    assert events[1].new_quantity == Decimal("0.1")

    assert events[0].sequence_num == 1


def test_zero_quantity_is_preserved_as_level_removal():
    message = {
        "channel": "l2_data",
        "sequence_num": 10,
        "events": [
            {
                "type": "update",
                "product_id": "BTC-USD",
                "updates": [
                    {
                        "side": "bid",
                        "event_time": "2026-12-11T08:00:00Z",
                        "price_level": "50000",
                        "new_quantity": "0",
                    }
                ],
            }
        ],
    }

    events = parse_message(message)

    assert len(events) == 1
    assert events[0].new_quantity == Decimal("0")


def test_parse_market_trades_snapshot():
    message = {
        "channel": "market_trades",
        "timestamp": "2026-12-11T08:40:13.314553233Z",
        "sequence_num": 4,
        "events": [
            {
                "type": "snapshot",
                "trades": [
                    {
                        "product_id": "BTC-USD",
                        "trade_id": "1182095424",
                        "price": "46641.47",
                        "size": "0.00021661",
                        "time": "2026-12-11T08:40:12.519817Z",
                        "side": "BUY",
                    },
                    {
                        "product_id": "BTC-USD",
                        "trade_id": "1182095425",
                        "price": "46642.00",
                        "size": "0.001",
                        "time": "2026-12-11T08:40:12.620000Z",
                        "side": "SELL",
                    },
                ],
            }
        ],
    }

    events = parse_message(message)

    assert len(events) == 2
    assert all(isinstance(event, TradeEvent) for event in events)

    first_trade = events[0]

    assert first_trade.product_id == "BTC-USD"
    assert first_trade.trade_id == "1182095424"
    assert first_trade.price == Decimal("46641.47")
    assert first_trade.size == Decimal("0.00021661")
    assert first_trade.trade_time == "2026-12-11T08:40:12.519817Z"
    assert first_trade.side == "BUY"
    assert first_trade.sequence_num == 4


def test_market_trades_update_event_is_also_parsed():
    message = {
        "channel": "market_trades",
        "timestamp": "2026-12-11T08:41:00Z",
        "sequence_num": 5,
        "events": [
            {
                "type": "update",
                "trades": [
                    {
                        "product_id": "BTC-USD",
                        "trade_id": "1182095426",
                        "price": "46650.00",
                        "size": "0.01",
                        "time": "2026-12-11T08:41:00Z",
                        "side": "BUY",
                    }
                ],
            }
        ],
    }

    events = parse_message(message)

    assert len(events) == 1
    assert isinstance(events[0], TradeEvent)
    assert events[0].trade_id == "1182095426"


def test_parse_json_string():
    message = {
        "channel": "market_trades",
        "sequence_num": 6,
        "events": [
            {
                "type": "update",
                "trades": [
                    {
                        "product_id": "BTC-USD",
                        "trade_id": "123",
                        "price": "100",
                        "size": "0.5",
                        "time": "2026-12-11T08:42:00Z",
                        "side": "SELL",
                    }
                ],
            }
        ],
    }

    events = parse_message(json.dumps(message))

    assert len(events) == 1
    assert isinstance(events[0], TradeEvent)


def test_heartbeat_message_returns_empty_list():
    message = {
        "channel": "heartbeats",
        "sequence_num": 100,
        "events": [],
    }

    assert parse_message(message) == []


def test_unknown_channel_returns_empty_list():
    message = {
        "channel": "subscriptions",
        "events": [],
    }

    assert parse_message(message) == []


def test_invalid_json_raises_value_error():
    with pytest.raises(ValueError, match="not valid JSON"):
        parse_message("{invalid json")


def test_invalid_level_2_side_raises_value_error():
    message = {
        "channel": "l2_data",
        "events": [
            {
                "type": "update",
                "product_id": "BTC-USD",
                "updates": [
                    {
                        "side": "BUY",
                        "event_time": "2026-12-11T08:00:00Z",
                        "price_level": "50000",
                        "new_quantity": "0.5",
                    }
                ],
            }
        ],
    }

    with pytest.raises(ValueError, match="Level 2 side"):
        parse_message(message)


def test_invalid_decimal_raises_value_error():
    message = {
        "channel": "l2_data",
        "events": [
            {
                "type": "update",
                "product_id": "BTC-USD",
                "updates": [
                    {
                        "side": "bid",
                        "event_time": "2026-12-11T08:00:00Z",
                        "price_level": "not-a-price",
                        "new_quantity": "0.5",
                    }
                ],
            }
        ],
    }

    with pytest.raises(ValueError, match="price_level"):
        parse_message(message)


def test_trade_with_invalid_side_raises_value_error():
    message = {
        "channel": "market_trades",
        "events": [
            {
                "type": "update",
                "trades": [
                    {
                        "product_id": "BTC-USD",
                        "trade_id": "123",
                        "price": "50000",
                        "size": "0.5",
                        "time": "2026-12-11T08:00:00Z",
                        "side": "bid",
                    }
                ],
            }
        ],
    }

    with pytest.raises(ValueError, match="Trade side"):
        parse_message(message)
