
import asyncio
import json
import websockets
import logging
from pathlib import Path

from recorder import HourlyRecorder

# Create logs directory
Path("logs").mkdir(parents=True, exist_ok=True)

# Configure logging
logging.basicConfig(
    filename="logs/recorder.log",
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s"
)

logger = logging.getLogger(__name__)

WS_URL = "wss://advanced-trade-ws.coinbase.com"


async def connect_and_record(recorder):

    async with websockets.connect(
        WS_URL,
        max_size=10 * 1024 * 1024
    ) as websocket:

        logger.info("Connected to Coinbase Advanced Trade")
        print("Connected to Coinbase Advanced Trade!")

        # Subscribe to Level 2
        subscribe_message = {
            "type": "subscribe",
            "product_ids": ["BTC-USD"],
            "channel": "level2"
        }

        await websocket.send(json.dumps(subscribe_message))

        # Subscribe to heartbeats
        heartbeat_message = {
            "type": "subscribe",
            "product_ids": ["BTC-USD"],
            "channel": "heartbeats"
        }

        await websocket.send(json.dumps(heartbeat_message))

        logger.info("Subscribed to BTC-USD Level 2 and heartbeats")
        print("Subscribed to BTC-USD Level 2 and heartbeats!")
        print("Recording market data...\n")

        previous_sequence = None

        # Receive messages while connection is active
        while True:

            raw_message = await websocket.recv()

            print("RECEIVED:", raw_message[:500])

            # Save the original message
            recorder.write(raw_message)

            # Parse message
            message = json.loads(raw_message)

            # Check sequence numbers only for Level 2
            # Check sequence numbers across all messages
            current_sequence = message.get("sequence_num")

            if current_sequence is not None:

                if previous_sequence is not None:

                    if current_sequence > previous_sequence + 1:

                        logger.warning(
                            f"Sequence gap detected: "
                            f"{previous_sequence} -> {current_sequence}"
                        )

                        print(
                            f"WARNING: Sequence gap detected: "
                            f"{previous_sequence} -> {current_sequence}"
                        )

                    previous_sequence = current_sequence


async def main():

    recorder = HourlyRecorder()
    reconnect_delay = 1

    try:

        while True:

            try:
                await connect_and_record(recorder)

                # Reset delay after a successful connection ends normally
                reconnect_delay = 1

            except Exception as e:

                logger.error(f"Connection lost or failed: {e}")
                print(f"Connection lost: {e}")

                logger.info(
                    f"Reconnecting in {reconnect_delay} seconds..."
                )

                print(f"Reconnecting in {reconnect_delay} seconds...")

                await asyncio.sleep(reconnect_delay)

                reconnect_delay = min(reconnect_delay * 2, 60)

    finally:

        recorder.close()

        logger.info("Recorder stopped")
        print("\nRecorder closed.")


if __name__ == "__main__":

    try:
        asyncio.run(main())

    except KeyboardInterrupt:
        print("\nDisconnected by user.")
