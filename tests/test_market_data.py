import asyncio
import json

import pytest

from src.market_data import SequenceGapDetector, connect_and_record


def test_sequence_gap_detector_initializes_and_detects_skipped_number():
    detector = SequenceGapDetector()

    assert detector.observe({"sequence_num": 100}) is None
    assert detector.previous_sequence == 100

    assert detector.observe({"sequence_num": 101}) is None
    assert detector.observe({"sequence_num": 103}) == (101, 103)
    assert detector.previous_sequence == 103


def test_sequence_gap_detector_ignores_messages_without_sequence():
    detector = SequenceGapDetector()

    assert detector.observe({"type": "subscriptions"}) is None
    assert detector.previous_sequence is None


def test_sequence_gap_detector_rejects_non_integer_sequence():
    detector = SequenceGapDetector()

    with pytest.raises(ValueError):
        detector.observe({"sequence_num": "not-an-integer"})


def test_sequence_gap_detector_tracks_sequence_across_channels():
    detector = SequenceGapDetector()

    l2_message = {
        "channel": "l2_data",
        "sequence_num": 100,
    }
    heartbeat = {
        "channel": "heartbeats",
        "sequence_num": 101,
    }
    next_l2_message = {
        "channel": "l2_data",
        "sequence_num": 102,
    }

    assert detector.observe(l2_message) is None
    assert detector.observe(heartbeat) is None
    assert detector.observe(next_l2_message) is None
    assert detector.previous_sequence == 102


class FakeRecorder:
    def __init__(self):
        self.records = []

    def write_connection_started(self):
        self.records.append(("marker", None))

    def write(self, raw_message):
        self.records.append(("message", raw_message))


class FakeWebSocket:
    def __init__(self, messages=None):
        self.sent = []
        self.messages = list(messages or [])

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, traceback):
        return False

    async def send(self, message):
        self.sent.append(json.loads(message))

    async def recv(self):
        if self.messages:
            return self.messages.pop(0)

        raise OSError("simulated connection loss")


def test_connection_without_market_data_does_not_call_callback(monkeypatch):
    fake_websocket = FakeWebSocket()

    monkeypatch.setattr(
        "src.market_data.websockets.connect",
        lambda *args, **kwargs: fake_websocket,
    )

    recorder = FakeRecorder()
    market_data_received = []

    def on_first_market_data():
        market_data_received.append(True)

    with pytest.raises(OSError, match="simulated connection loss"):
        asyncio.run(
            connect_and_record(
                recorder,
                on_first_market_data=on_first_market_data,
            )
        )

    assert recorder.records == [("marker", None)]
    assert market_data_received == []
    assert len(fake_websocket.sent) == 3


def test_subscribes_to_level2_heartbeats_and_market_trades(monkeypatch):
    fake_websocket = FakeWebSocket()

    monkeypatch.setattr(
        "src.market_data.websockets.connect",
        lambda *args, **kwargs: fake_websocket,
    )

    recorder = FakeRecorder()

    with pytest.raises(OSError, match="simulated connection loss"):
        asyncio.run(connect_and_record(recorder))

    assert fake_websocket.sent == [
        {
            "type": "subscribe",
            "product_ids": ["BTC-USD"],
            "channel": "level2",
        },
        {
            "type": "subscribe",
            "product_ids": ["BTC-USD"],
            "channel": "heartbeats",
        },
        {
            "type": "subscribe",
            "product_ids": ["BTC-USD"],
            "channel": "market_trades",
        },
    ]


def test_heartbeat_does_not_call_callback(monkeypatch):
    heartbeat = json.dumps({
        "channel": "heartbeats",
        "sequence_num": 100,
    })

    fake_websocket = FakeWebSocket([heartbeat])

    monkeypatch.setattr(
        "src.market_data.websockets.connect",
        lambda *args, **kwargs: fake_websocket,
    )

    recorder = FakeRecorder()
    market_data_received = []

    def on_first_market_data():
        market_data_received.append(True)

    with pytest.raises(OSError, match="simulated connection loss"):
        asyncio.run(
            connect_and_record(
                recorder,
                on_first_market_data=on_first_market_data,
            )
        )

    assert market_data_received == []
    assert len(recorder.records) == 2


def test_market_trade_does_not_call_l2_callback(monkeypatch):
    market_trade = json.dumps({
        "channel": "market_trades",
        "sequence_num": 100,
        "events": [],
    })

    fake_websocket = FakeWebSocket([market_trade])

    monkeypatch.setattr(
        "src.market_data.websockets.connect",
        lambda *args, **kwargs: fake_websocket,
    )

    recorder = FakeRecorder()
    market_data_received = []

    def on_first_market_data():
        market_data_received.append(True)

    with pytest.raises(OSError, match="simulated connection loss"):
        asyncio.run(
            connect_and_record(
                recorder,
                on_first_market_data=on_first_market_data,
            )
        )

    assert market_data_received == []
    assert len(recorder.records) == 2


def test_first_l2_message_calls_callback_once(monkeypatch):
    heartbeat = json.dumps({
        "channel": "heartbeats",
        "sequence_num": 100,
    })

    first_l2_message = json.dumps({
        "channel": "l2_data",
        "sequence_num": 101,
        "events": [],
    })

    second_l2_message = json.dumps({
        "channel": "l2_data",
        "sequence_num": 102,
        "events": [],
    })

    fake_websocket = FakeWebSocket([
        heartbeat,
        first_l2_message,
        second_l2_message,
    ])

    monkeypatch.setattr(
        "src.market_data.websockets.connect",
        lambda *args, **kwargs: fake_websocket,
    )

    recorder = FakeRecorder()
    callback_record_counts = []

    def on_first_market_data():
        callback_record_counts.append(len(recorder.records))

    with pytest.raises(OSError, match="simulated connection loss"):
        asyncio.run(
            connect_and_record(
                recorder,
                on_first_market_data=on_first_market_data,
            )
        )

    # Marker + heartbeat + first L2 message + second L2 message.
    assert len(recorder.records) == 4

    # The callback runs after the first L2 message has been recorded.
    assert callback_record_counts == [3]