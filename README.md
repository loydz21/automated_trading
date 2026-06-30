# Automated Trading Bot with MT5

A fully-featured automated trading application that connects to **MetaTrader 5** via Python API, runs **8 built-in strategies** (13 variants), evaluates their **win-rate on live market data**, and automatically selects the best-performing strategy per symbol.

---

## Features

| Feature | Details |
|---|---|
| MT5 Integration | Direct Python ↔ MT5 bridge via `MetaTrader5` library |
| 8 Strategies | RSI, MACD, Bollinger Bands, EMA Crossover, Stochastic, Ichimoku, VWAP, SuperTrend |
| Adaptive Selection | Backtests all strategies on recent bars, picks the highest win-rate per symbol |
| Risk Management | Fixed-fraction position sizing, configurable SL/TP, max-open-trades guard |
| Live Dashboard | Real-time Rich terminal UI: account, rankings, open positions, engine stats |
| Paper Mode | Full mock connector — no MT5 installation needed for testing |
| Backtest CLI | One-command walk-forward backtest for any strategy |

---

## Architecture

```
trading_app/
├── config/
│   └── settings.py          ← Pydantic config loaded from .env
├── core/
│   ├── mt5_connector.py     ← Real + Mock MT5 connectors
│   ├── backtester.py        ← Walk-forward backtester
│   ├── strategy_evaluator.py← Win-rate ranker (cached, periodic)
│   └── trading_engine.py    ← Main loop: fetch → rank → signal → order
├── strategies/
│   ├── base.py              ← BaseStrategy + Signal dataclass
│   ├── rsi_strategy.py
│   ├── macd_strategy.py
│   ├── bollinger_strategy.py
│   ├── ema_crossover_strategy.py
│   ├── stochastic_strategy.py
│   ├── ichimoku_strategy.py
│   ├── vwap_strategy.py
│   ├── supertrend_strategy.py
│   └── registry.py          ← All strategies in one list
├── utils/
│   ├── logger.py
│   └── risk_manager.py
├── dashboard/
│   └── display.py           ← Rich live dashboard
├── tests/
│   └── test_strategies.py
└── main.py                  ← Typer CLI (trade | demo | rank | backtest)
```

---

## Quick Start

### 1. Install dependencies

```bash
pip install -r requirements.txt
```

> **Windows only:** `MetaTrader5` pip package requires Windows with MT5 installed.  
> On **Linux/macOS** use paper-trading mode (`--mock`) or the `mt5linux` socket bridge.

### 2. Configure

```bash
cp .env.example .env
# Edit .env with your MT5 login, password, server
```

### 3. Paper trading (no MT5 needed)

```bash
python -m trading_app.main demo
# or
python -m trading_app.main trade --mock
```

### 4. Live trading (Windows + MT5 installed)

```bash
python -m trading_app.main trade
```

### 5. Strategy rankings only

```bash
python -m trading_app.main rank --symbols EURUSD,XAUUSD --bars 500
```

### 6. Backtest a single strategy

```bash
python -m trading_app.main backtest RSI --symbol EURUSD --timeframe M15 --bars 1000
python -m trading_app.main backtest MACD --symbol XAUUSD --sl 50 --tp 100
```

---

## Available Strategies

| Name | Logic |
|---|---|
| **RSI** | Buys when RSI crosses above 30 (oversold), sells when it drops below 70 |
| **MACD** | Bullish/bearish histogram crossover |
| **BollingerBands** | Mean-reversion on band touches with RSI confirmation |
| **EMACrossover** | Golden/death cross with ADX trend-strength filter |
| **Stochastic** | %K/%D crossover in oversold/overbought zones |
| **Ichimoku** | Price vs. cloud + Tenkan/Kijun cross confirmation |
| **VWAP** | Price crossing VWAP with RSI in healthy range |
| **SuperTrend** | Directional flip of the SuperTrend indicator |

Each strategy exposes a `generate_signal(df, symbol) → Signal` method.  
All 13 variants (default + parameter-tuned variants) are evaluated every `RANK_INTERVAL_SECONDS` seconds.

---

## How Strategy Selection Works

1. Every `RANK_INTERVAL_SECONDS` (default 300s), the engine fetches the last `EVAL_BARS` candles for each configured symbol.
2. The **backtester** runs a walk-forward simulation for every strategy × symbol pair.
3. Each result is scored:  
   `score = win_rate × 0.6 + normalised_profit_factor × 0.4`
4. Strategies below `MIN_WIN_RATE` (default 50%) are excluded.
5. The **top-ranked strategy per symbol** is selected as the active strategy.
6. Signals from that strategy are used for live order placement.

---

## Environment Variables

| Variable | Default | Description |
|---|---|---|
| `MT5_LOGIN` | — | MT5 account number |
| `MT5_PASSWORD` | — | MT5 account password |
| `MT5_SERVER` | — | Broker server name |
| `MT5_PATH` | auto | Path to `terminal64.exe` |
| `MT5_USE_MOCK` | `false` | Use paper-trading mock |
| `TRADING_SYMBOLS` | `EURUSD,GBPUSD,USDJPY,XAUUSD` | Symbols to trade |
| `TRADING_TIMEFRAME` | `M15` | Candle timeframe |
| `RISK_PERCENT` | `1.0` | % of balance to risk per trade |
| `SL_PIPS` | `30` | Stop-loss in pips |
| `TP_PIPS` | `60` | Take-profit in pips |
| `MAX_OPEN_TRADES` | `3` | Maximum concurrent trades |
| `EVAL_BARS` | `300` | Bars used for win-rate evaluation |
| `RANK_INTERVAL_SECONDS` | `300` | How often to re-rank strategies |
| `MIN_WIN_RATE` | `0.50` | Minimum win-rate to allow trading |

---

## Running Tests

```bash
pytest trading_app/tests/ -v
```

---

## MT5 Linux Bridge

On Linux, install the `mt5linux` package and run MT5 in a Windows VM / Wine instance:

```bash
pip install mt5linux
# Then point MT5_SERVER to the bridge host
```

Alternatively, just use `MT5_USE_MOCK=true` for full paper-trading simulation.

---

## Disclaimer

This software is for educational purposes. Trading financial instruments carries significant risk. Past performance (including backtested win-rates) does not guarantee future results. Use at your own risk.
