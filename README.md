# Mini Exchange

A Python-based cryptocurrency limit order book and market-making backtester, built from scratch using real BTC-USD market data.

The project aims to understand how exchanges process orders, how market makers provide liquidity, and how algorithmic trading strategies perform under realistic market conditions.

## Project Goals

- Collect real-time BTC-USD Level 2 market data.
- Build a limit order book with price-time priority.
- Replay historical market data.
- Implement an order-matching engine.
- Develop and backtest market-making strategies.
- Analyze trading performance, risk, and adverse selection.
- Optimize performance and document the results.

## Tech Stack

- **Python 3.11**
- `websockets` — real-time market data
- `asyncio` — asynchronous data collection
- `gzip` and `json` — market data storage
- `pytest` — testing (planned)
- Git and GitHub — version control

## Project Progress

### Day 1 — Market Data Connection

- Set up the Python development environment and virtual environment.
- Connected to the Coinbase Advanced Trade WebSocket.
- Subscribed to the BTC-USD Level 2 market data channel.
- Received live order-book updates.

### Day 2 — Persistent Market Data Recorder

- Implemented a recorder that saves raw WebSocket messages.
- Added local timestamps to recorded messages.
- Implemented hourly gzip-compressed JSONL files.
- Added automatic reconnection with exponential backoff.
- Added logging for connection failures and sequence gaps.
- Tested reconnection by interrupting the internet connection.
- Verified that recording resumed after reconnection.

### Day 3 — Limit Order Book Concepts

Studied and manually simulated:

- Bids and asks.
- Best bid and best ask.
- Bid-ask spread and mid-price.
- Market orders and limit orders.
- Price-time priority.
- Partial fills.
- Cash balance, inventory, realized P&L, and unrealized P&L.

### Day 4 — Basic Limit Order Book

Implemented the initial order-book data structures in `src/orderbook.py`.

- Created an `Order` dataclass.
- Created `PriceLevel` to store orders at individual price levels.
- Used Python `deque` to preserve FIFO order.
- Created separate bid and ask dictionaries.
- Implemented adding limit orders.
- Implemented best bid and best ask retrieval.
- Implemented spread calculation.
- Verified FIFO ordering with test commands.

**Current limitation:** Order matching, cancellations, and trade execution have not yet been implemented.

## Project Structure

```text
mini-exchange/
│
├── src/
│   ├── market_data.py
│   ├── recorder.py
│   └── orderbook.py
│
├── data/
│   └── raw/
│
├── logs/
│
├── requirements.txt
├── README.md
└── .gitignore
```

Raw market data and logs are excluded from Git using `.gitignore`.

## Upcoming Work

| Day | Objective |
|---|---|
| Day 5 | Matching engine and partial fills |
| Day 6 | Order cancellation and book invariants |
| Day 7 | Testing and performance checks |
| Day 8–14 | Market data replay and calibration |
| Day 15–21 | Market-making strategy and backtesting |
| Day 22–30 | Analysis, optimization, visualization, and final release |

## Data Source

Market data is collected from the public Coinbase Advanced Trade WebSocket:

`wss://advanced-trade-ws.coinbase.com`

Trading pair: `BTC-USD`

## Disclaimer

This is an educational and research project. It is not intended to execute real trades or provide financial advice.