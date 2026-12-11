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

        self.previous_sequence = current_sequence
        return gap


async def connect_and_record(recorder, on_first_market_data=None):
    """Connect once, subscribe, and record until the connection ends.

    The callback is invoked once, after the first actual l2_data message
    is received and recorded. A successful socket connection, heartbeat,
    subscription acknowledgement, or market-trade message does not count
    as receiving Level 2 market data.
    """
    async with websockets.connect(
        WS_URL,
        max_size=10 * 1024 * 1024,
    ) as websocket:
        logger.info("Connected to Coinbase Advanced Trade")
        print("Connected to Coinbase Advanced Trade!")

        # A new connection starts a new market-data session.
        recorder.write_connection_started()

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
        print("Subscribed to BTC-USD Level 2, heartbeats, and market trades.")
        print("Recording market data. Press Ctrl+C to stop.\n")

        sequence_detector = SequenceGapDetector()
        received_first_market_data = False

        while True:
            raw_message = await websocket.recv()
            recorder.write(raw_message)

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

            # Only actual Level 2 market data resets reconnect backoff.
            # Heartbeats, trades, and subscription acknowledgements do not.
            if (
                not received_first_market_data
                and message.get("channel") == "l2_data"
            ):
                received_first_market_data = True

                logger.info("Received first BTC-USD Level 2 market-data message")

                if on_first_market_data is not None:
                    on_first_market_data()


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