"""Basic sanity tests for strategies and the backtester."""
from __future__ import annotations

import sys
import os

# Allow imports from workspace root
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(__file__))))

import numpy as np
import pandas as pd
import pytest

from trading_app.config.settings import AppConfig, MT5Config, TradingConfig
from trading_app.core.backtester import backtest_strategy
from trading_app.core.mt5_connector import MockMT5Connector
from trading_app.core.strategy_evaluator import StrategyEvaluator
from trading_app.strategies.base import Signal
from trading_app.strategies.bollinger_strategy import BollingerBandsStrategy
from trading_app.strategies.ema_crossover_strategy import EMACrossoverStrategy
from trading_app.strategies.macd_strategy import MACDStrategy
from trading_app.strategies.rsi_strategy import RSIStrategy
from trading_app.strategies.stochastic_strategy import StochasticStrategy
from trading_app.strategies.registry import build_all_strategies


# ------------------------------------------------------------------ #
#  Fixtures                                                           #
# ------------------------------------------------------------------ #

@pytest.fixture
def mock_connector():
    conn = MockMT5Connector()
    conn.connect()
    return conn


@pytest.fixture
def sample_df(mock_connector):
    return mock_connector.get_ohlcv("EURUSD", "M15", 300)


# ------------------------------------------------------------------ #
#  Mock connector                                                     #
# ------------------------------------------------------------------ #

def test_mock_connect(mock_connector):
    assert mock_connector.is_connected()


def test_mock_tick(mock_connector):
    tick = mock_connector.get_tick("EURUSD")
    assert tick.bid > 0
    assert tick.ask > tick.bid


def test_mock_ohlcv_shape(sample_df):
    assert len(sample_df) == 300
    assert list(sample_df.columns) == ["Open", "High", "Low", "Close", "Volume"]


def test_mock_account_info(mock_connector):
    info = mock_connector.get_account_info()
    assert info.balance == 10_000.0
    assert info.currency == "USD"


def test_mock_place_order(mock_connector):
    result = mock_connector.place_order("EURUSD", "buy", 0.01, sl=1.070, tp=1.100)
    assert result.success
    assert result.order_id > 0


def test_mock_close_position(mock_connector):
    result = mock_connector.place_order("EURUSD", "sell", 0.01)
    assert result.success
    close_result = mock_connector.close_position(result.order_id)
    assert close_result.success


# ------------------------------------------------------------------ #
#  Strategies                                                         #
# ------------------------------------------------------------------ #

ALL_STRATEGIES = build_all_strategies()


@pytest.mark.parametrize("strategy", ALL_STRATEGIES, ids=[s.name for s in ALL_STRATEGIES])
def test_strategy_returns_signal(strategy, sample_df):
    signal = strategy.generate_signal(sample_df, "EURUSD")
    assert isinstance(signal, Signal)
    assert signal.action in ("buy", "sell", "hold")
    assert 0.0 <= signal.confidence <= 1.0
    assert signal.symbol == "EURUSD"


def test_strategy_insufficient_data():
    df = pd.DataFrame({
        "Open": [1.0] * 5,
        "High": [1.1] * 5,
        "Low": [0.9] * 5,
        "Close": [1.0] * 5,
        "Volume": [100.0] * 5,
    })
    strategy = RSIStrategy()
    signal = strategy.generate_signal(df, "EURUSD")
    assert signal.action == "hold"


# ------------------------------------------------------------------ #
#  Backtester                                                         #
# ------------------------------------------------------------------ #

def test_backtest_produces_result(sample_df):
    strategy = MACDStrategy()
    result = backtest_strategy(strategy, sample_df, "EURUSD")
    assert result.total_trades >= 0
    if result.total_trades > 0:
        assert 0.0 <= result.win_rate <= 1.0


def test_backtest_win_rate_range(sample_df):
    for strategy in [RSIStrategy(), EMACrossoverStrategy(), BollingerBandsStrategy()]:
        result = backtest_strategy(strategy, sample_df, "EURUSD")
        if result.total_trades > 0:
            assert 0.0 <= result.win_rate <= 1.0
            assert result.profit_factor >= 0.0


# ------------------------------------------------------------------ #
#  Strategy Evaluator                                                 #
# ------------------------------------------------------------------ #

def test_evaluator_ranking(mock_connector):
    symbols = ["EURUSD", "GBPUSD"]
    ohlcv = {sym: mock_connector.get_ohlcv(sym, "M15", 300) for sym in symbols}
    strategies = build_all_strategies()
    evaluator = StrategyEvaluator(strategies=strategies, min_win_rate=0.0, min_trades=1)
    report = evaluator.evaluate(ohlcv, force=True)
    assert isinstance(report.rankings, list)


def test_evaluator_cache(mock_connector):
    symbols = ["EURUSD"]
    ohlcv = {sym: mock_connector.get_ohlcv(sym, "M15", 200) for sym in symbols}
    strategies = [RSIStrategy(), MACDStrategy()]
    evaluator = StrategyEvaluator(strategies=strategies, min_win_rate=0.0, min_trades=1)

    report1 = evaluator.evaluate(ohlcv, force=True, cache_seconds=60)
    report2 = evaluator.evaluate(ohlcv, force=False, cache_seconds=60)
    assert report1 is report2   # cached


def test_evaluator_best_per_symbol(mock_connector):
    symbols = ["EURUSD", "USDJPY"]
    ohlcv = {sym: mock_connector.get_ohlcv(sym, "M15", 300) for sym in symbols}
    strategies = build_all_strategies()
    evaluator = StrategyEvaluator(strategies=strategies, min_win_rate=0.0, min_trades=1)
    report = evaluator.evaluate(ohlcv, force=True)

    for sym in symbols:
        if sym in report.best_per_symbol:
            ranked = report.best_per_symbol[sym]
            assert ranked.symbol == sym
            assert ranked.win_rate >= 0.0
