import asyncio
import json
import logging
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

        # Always update, including the first observed sequence.
        self.previous_sequence = current_sequence
        return gap


async def connect_and_record(recorder, on_connected=None):
    """Connect once, subscribe, and record until the connection ends."""
    async with websockets.connect(
        WS_URL,
        max_size=10 * 1024 * 1024,
    ) as websocket:
        logger.info("Connected to Coinbase Advanced Trade")
        print("Connected to Coinbase Advanced Trade!")

        # A new connection starts a new market-data session. The replay
        # engine must wait for the subsequent fresh snapshot to resynchronize.
        recorder.write_connection_started()

        if on_connected is not None:
            on_connected()

        level2_subscription = {
            "type": "subscribe",
            "product_ids": ["BTC-USD"],
            "channel": "level2",
        }
        await websocket.send(json.dumps(level2_subscription))

        heartbeat_subscription = {
            "type": "subscribe",
            "product_ids": ["BTC-USD"],
            "channel": "heartbeats",
        }
        await websocket.send(json.dumps(heartbeat_subscription))

        logger.info("Subscribed to BTC-USD Level 2 and heartbeats")
        print("Subscribed to BTC-USD Level 2 and heartbeats.")
        print("Recording market data. Press Ctrl+C to stop.\\n")

        sequence_detector = SequenceGapDetector()

        while True:
            raw_message = await websocket.recv()
            recorder.write(raw_message)

            message = json.loads(raw_message)
            gap = sequence_detector.observe(message)

            if gap is not None:
                previous, current = gap
                logger.warning(
                    "Sequence gap detected: %s -> %s",
                    previous,
                    current,
                )
                print(
                    f"WARNING: Sequence gap detected: "
                    f"{previous} -> {current}"
                )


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
                    on_connected=reset_reconnect_delay,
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
        print("\\nRecorder closed.")


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\\nDisconnected by user.")
