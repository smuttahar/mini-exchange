
import asyncio
import json
import websockets

# Coinbase Advanced Trade WebSocket
WS_URL = "wss://advanced-trade-ws.coinbase.com"


async def main():

    async with websockets.connect(
    WS_URL,
    max_size=10 * 1024 * 1024
) as websocket:

        print("Connected to Coinbase Advanced Trade!")

        # Subscribe to BTC-USD Level 2
        subscribe_message = {
            "type": "subscribe",
            "product_ids": ["BTC-USD"],
            "channel": "level2"
        }

        await websocket.send(json.dumps(subscribe_message))

        print("Subscribed to BTC-USD Level 2!")
        print("Waiting for market data...\n")

        while True:

            message = await websocket.recv()

            data = json.loads(message)

            print(json.dumps(data))


if __name__ == "__main__":

    try:
        asyncio.run(main())

    except KeyboardInterrupt:
        print("\nWebSocket disconnected.")
