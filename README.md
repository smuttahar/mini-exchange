# Mini Exchange

A Python-based cryptocurrency exchange simulator and algorithmic market-making research project.

The project is being developed in stages, beginning with real-time market-data collection, order-book construction, and matching-engine simulation, followed by historical replay, strategy development, and backtesting.

The long-term objective is to build a reliable architecture that can eventually support live trading. The initial 30-day development phase focuses on simulation and research, not real-money order execution.

---

## Project Goals

- Collect real-time cryptocurrency market data.
- Record and replay Level 2 order-book events.
- Build an exchange-style limit order book.
- Implement price-time priority and order matching.
- Simulate order execution and portfolio accounting.
- Develop and evaluate algorithmic market-making strategies.
- Measure profitability, risk, and execution quality.
- Design the architecture with a future live-trading extension in mind.

## Current Status

**Week 1 — Core implementation and hardening**

| Component | Status |
|---|---|
| Coinbase Advanced Trade WebSocket connection | Complete |
| Level 2 market-data subscription | Complete |
| Persistent compressed market-data recorder | Complete |
| Automatic reconnection with exponential backoff | Complete |
| Sequence-gap detection | Implemented; validation pending |
| Basic limit order book | Complete |
| Price-time priority matching | Complete |
| Partial fills and market orders | Complete |
| Order cancellation | Complete |
| Order-book invariants | Complete |
| Integer-based price and quantity representation | Complete |
| Configurable instrument increments | Complete |
| Recorder and order-book tests | Complete |
| 100,000-operation stress test | Complete |
| Matching correctness regression tests | Complete |
| Immutable and hashable instrument configuration | Complete |
| Continuous historical data collection | Pending |

The current automated test suite contains **42 passing tests**.

The matching engine and recorder have undergone an initial hardening pass. Continuous market-data collection and sequence-gap investigation remain outstanding before Week 1 is fully closed.

The project has not yet implemented historical replay, a backtesting engine, or a market-making strategy.

---

## Technology Stack

- Python 3.11
- WebSockets
- Decimal arithmetic and integer-based internal accounting
- pytest
- Git and GitHub
- gzip-compressed JSONL market-data storage

## Repository Structure

```text
mini-exchange/
│
├── src/
│   ├── __init__.py
│   ├── market_data.py
│   ├── recorder.py
│   ├── orderbook.py
│   └── trade.py
│
├── tests/
│   ├── test_market_data.py
│   ├── test_recorder.py
│   ├── test_orderbook.py
│   └── test_orderbook_stress.py
│
├── data/
│   └── raw/
│
├── logs/
│
├── requirements.txt
├── .gitignore
└── README.md
```

### Main Modules

**`market_data.py`**

Connects to Coinbase Advanced Trade's public WebSocket API, subscribes to BTC-USD Level 2 market data and heartbeats, records incoming messages, and monitors sequence numbers.

Reconnect backoff is reset only after the first actual Level 2 market-data message, rather than immediately after a successful socket connection.

**`recorder.py`**

Provides persistent market-data recording using gzip-compressed JSONL files. Supports hourly file rotation, timestamps, connection markers, and periodic flushing.

**`orderbook.py`**

Implements the simulated limit order book, price levels, order validation, matching, partial fills, market orders, cancellation, and invariant checks.

**`trade.py`**

Defines immutable trade records containing execution price, quantity, order IDs, timestamp, and aggressor side.

---

## Market Data

The project currently uses Coinbase Advanced Trade's public WebSocket endpoint:

```text
wss://advanced-trade-ws.coinbase.com
```

The market-data subscription uses:

```json
{
    "type": "subscribe",
    "product_ids": ["BTC-USD"],
    "channel": "level2"
}
```

Coinbase sends Level 2 events through its `l2_data` channel.

Important properties of the feed:

- The initial snapshot provides the current aggregated order-book levels.
- Updates contain the new total quantity at a price level.
- A quantity of zero removes that price level.
- Level 2 data is aggregated by price and does not expose individual resting order IDs.

The recorder stores the original messages along with local receipt timestamps.

### Recorded Data Format

Data is stored under:

```text
data/raw/
```

Files use hourly rotation and gzip compression:

```text
coinbase_btc_usd_YYYY-MM-DD_HH.jsonl.gz
```

Each JSONL record contains a `record_type` and a `received_at` timestamp.

Two record types are currently supported:

- `connection_started`
- `market_data`

Older recorded messages without a `record_type` remain distinguishable through their `raw_message` field.

Data and logs are excluded from Git through `.gitignore`.

### Continuous Data Collection

Continuous market-data collection is an important prerequisite for Week 2.

A few minutes of data are not sufficient for meaningful historical replay, market statistics, or calibration. The immediate objective is to accumulate a longer uninterrupted recording, beginning with an overnight session.

#### Start the recorder

Open PowerShell in the project directory, activate the virtual environment, and run:

```powershell
.venv\Scripts\Activate.ps1
python -m src.market_data
```

The recorder will:

1. Connect to Coinbase Advanced Trade.
2. Subscribe to BTC-USD Level 2 data.
3. Record incoming messages.
4. Write compressed JSONL files under `data/raw/`.
5. Reconnect automatically when the connection closes or encounters a recoverable error.

#### Prevent Windows from sleeping overnight

Keep the laptop plugged into power.

In Windows 11:

1. Open **Settings**.
2. Go to **System → Power & battery → Screen and sleep**.
3. Set the sleep timeout for **When plugged in** to **Never** for the recording session.
4. The display can still turn off; the important setting is that the laptop does not enter sleep.

Restore your normal sleep setting after recording.

Do not close the laptop lid unless you have configured its plugged-in lid action to prevent sleep.

#### Stop recording

Use:

```text
Ctrl+C
```

Allow the program to shut down cleanly so the recorder can flush and close its current file.

#### Verify the recorded data

In a separate PowerShell window, inspect the files:

```powershell
Get-ChildItem data\raw
```

Check their sizes:

```powershell
Get-ChildItem data\raw\*.gz |
    Select-Object Name, Length, LastWriteTime
```

The files should grow while recording is active.

Do not delete previous recordings. We need to retain the data for replay and validation.

---

## Order Book Design

The matching engine is a local simulator. It does not send orders to Coinbase or any other exchange.

### Order Representation

Orders contain:

- Order ID
- Side (buy or sell)
- Price
- Original quantity
- Remaining quantity
- Filled quantity
- Cancelled quantity
- Status

### Price-Time Priority

Orders are matched according to price-time priority:

1. Better prices have priority.
2. At the same price, earlier orders have priority.
3. A matching incoming order executes against the best available opposite-side price.
4. Partially filled orders retain their remaining quantity.
5. Unfilled market-order quantity is cancelled.

### Integer-Based Accounting

Prices and quantities are represented internally as integers.

The default instrument configuration is:

| Parameter | Default |
|---|---:|
| Price tick size | 0.01 USD |
| Quantity step size | 0.00000001 BTC |

For example, a price of $100.25 is represented internally as 10,025 price ticks.

A quantity of 0.5 BTC is represented internally as 50,000,000 quantity units.

`InstrumentConfig` allows different tick sizes and quantity increments for other instruments.

Instrument configurations are immutable and hashable.

Decimal values are used at the public interface, while integer values are used for internal matching and accounting. Values that do not align with the configured increments are rejected.

### Trade Records

Matching operations return a list of executed `Trade` objects.

Trade records include:

- Execution price
- Executed quantity
- Buy order ID
- Sell order ID
- Event timestamp
- Aggressor side

Trade records are immutable and hashable.

The order book does not maintain an ever-growing historical trade list. This keeps execution results separate from long-term trade storage.

### Invariants

The order book checks structural and accounting conditions, including:

- Every resting order belongs to the correct price level.
- No empty price levels remain.
- No duplicate active order IDs exist.
- Every resting order has a positive remaining quantity.
- Order status agrees with its execution state.
- Original quantity equals filled quantity plus remaining quantity plus cancelled quantity.
- The best bid is strictly lower than the best ask.

Cancellation currently removes orders from a FIFO deque using linear-time removal. This is acceptable for the current implementation; future optimization should be guided by profiling.

---

## Running the Project

### 1. Activate the virtual environment

On Windows PowerShell:

```powershell
.venv\Scripts\Activate.ps1
```

### 2. Install dependencies

```powershell
python -m pip install -r requirements.txt
```

### 3. Run the test suite

```powershell
python -m pytest -v
```

### 4. Start the market-data recorder

```powershell
python -m src.market_data
```

The recorder connects to Coinbase, subscribes to BTC-USD Level 2 data, and stores incoming messages.

Use `Ctrl+C` to stop recording cleanly.

---

## Testing

The project uses pytest.

The current suite contains **42 passing test cases**.

Tests cover:

- Sequence initialization and gap detection.
- WebSocket connection behavior.
- Reconnect callback behavior.
- Recorder timestamps and connection markers.
- Periodic flushing and hourly rotation.
- Limit and market order matching.
- Partial fills.
- FIFO execution priority.
- Execution at the resting order's price.
- Buy and sell limit-price protection.
- Exact fills.
- Order cancellation.
- Order ID reuse prevention.
- Instrument configuration and increment validation.
- Trade timestamps and aggressor-side tracking.
- Trade immutability and hashability.
- Order-book invariants.
- A deterministic 100,000-operation randomized stress test.

Run all tests with:

```powershell
python -m pytest -v
```

---

## Development Roadmap

The initial development plan spans 30 days.

### Week 1 — Market Data and Matching Engine

- Set up the development environment and exchange connection.
- Build a persistent market-data recorder.
- Learn order-book mechanics.
- Implement price levels and limit orders.
- Implement matching and partial fills.
- Add cancellation and invariant checks.
- Harden the recorder and matching engine.
- Accumulate continuous market-data recordings.
- Investigate sequence-gap warnings using a longer recording.

**Core implementation: Complete. Data collection and final validation: Pending.**

### Week 2 — Historical Replay and Calibration

- Parse recorded feed messages into structured events.
- Reconstruct the order book from snapshots and updates.
- Handle zero-quantity updates.
- Detect sequence gaps and recover through resynchronization.
- Build a historical replay driver.
- Calculate market statistics such as mid-price, spread, trade frequency, and volatility.
- Estimate order-arrival rates for different quote distances.

### Week 3 — Strategy and Backtesting

- Study the Avellaneda–Stoikov market-making model.
- Build the backtesting engine.
- Separate strategy, portfolio, and execution components.
- Implement a fixed-offset market-making baseline.
- Model execution assumptions, including fees, latency, queue position, and partial fills.
- Implement an Avellaneda–Stoikov strategy.
- Evaluate performance using appropriate metrics.

### Week 4 — Evaluation and Optimization

- Analyze adverse selection using markouts.
- Perform parameter sensitivity analysis.
- Profile and optimize computational bottlenecks.
- Explore a C++ or Rust implementation of performance-critical components, with equivalent outputs.
- Build visualizations and reporting.
- Improve documentation and automated testing.
- Prepare a project demonstration and technical explanation.

---

## Future Live-Trading Architecture

The long-term objective is to extend the research system into a live-trading system.

The architecture should keep the following components separate:

1. **Market Data:** Receives and normalizes exchange data.
2. **Order Book:** Maintains the market state.
3. **Strategy:** Generates trading decisions.
4. **Risk Management:** Validates proposed actions against limits.
5. **Execution:** Routes orders to a simulated or live exchange.
6. **Portfolio:** Tracks cash, inventory, fees, and P&L.

The strategy should not depend directly on a particular execution environment. This will make it possible to evaluate the same strategy against simulated execution and, later, paper-trading or live execution.

Before any real-money trading is considered, the project will require:

- Exchange API integration.
- Secure API-key handling.
- Paper-trading validation.
- Position and exposure limits.
- Maximum-loss controls.
- Emergency shutdown mechanisms.
- Reconnection and error-recovery testing.
- Execution monitoring and audit logs.

**The current project is a research and simulation system. Live trading is a future extension, not a current capability.**

---

## Development Environment

The project is currently developed on:

- Windows 11
- Python 3.11
- VS Code
- PowerShell
- Git and GitHub

Repository:

https://github.com/smuttahar/mini-exchange

---

## Disclaimer

This project is intended for educational purposes and quantitative trading research.

It is not currently connected to a live order-execution system. Simulated results do not guarantee real-world trading performance or profitability.