import asyncio
import json
import logging
import time
from datetime import datetime
from pathlib import Path

import websockets

from src.recorder import HourlyRecorder


Path("logs").mkdir(parents=True, exist_ok=True)

logging.basicConfig(
    filename="logs/recorder.log",
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
)

logger = logging.getLogger(__name__)

WS_URL = "wss://advanced-trade-ws.coinbase.com"
MAX_RECONNECT_DELAY = 60
RECORD_QUEUE_MAXSIZE = 10_000

METRICS_LOG_INTERVAL = 1_000
EVENT_LOOP_LAG_CHECK_INTERVAL = 1.0

_STOP_WRITER = object()


class RecorderQueueFull(RuntimeError):
    """Raised when the recording queue cannot accept another message."""


class RecorderWriterError(RuntimeError):
    """Raised when the background recording worker fails."""


class SequenceGapDetector:
    """Detect forward gaps in sequence numbers observed on one connection."""

    def __init__(self):
        self.previous_sequence = None

    def observe(self, message):
        current_sequence = message.get("sequence_num")

        if current_sequence is None:
            return None

        if not isinstance(current_sequence, int):
            raise ValueError("sequence_num must be an integer")

        gap = None

        if self.previous_sequence is not None:
            if current_sequence > self.previous_sequence + 1:
                gap = (self.previous_sequence, current_sequence)

        self.previous_sequence = current_sequence
        return gap


def enqueue_record(queue, record):
    """Add a record without waiting or silently dropping it."""
    try:
        queue.put_nowait(record)
    except asyncio.QueueFull as error:
        raise RecorderQueueFull(
            f"Recording queue is full "
            f"(maximum size: {queue.maxsize}). "
            "Stopping to avoid silently losing market data."
        ) from error


async def writer_loop(queue, recorder, stats=None):
    """Write queued records sequentially, outside the event-loop thread."""
    if stats is None:
        stats = {}

    try:
        while True:
            record = await queue.get()

            try:
                if record is _STOP_WRITER:
                    return

                record_type, raw_message, received_at = record

                write_started = time.perf_counter()

                if record_type == "connection_started":
                    await asyncio.to_thread(
                        recorder.write_connection_started,
                        received_at=received_at,
                    )
                elif record_type == "market_data":
                    await asyncio.to_thread(
                        recorder.write,
                        raw_message,
                        received_at=received_at,
                    )
                else:
                    raise ValueError(
                        f"Unknown queued record type: {record_type}"
                    )

                write_duration = time.perf_counter() - write_started

                stats["messages_written"] = (
                    stats.get("messages_written", 0) + 1
                )
                stats["max_write_seconds"] = max(
                    stats.get("max_write_seconds", 0.0),
                    write_duration,
                )

            finally:
                queue.task_done()

    except Exception as error:
        raise RecorderWriterError(
            "The background recording worker failed."
        ) from error


async def wait_until_written(queue, writer_task):
    """Wait for queued records, while detecting writer failure."""
    join_task = asyncio.create_task(queue.join())

    try:
        done, _ = await asyncio.wait(
            {join_task, writer_task},
            return_when=asyncio.FIRST_COMPLETED,
        )

        if writer_task in done:
            await writer_task

        await join_task

    finally:
        if not join_task.done():
            join_task.cancel()
            await asyncio.gather(
                join_task,
                return_exceptions=True,
            )


async def stop_writer(queue, writer_task):
    """Stop the writer after all earlier records have been processed."""
    if writer_task.done():
        await writer_task
        return

    stop_task = asyncio.create_task(
        queue.put(_STOP_WRITER)
    )

    try:
        done, _ = await asyncio.wait(
            {stop_task, writer_task},
            return_when=asyncio.FIRST_COMPLETED,
        )

        if writer_task in done:
            if not stop_task.done():
                stop_task.cancel()
                await asyncio.gather(
                    stop_task,
                    return_exceptions=True,
                )

            await writer_task

        await stop_task
        await writer_task

    finally:
        if not stop_task.done():
            stop_task.cancel()
            await asyncio.gather(
                stop_task,
                return_exceptions=True,
            )


async def event_loop_lag_monitor(
    stats,
    interval=EVENT_LOOP_LAG_CHECK_INTERVAL,
):
    """Measure delays in the event loop's execution of a periodic task.

    This measures event-loop scheduling delay, not network latency.
    """
    if interval <= 0:
        raise ValueError("event-loop lag interval must be positive")

    loop = asyncio.get_running_loop()
    deadline = loop.time() + interval

    while True:
        await asyncio.sleep(max(0.0, deadline - loop.time()))

        now = loop.time()
        lag = max(0.0, now - deadline)

        stats["event_loop_lag_samples"] = (
            stats.get("event_loop_lag_samples", 0) + 1
        )
        stats["max_event_loop_lag_seconds"] = max(
            stats.get("max_event_loop_lag_seconds", 0.0),
            lag,
        )

        # Avoid a burst of catch-up iterations after a long event-loop stall.
        deadline += interval
        if deadline <= now:
            deadline = now + interval


def log_metrics(stats, queue):
    """Log the current receiver, event-loop, and writer measurements."""
    logger.info(
        "Recorder metrics: received=%s, written=%s, "
        "queue_size=%s, queue_high_water=%s, "
        "max_receive_interval=%.6fs, "
        "max_receive_wait=%.6fs, "
        "max_processing_duration=%.6fs, "
        "max_event_loop_lag=%.6fs, "
        "event_loop_lag_samples=%s, "
        "max_write_duration=%.6fs",
        stats.get("messages_received", 0),
        stats.get("messages_written", 0),
        queue.qsize(),
        stats.get("queue_high_water", 0),
        stats.get("max_receive_interval", 0.0),
        stats.get("max_receive_wait_seconds", 0.0),
        stats.get("max_processing_seconds", 0.0),
        stats.get("max_event_loop_lag_seconds", 0.0),
        stats.get("event_loop_lag_samples", 0),
        stats.get("max_write_seconds", 0.0),
    )


async def connect_and_record(
    recorder,
    on_first_market_data=None,
    queue_maxsize=RECORD_QUEUE_MAXSIZE,
    received_at_clock=None,
):
    """Connect, receive messages, and record them through a background writer.

    The receiver captures timestamps immediately after recv() completes.
    The writer processes queued records in order, outside the event loop.

    Queue overflow and writer failures stop recording explicitly.
    """
    if queue_maxsize <= 0:
        raise ValueError("queue_maxsize must be positive")

    clock = received_at_clock or (
        lambda: datetime.now().astimezone()
    )

    async with websockets.connect(
        WS_URL,
        max_size=10 * 1024 * 1024,
    ) as websocket:
        logger.info("Connected to Coinbase Advanced Trade")
        print("Connected to Coinbase Advanced Trade!")

        queue = asyncio.Queue(maxsize=queue_maxsize)

        stats = {
            "messages_received": 0,
            "messages_written": 0,
            "queue_high_water": 0,
            "max_receive_interval": 0.0,
            "max_receive_wait_seconds": 0.0,
            "max_processing_seconds": 0.0,
            "max_event_loop_lag_seconds": 0.0,
            "event_loop_lag_samples": 0,
            "max_write_seconds": 0.0,
        }

        writer_task = asyncio.create_task(
            writer_loop(queue, recorder, stats)
        )
        lag_monitor_task = None

        receive_task = None

        try:
            lag_monitor_task = asyncio.create_task(
                event_loop_lag_monitor(stats)
            )

            connection_time = clock()

            enqueue_record(
                queue,
                ("connection_started", None, connection_time),
            )

            subscriptions = [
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

            for subscription in subscriptions:
                await websocket.send(json.dumps(subscription))

            logger.info(
                "Subscribed to BTC-USD Level 2, heartbeats, and market trades"
            )

            print(
                "Subscribed to BTC-USD Level 2, heartbeats, "
                "and market trades."
            )
            print("Recording market data. Press Ctrl+C to stop.\n")

            sequence_detector = SequenceGapDetector()
            received_first_market_data = False
            previous_receive_monotonic = None
            previous_message_completed_monotonic = None

            while True:
                # Time spent here since the previous message completed
                # includes parsing, queueing, metrics, and any first-L2
                # write wait performed during the previous iteration.
                receive_started_monotonic = time.monotonic()

                if previous_message_completed_monotonic is not None:
                    processing_duration = (
                        receive_started_monotonic
                        - previous_message_completed_monotonic
                    )
                    stats["max_processing_seconds"] = max(
                        stats["max_processing_seconds"],
                        processing_duration,
                    )

                # Measure the full wait for this recv() operation.
                receive_task = asyncio.create_task(websocket.recv())

                done, _ = await asyncio.wait(
                    {receive_task, writer_task},
                    return_when=asyncio.FIRST_COMPLETED,
                )

                # A writer failure takes priority, even if recv()
                # completed at approximately the same time.
                if writer_task in done:
                    if not receive_task.done():
                        receive_task.cancel()
                        await asyncio.gather(
                            receive_task,
                            return_exceptions=True,
                        )

                    receive_task = None

                    await writer_task

                    raise RecorderWriterError(
                        "The recording writer stopped unexpectedly."
                    )

                raw_message = await receive_task
                receive_task = None

                receive_completed_monotonic = time.monotonic()
                receive_wait_duration = (
                    receive_completed_monotonic
                    - receive_started_monotonic
                )
                stats["max_receive_wait_seconds"] = max(
                    stats["max_receive_wait_seconds"],
                    receive_wait_duration,
                )

                # Capture wall-clock receipt time immediately after recv().
                received_at = clock()

                if previous_receive_monotonic is not None:
                    receive_interval = (
                        receive_completed_monotonic
                        - previous_receive_monotonic
                    )

                    stats["max_receive_interval"] = max(
                        stats["max_receive_interval"],
                        receive_interval,
                    )

                previous_receive_monotonic = (
                    receive_completed_monotonic
                )
                previous_message_completed_monotonic = (
                    receive_completed_monotonic
                )

                enqueue_record(
                    queue,
                    ("market_data", raw_message, received_at),
                )

                stats["messages_received"] += 1

                stats["queue_high_water"] = max(
                    stats["queue_high_water"],
                    queue.qsize(),
                )

                if (
                    stats["messages_received"] % METRICS_LOG_INTERVAL
                    == 0
                ):
                    log_metrics(stats, queue)

                message = json.loads(raw_message)
                gap = sequence_detector.observe(message)

                if gap is not None:
                    previous, current = gap
                    channel = message.get("channel", "unknown")

                    logger.warning(
                        "Sequence gap detected on channel %s: %s -> %s",
                        channel,
                        previous,
                        current,
                    )

                    print(
                        f"WARNING: Sequence gap on {channel}: "
                        f"{previous} -> {current}"
                    )

                if (
                    not received_first_market_data
                    and message.get("channel") == "l2_data"
                ):
                    received_first_market_data = True

                    await wait_until_written(queue, writer_task)

                    logger.info(
                        "Received first BTC-USD Level 2 market-data message"
                    )

                    if on_first_market_data is not None:
                        on_first_market_data()

        finally:
            # Stop the diagnostic task without affecting the recorder writer.
            if lag_monitor_task is not None:
                lag_monitor_task.cancel()
                await asyncio.gather(
                    lag_monitor_task,
                    return_exceptions=True,
                )

            # Cancel any outstanding WebSocket receive operation.
            if receive_task is not None and not receive_task.done():
                receive_task.cancel()

                await asyncio.gather(
                    receive_task,
                    return_exceptions=True,
                )

            try:
                await stop_writer(queue, writer_task)
            finally:
                log_metrics(stats, queue)


async def main():
    recorder = HourlyRecorder()
    reconnect_delay = 1

    def reset_reconnect_delay():
        nonlocal reconnect_delay
        reconnect_delay = 1

    try:
        while True:
            try:
                await connect_and_record(
                    recorder,
                    on_first_market_data=reset_reconnect_delay,
                )

            except (
                websockets.exceptions.WebSocketException,
                OSError,
                asyncio.TimeoutError,
            ) as error:
                logger.warning(
                    "WebSocket connection failed or closed: %s",
                    error,
                )

                print(f"Connection lost: {error}")

                logger.info(
                    "Reconnecting in %s seconds...",
                    reconnect_delay,
                )

                print(f"Reconnecting in {reconnect_delay} seconds...")

                await asyncio.sleep(reconnect_delay)

                reconnect_delay = min(
                    reconnect_delay * 2,
                    MAX_RECONNECT_DELAY,
                )

    finally:
        recorder.close()
        logger.info("Recorder stopped")
        print("\nRecorder closed.")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\nDisconnected by user.")
