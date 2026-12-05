# Mini Exchange

A limit order book exchange and market-making backtesting project built from scratch in Python.

## Project Goals

- Record real-time BTC-USD market data.
- Build a limit order book and matching engine.
- Replay historical market data.
- Implement and backtest market-making strategies.
- Analyze strategy performance and optimize execution.

## Technology Stack

- Python 3.11
- WebSockets
- Coinbase Advanced Trade API
- Git and GitHub
- Pytest (planned)

## Development Progress

### Day 1 — Environment Setup and Live Market Data

- Set up Python virtual environment.
- Configured project structure and GitHub repository.
- Connected to Coinbase Advanced Trade WebSocket.
- Subscribed to BTC-USD Level 2 market data.
- Successfully received live order book messages.

### Day 2 — Persistent Market Data Recorder

- Implemented an hourly rotating gzip recorder.
- Stored raw WebSocket messages with local timestamps.
- Added automatic reconnection with exponential backoff.
- Added logging for connection failures and sequence gaps.
- Subscribed to Level 2 and heartbeat channels.
- Verified recording through file growth.
- Tested reconnection by interrupting Wi-Fi.
- Added `.gitignore` rules to exclude raw data, logs and virtual environments.

**Status:** Completed.

## Project Structure

```text
mini-exchange/
├── src/
│   ├── market_data.py
│   └── recorder.py
├── data/
│   └── raw/
├── logs/
├── .venv/
├── requirements.txt
├── .gitignore
└── README.md
```

## Upcoming Work

- Day 3: Limit order book fundamentals.
- Day 4: Implement order book data structures.
- Day 5: Matching engine and trade execution.
- Day 6: Order cancellation and invariants.