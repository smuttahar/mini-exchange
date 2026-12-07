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


class FakeRecorder:
    def __init__(self):
        self.records = []

    def write_connection_started(self):
        self.records.append(("marker", None))

    def write(self, raw_message):
        self.records.append(("message", raw_message))


class FakeWebSocket:
    def __init__(self):
        self.sent = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, traceback):
        return False

    async def send(self, message):
        self.sent.append(json.loads(message))

    async def recv(self):
        raise OSError("simulated connection loss")


def test_connection_marker_and_callback_happen_after_connect(monkeypatch):
    fake_websocket = FakeWebSocket()
    monkeypatch.setattr(
        "src.market_data.websockets.connect",
        lambda *args, **kwargs: fake_websocket,
    )

    recorder = FakeRecorder()
    connected = []

    def on_connected():
        connected.append(True)

    with pytest.raises(OSError, match="simulated connection loss"):
        asyncio.run(connect_and_record(recorder, on_connected=on_connected))

    assert recorder.records == [("marker", None)]
    assert connected == [True]
    assert len(fake_websocket.sent) == 2
