
import asyncio
import json
from datetime import datetime, timezone

import pytest

from src.market_data import (
    RecorderQueueFull,
    RecorderWriterError,
    SequenceGapDetector,
    connect_and_record,
    enqueue_record,
    writer_loop,
)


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

    assert detector.observe({
        "channel": "l2_data",
        "sequence_num": 100,
    }) is None

    assert detector.observe({
        "channel": "heartbeats",
        "sequence_num": 101,
    }) is None

    assert detector.observe({
        "channel": "l2_data",
        "sequence_num": 102,
    }) is None

    assert detector.previous_sequence == 102


class FakeRecorder:
    def __init__(self):
        self.records = []

    def write_connection_started(self, received_at=None):
        self.records.append(("marker", received_at))

    def write(self, raw_message, received_at=None):
        self.records.append(
            ("message", raw_message, received_at)
        )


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


class BlockingFakeWebSocket(FakeWebSocket):
    """Fake WebSocket that never produces a received message."""

    async def recv(self):
        await asyncio.Event().wait()


def install_fake_websocket(monkeypatch, fake_websocket):
    monkeypatch.setattr(
        "src.market_data.websockets.connect",
        lambda *args, **kwargs: fake_websocket,
    )


def fixed_clock():
    return datetime(
        2026, 12, 14, 12, 0, tzinfo=timezone.utc
    )


def test_connection_without_market_data_does_not_call_callback(monkeypatch):
    fake_websocket = FakeWebSocket()
    install_fake_websocket(monkeypatch, fake_websocket)

    recorder = FakeRecorder()
    market_data_received = []

    with pytest.raises(OSError, match="simulated connection loss"):
        asyncio.run(
            connect_and_record(
                recorder,
                on_first_market_data=lambda: market_data_received.append(True),
                received_at_clock=fixed_clock,
            )
        )

    assert len(recorder.records) == 1
    assert recorder.records[0][0] == "marker"
    assert market_data_received == []
    assert len(fake_websocket.sent) == 3


def test_subscribes_to_level2_heartbeats_and_market_trades(monkeypatch):
    fake_websocket = FakeWebSocket()
    install_fake_websocket(monkeypatch, fake_websocket)

    recorder = FakeRecorder()

    with pytest.raises(OSError, match="simulated connection loss"):
        asyncio.run(
            connect_and_record(
                recorder,
                received_at_clock=fixed_clock,
            )
        )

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
    install_fake_websocket(monkeypatch, fake_websocket)

    recorder = FakeRecorder()
    market_data_received = []

    with pytest.raises(OSError, match="simulated connection loss"):
        asyncio.run(
            connect_and_record(
                recorder,
                on_first_market_data=lambda: market_data_received.append(True),
                received_at_clock=fixed_clock,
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
    install_fake_websocket(monkeypatch, fake_websocket)

    recorder = FakeRecorder()
    market_data_received = []

    with pytest.raises(OSError, match="simulated connection loss"):
        asyncio.run(
            connect_and_record(
                recorder,
                on_first_market_data=lambda: market_data_received.append(True),
                received_at_clock=fixed_clock,
            )
        )

    assert market_data_received == []
    assert len(recorder.records) == 2


def test_first_l2_message_calls_callback_once_after_write(monkeypatch):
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
    install_fake_websocket(monkeypatch, fake_websocket)

    recorder = FakeRecorder()
    callback_record_counts = []

    def on_first_market_data():
        callback_record_counts.append(len(recorder.records))

    with pytest.raises(OSError, match="simulated connection loss"):
        asyncio.run(
            connect_and_record(
                recorder,
                on_first_market_data=on_first_market_data,
                received_at_clock=fixed_clock,
            )
        )

    assert len(recorder.records) == 4
    assert callback_record_counts == [3]


def test_writer_failure_is_detected_while_websocket_recv_is_blocked(
    monkeypatch,
):
    class BrokenRecorder:
        def write(self, raw_message, received_at=None):
            raise OSError("simulated disk failure")

        def write_connection_started(self, received_at=None):
            raise OSError("simulated disk failure")

    fake_websocket = BlockingFakeWebSocket()
    install_fake_websocket(monkeypatch, fake_websocket)

    async def run_test():
        with pytest.raises(
            RecorderWriterError,
            match="background recording worker failed",
        ):
            await asyncio.wait_for(
                connect_and_record(
                    BrokenRecorder(),
                    received_at_clock=fixed_clock,
                ),
                timeout=1.0,
            )

    asyncio.run(run_test())


def test_queue_overflow_raises_instead_of_dropping_record():
    async def run_test():
        queue = asyncio.Queue(maxsize=1)

        enqueue_record(
            queue,
            ("market_data", "first", fixed_clock()),
        )

        with pytest.raises(RecorderQueueFull, match="queue is full"):
            enqueue_record(
                queue,
                ("market_data", "second", fixed_clock()),
            )

        assert queue.qsize() == 1

    asyncio.run(run_test())


def test_writer_processes_records_in_order():
    async def run_test():
        queue = asyncio.Queue()
        recorder = FakeRecorder()

        timestamp_one = fixed_clock()
        timestamp_two = datetime(
            2026, 12, 14, 12, 0, 1, tzinfo=timezone.utc
        )

        queue.put_nowait(
            ("market_data", "first", timestamp_one)
        )
        queue.put_nowait(
            ("market_data", "second", timestamp_two)
        )

        from src.market_data import _STOP_WRITER

        queue.put_nowait(_STOP_WRITER)

        await writer_loop(queue, recorder)

        assert recorder.records == [
            ("message", "first", timestamp_one),
            ("message", "second", timestamp_two),
        ]
        assert queue.empty()

    asyncio.run(run_test())


def test_writer_failure_is_reported():
    class BrokenRecorder:
        def write(self, raw_message, received_at=None):
            raise OSError("simulated disk failure")

        def write_connection_started(self, received_at=None):
            raise OSError("simulated disk failure")

    async def run_test():
        queue = asyncio.Queue()
        queue.put_nowait(
            ("market_data", "message", fixed_clock())
        )

        with pytest.raises(
            RecorderWriterError,
            match="background recording worker failed",
        ):
            await writer_loop(queue, BrokenRecorder())

    asyncio.run(run_test())


def test_stop_writer_drains_queue_before_shutdown():
    from src.market_data import stop_writer

    async def run_test():
        queue = asyncio.Queue()
        recorder = FakeRecorder()

        timestamp = fixed_clock()

        queue.put_nowait(
            ("market_data", "first", timestamp)
        )
        queue.put_nowait(
            ("market_data", "second", timestamp)
        )

        writer_task = asyncio.create_task(
            writer_loop(queue, recorder)
        )

        await stop_writer(queue, writer_task)

        assert writer_task.done()
        assert queue.empty()
        assert recorder.records == [
            ("message", "first", timestamp),
            ("message", "second", timestamp),
        ]

    asyncio.run(run_test())
