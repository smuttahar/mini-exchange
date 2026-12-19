import gzip
import json

import pytest

from src.feed_parser import BookSnapshotEvent, LevelUpdateEvent, TradeEvent
from src.replay import MarketDataReplay


def _write_record(handle, record):
    handle.write(json.dumps(record) + "\n")


def _connection_record():
    return {
        "record_type": "connection_started",
        "received_at": "2026-12-19T02:00:00+05:30",
    }


def _snapshot_message(sequence_num=0, product_id="BTC-USD"):
    return {
        "channel": "l2_data",
        "sequence_num": sequence_num,
        "timestamp": "2026-12-19T02:00:00Z",
        "events": [
            {
                "type": "snapshot",
                "product_id": product_id,
                "updates": [
                    {
                        "side": "bid",
                        "event_time": "2026-12-19T02:00:00Z",
                        "price_level": "100",
                        "new_quantity": "2",
                    },
                    {
                        "side": "offer",
                        "event_time": "2026-12-19T02:00:00Z",
                        "price_level": "101",
                        "new_quantity": "3",
                    },
                ],
            }
        ],
    }


def _update_message(sequence_num=1, price="100", quantity="4"):
    return {
        "channel": "l2_data",
        "sequence_num": sequence_num,
        "timestamp": "2026-12-19T02:00:01Z",
        "events": [
            {
                "type": "update",
                "product_id": "BTC-USD",
                "updates": [
                    {
                        "side": "bid",
                        "event_time": "2026-12-19T02:00:01Z",
                        "price_level": price,
                        "new_quantity": quantity,
                    }
                ],
            }
        ],
    }


def _market_data_record(message, received_at="2026-12-19T02:00:00+05:30"):
    return {
        "record_type": "market_data",
        "received_at": received_at,
        "raw_message": json.dumps(message),
    }


def _write_gzip(path, records):
    with gzip.open(path, "wt", encoding="utf-8") as handle:
        for record in records:
            _write_record(handle, record)


def test_replay_applies_snapshot_and_updates_in_record_order(tmp_path):
    path = tmp_path / "recording.jsonl.gz"
    _write_gzip(
        path,
        [
            _connection_record(),
            _market_data_record(_snapshot_message()),
            _market_data_record(_update_message()),
            _market_data_record(_update_message(2, price="99", quantity="0")),
        ],
    )

    replay = MarketDataReplay("BTC-USD", path)
    stats = replay.run()

    assert replay.book.initialized
    assert replay.book.best_bid == 100
    assert replay.book.best_ask == 101
    assert replay.book.bids[next(iter(replay.book.bids))] == 4
    assert stats.connections_seen == 1
    assert stats.records_read == 4
    assert stats.market_data_messages == 3
    assert stats.snapshots_applied == 1
    assert stats.updates_applied == 2
    assert stats.trades_seen == 0


def test_reconnect_resets_book_until_new_snapshot(tmp_path):
    path = tmp_path / "recording.jsonl.gz"
    _write_gzip(
        path,
        [
            _connection_record(),
            _market_data_record(_snapshot_message()),
            _connection_record(),
            _market_data_record(_snapshot_message()),
        ],
    )

    replay = MarketDataReplay("BTC-USD", path)
    stats = replay.run()

    assert stats.connections_seen == 2
    assert stats.snapshots_applied == 2
    assert replay.book.initialized
    assert replay.book.best_bid == 100


def test_update_after_reconnect_without_snapshot_fails(tmp_path):
    path = tmp_path / "recording.jsonl.gz"
    _write_gzip(
        path,
        [
            _connection_record(),
            _market_data_record(_snapshot_message()),
            _connection_record(),
            _market_data_record(_update_message()),
        ],
    )

    replay = MarketDataReplay("BTC-USD", path)

    with pytest.raises(
        RuntimeError,
        match="Cannot apply updates before a snapshot",
    ):
        replay.run()


def test_trade_events_are_counted_and_sent_to_callback(tmp_path):
    path = tmp_path / "recording.jsonl.gz"
    trade_message = {
        "channel": "market_trades",
        "sequence_num": 1,
        "timestamp": "2026-12-19T02:00:01Z",
        "events": [
            {
                "trades": [
                    {
                        "product_id": "BTC-USD",
                        "trade_id": "trade-1",
                        "time": "2026-12-19T02:00:01Z",
                        "side": "BUY",
                        "price": "100.5",
                        "size": "0.2",
                    }
                ]
            }
        ],
    }
    _write_gzip(
        path,
        [
            _connection_record(),
            _market_data_record(_snapshot_message()),
            _market_data_record(trade_message),
        ],
    )

    received_events = []
    replay = MarketDataReplay(
        "BTC-USD",
        path,
        on_event=lambda event, record: received_events.append(
            (event, record.received_at)
        ),
    )
    stats = replay.run()

    assert stats.trades_seen == 1
    assert any(isinstance(event, TradeEvent) for event, _ in received_events)
    assert replay.book.best_bid == 100


def test_heartbeat_messages_are_ignored(tmp_path):
    path = tmp_path / "recording.jsonl.gz"
    heartbeat = {
        "channel": "heartbeats",
        "sequence_num": 1,
        "events": [{"current_time": "2026-12-19T02:00:01Z"}],
    }
    _write_gzip(
        path,
        [
            _connection_record(),
            _market_data_record(_snapshot_message()),
            _market_data_record(heartbeat),
        ],
    )

    replay = MarketDataReplay("BTC-USD", path)
    stats = replay.run()

    assert stats.ignored_messages == 1
    assert stats.snapshots_applied == 1


def test_events_for_other_products_are_ignored(tmp_path):
    path = tmp_path / "recording.jsonl.gz"
    _write_gzip(
        path,
        [
            _connection_record(),
            _market_data_record(_snapshot_message(product_id="ETH-USD")),
        ],
    )

    replay = MarketDataReplay("BTC-USD", path)
    stats = replay.run()

    assert not replay.book.initialized
    assert stats.ignored_product_events == 1
    assert stats.snapshots_applied == 0


def test_directory_replay_uses_sorted_file_order(tmp_path):
    first = tmp_path / "coinbase_btc_usd_2026-12-19_00.jsonl.gz"
    second = tmp_path / "coinbase_btc_usd_2026-12-19_01.jsonl.gz"

    _write_gzip(
        first,
        [_connection_record(), _market_data_record(_snapshot_message())],
    )
    _write_gzip(
        second,
        [_market_data_record(_update_message(sequence_num=1))],
    )

    replay = MarketDataReplay("BTC-USD", tmp_path)
    stats = replay.run()

    assert stats.snapshots_applied == 1
    assert stats.updates_applied == 1
    assert replay.book.bids[next(iter(replay.book.bids))] == 4


def test_invalid_json_reports_file_and_line(tmp_path):
    path = tmp_path / "broken.jsonl.gz"
    with gzip.open(path, "wt", encoding="utf-8") as handle:
        handle.write('{"record_type":"connection_started"}\n')
        handle.write("{not-json}\n")

    replay = MarketDataReplay("BTC-USD", path)

    with pytest.raises(ValueError, match=r"line 2"):
        replay.run()


def test_replay_can_be_run_twice_from_a_clean_state(tmp_path):
    path = tmp_path / "recording.jsonl.gz"
    _write_gzip(
        path,
        [
            _connection_record(),
            _market_data_record(_snapshot_message()),
        ],
    )

    replay = MarketDataReplay("BTC-USD", path)
    first_stats = replay.run()
    second_stats = replay.run()

    assert first_stats.snapshots_applied == 1
    assert second_stats.snapshots_applied == 1
    assert second_stats.records_read == first_stats.records_read
    assert replay.book.initialized
