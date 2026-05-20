# Binance Futures Testnet Trading Bot

A simplified, robust, and interactive Python command-line trading bot for placing orders on the **Binance Futures Testnet (USDT-M)**.

This bot features dynamic input validation (matching lot sizes, price precision, and min notional values from the live exchange rule book), custom request signing, server-time clock synchronization, secure credentials masking in logs, and a beautiful interactive CLI dashboard.

---

## Features

1. **Order Placement**:
   - Support for **MARKET** orders.
   - Support for **LIMIT** orders (requires `price` and defaults to `GTC` - Good-Til-Cancelled).
   - Support for **STOP_MARKET** orders (requires `stopPrice` activation) - *[Bonus feature]*
2. **Order Sides**: Supports both `BUY` and `SELL` sides.
3. **Dual Operation Modes**:
   - **Interactive Mode**: If run without arguments, presents a rich interactive terminal menu (using `questionary` and `rich`) to check balance, adjust leverage, place orders, and review logs.
   - **Batch/CLI Arguments Mode**: If run with arguments, parses command line inputs (argparse) and prints beautiful status tables.
4. **Dynamic Validation**: Fetches rules from `/fapi/v1/exchangeInfo` on startup and checks:
   - Valid symbols.
   - Quantity filter compliance (`LOT_SIZE` min/max and step sizes).
   - Price filter compliance (`PRICE_FILTER` tick size limits).
   - Minimum trade value compliance (`MIN_NOTIONAL`).
5. **Secure Structured Logging**:
   - Detailed logs recorded in `logs/trading_bot.log`.
   - Outgoing request headers, request parameters, response bodies, and errors are cleanly logged.
   - Sensitve API Keys and Secret Keys are dynamically filtered/masked to ensure security.
6. **Time Synchronization**: Automatically queries Binance server time on startup and calculates the clock drift to prevent signature timestamp errors.

---

## Suggested Structure

```
trading_bot/
│
├── bot/
│   ├── __init__.py
│   ├── client.py          # REST Client for Binance Futures API & Signing
│   ├── orders.py          # High-level order management and API parsing
│   ├── validators.py      # Local and live-data validator
│   └── logging_config.py  # Masking logging configuration
│
├── tests/
│   └── test_bot.py        # Complete unit test suite
│
├── logs/
│   └── trading_bot.log    # Logs generated during runs
│
├── cli.py                 # Bot entry point (interactive/arguments CLI)
├── requirements.txt       # Project python dependencies
├── .env.example           # Configuration template file
└── README.md              # Instructions and documentation
```

---

## Installation & Setup

1. **Clone or Extract the workspace**:
   Make sure you are in the project folder containing `cli.py` and `requirements.txt`.

2. **Install Dependencies**:
   ```bash
   pip install -r requirements.txt
   ```

3. **Get Binance Futures Testnet Keys**:
   - Go to [Binance Futures Testnet](https://testnet.binancefuture.com).
   - Log in or sign up.
   - Click on the API Key section at the bottom dashboard area and generate an **API Key** and **Secret Key**.

4. **Configure Environment Variables**:
   - Copy `.env.example` to `.env`:
     ```bash
     copy .env.example .env
     ```
   - Open `.env` and fill in your keys:
     ```env
     BINANCE_API_KEY=your_actual_api_key_here
     BINANCE_API_SECRET=your_actual_api_secret_here
     ```

---

## How to Run Examples

### 1. Interactive Dashboard (Recommended)
Simply execute the script without any arguments:
```bash
python cli.py
```
This launches a beautiful console-based menu:
- 📊 **Check Account Balance & Positions**: Fetch your current testnet balance and details of open positions.
- ➕ **Place a New Order**: Follow prompts to submit a BUY/SELL Market, Limit, or Stop-Market order.
- ⚙️ **Change Leverage**: Adjust the margin leverage for any trading pair.
- 📄 **View Recent Logs**: View the tail of `logs/trading_bot.log` within the UI.
- ❌ **Exit**

### 2. Command Line Arguments Mode
Run directly with arguments for automation:

* **Place a MARKET Order (BUY 0.005 BTC)**:
  ```bash
  python cli.py -s BTCUSDT -d BUY -t MARKET -q 0.005
  ```

* **Place a LIMIT Order (SELL 0.003 BTC at $110,000)**:
  ```bash
  python cli.py -s BTCUSDT -d SELL -t LIMIT -q 0.003 -p 110000
  ```

* **Place a STOP_MARKET Order (BUY 0.002 BTC, trigger at $98,000)**:
  ```bash
  python cli.py -s BTCUSDT -d BUY -t STOP_MARKET -q 0.002 --stop-price 98000
  ```

* **Change Leverage (Set BTCUSDT to 10x)**:
  ```bash
  python cli.py -s BTCUSDT -l 10
  ```

* **Fetch Balance & Positions**:
  ```bash
  python cli.py -b
  ```

---

## Assumptions & Design Decisions
- **REST over SDKs**: Direct implementation of REST calls via `requests` was chosen to avoid deprecated SDK behaviors, giving us absolute control over HMAC-SHA256 signatures, error states, and debugging.
- **Clock Drift**: Dynamic adjustment using `/fapi/v1/time` ensures API queries don't fail due to local machine time lag (often an issue on Windows platforms).
- **Log Masking**: Custom logger filter strips API keys and secrets from string representations to avoid leaking sensitive data in log repositories.
- **USDT-M Focus**: Custom-tailored to USDT-Margined contracts as specified in the assignment sheet.
