# Mini Exchange

A Python-based cryptocurrency exchange simulator and algorithmic market-making research project, built from scratch using real-time market data.

The project aims to develop a realistic limit order book, matching engine, market replay system, and algorithmic trading backtester. The architecture is being designed with a potential future extension to live trading.

## Project Objectives

1. Collect and store real-time cryptocurrency market data.
2. Build a limit order book and matching engine.
3. Replay historical market data.
4. Develop realistic order execution simulation.
5. Implement and evaluate algorithmic market-making strategies.
6. Analyze profitability, inventory risk, execution quality, and adverse selection.
7. Optimize performance and prepare the architecture for a possible live-trading extension.

## Technology Stack

- **Language:** Python 3.11
- **Market data:** Coinbase Advanced Trade WebSocket API
- **Networking:** WebSockets and asyncio
- **Data storage:** JSON Lines and gzip
- **Testing:** pytest
- **Version control:** Git and GitHub

## Project Structure

```text
mini-exchange/
│
├── src/
│   ├── market_data.py
│   ├── recorder.py
│   ├── orderbook.py
│   └── trade.py
│
├── tests/
│   └── test_orderbook.py
│
├── data/
│   └── raw/
│
├── logs/
│
├── .venv/
├── .gitignore
├── requirements.txt
└── README.md
```

## Development Progress

### Day 1 — Real-Time Market Data

Established a WebSocket connection to Coinbase Advanced Trade.

Implemented:
- Connection to the Coinbase Advanced Trade public WebSocket.
- BTC-USD Level 2 market data subscription.
- Heartbeat subscription.
- Receiving live order book updates.
- Handling large initial order book snapshots.

### Day 2 — Persistent Market Data Recorder

Implemented a persistent market data recorder.

Features:
- Recording raw WebSocket messages.
- Storing local reception timestamps.
- Writing data in JSON Lines format.
- Compressing recordings using gzip.
- Automatic hourly file rotation.
- Automatic reconnection after connection failures.
- Exponential reconnection backoff.
- Logging connection failures and sequence gaps.

Raw market data is stored locally and excluded from Git.

### Day 3 — Exchange and Market Microstructure Fundamentals

Studied the fundamentals required to build an exchange simulator.

Topics covered:
- Bids and asks.
- Bid-ask spread.
- Mid-price.
- Market and limit orders.
- Price-time priority.
- Partial order fills.
- Cash balance and inventory.
- Realized and unrealized P&L.

### Day 4 — Basic Limit Order Book

Implemented the initial limit order book.

Features:
- Order and price-level data structures.
- FIFO queues using Python deque.
- Separate bid and ask sides.
- Adding limit orders.
- Identifying the best bid and best ask.
- Calculating the bid-ask spread.

### Day 5 — Matching Engine

Implemented the initial simulated matching engine.

Features:
- Limit buy and sell order matching.
- Market buy and sell order execution.
- Price-time priority (FIFO).
- Partial order fills.
- Trade record generation.
- Cancellation of unfilled market order quantities.
- Basic order validation.

Trade records contain:
- Execution price.
- Executed quantity.
- Buyer order ID.
- Seller order ID.
- UTC execution timestamp.

**Testing:** 8 automated tests currently passing using pytest.

The tests cover:
- Limit buy partial fills.
- Market buy execution and cancellation.
- Market sell execution.
- FIFO priority at the same price.
- Limit sell partial fills.
- Rejection of negative quantities.
- Rejection of zero quantities.
- Rejection of invalid order sides.

## Market Data Source

The project currently uses the Coinbase Advanced Trade public WebSocket API.

Product: BTC-USD

Channels:
- Level 2
- Heartbeats

The Level 2 feed provides aggregated quantities at each price level rather than individual order IDs. Consequently, the current market data does not expose the complete individual-order queue position.

## Upcoming Development

### Week 2 — Market Replay and Calibration
- Parse recorded market data.
- Reconstruct the exchange order book.
- Handle snapshots and incremental updates.
- Detect sequence gaps and resynchronize.
- Build a historical replay engine.
- Calculate market statistics.
- Estimate order arrival intensity.

### Week 3 — Strategy and Backtesting
- Develop the backtesting framework.
- Implement portfolio and inventory tracking.
- Model simulated execution.
- Incorporate latency, fees, queue position, and slippage.
- Implement the Avellaneda-Stoikov market-making strategy.
- Evaluate strategy performance.

### Week 4 — Analysis and Optimization
- Analyze adverse selection.
- Perform sensitivity analysis.
- Optimize performance-critical components.
- Build visualizations and performance reports.
- Improve documentation and testing.
- Prepare the initial project release.

## Future Live-Trading Extension

The initial 30-day development period focuses on market data collection, exchange simulation, and historical backtesting.

The longer-term objective is to explore real-money trading after the simulator has been sufficiently tested.

Potential future additions include:
- Exchange API integration.
- Paper trading.
- Live order execution.
- Position and exposure limits.
- Maximum loss controls.
- Emergency shutdown mechanisms.
- Monitoring and execution reliability.
- Secure API credential management.

The strategy, portfolio, risk management, and execution components will be kept modular to support this potential extension.

## Disclaimer

This is an educational and research project focused on developing and testing algorithmic trading systems. The initial implementation uses real market data and simulated execution. Live trading may be explored as a future extension after adequate testing and risk controls.