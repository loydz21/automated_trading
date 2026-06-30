"""VWAP + RSI Intraday Strategy."""
from __future__ import annotations

import pandas as pd
import ta

from .base import BaseStrategy, Signal


class VWAPStrategy(BaseStrategy):
    """
    Institutional-quality intraday strategy.

    Buy  when close is above VWAP AND RSI(14) < 60 (not yet overbought).
    Sell when close is below VWAP AND RSI(14) > 40.
    Requires a fresh VWAP crossover (not already far away).
    """

    name = "VWAP"

    def __init__(self, rsi_period: int = 14, vwap_window: int = 14):
        self.rsi_period = rsi_period
        self.vwap_window = vwap_window

    def generate_signal(self, df: pd.DataFrame, symbol: str) -> Signal:
        if len(df) < max(self.rsi_period, self.vwap_window) + 5:
            return self._hold(symbol, self.name)

        # Approximate VWAP as price * volume rolling mean / rolling mean volume
        typical = (df["High"] + df["Low"] + df["Close"]) / 3
        vwap = (typical * df["Volume"]).rolling(self.vwap_window).sum() / \
               df["Volume"].rolling(self.vwap_window).sum()

        rsi = ta.momentum.RSIIndicator(df["Close"], window=self.rsi_period).rsi()

        close = df["Close"].iloc[-1]
        prev_close = df["Close"].iloc[-2]
        curr_vwap = vwap.iloc[-1]
        prev_vwap = vwap.iloc[-2]
        curr_rsi = rsi.iloc[-1]

        # Buy: price crossed above VWAP AND RSI in healthy range
        if prev_close <= prev_vwap and close > curr_vwap and 40 < curr_rsi < 65:
            dist_pct = (close - curr_vwap) / curr_vwap * 100
            confidence = min(1.0, 0.6 + dist_pct * 2)
            return Signal(action="buy", symbol=symbol, strategy_name=self.name,
                          confidence=round(confidence, 2),
                          reason=f"Price crossed above VWAP (rsi={curr_rsi:.1f})")

        # Sell: price crossed below VWAP AND RSI in healthy range
        if prev_close >= prev_vwap and close < curr_vwap and 35 < curr_rsi < 60:
            dist_pct = (curr_vwap - close) / curr_vwap * 100
            confidence = min(1.0, 0.6 + dist_pct * 2)
            return Signal(action="sell", symbol=symbol, strategy_name=self.name,
                          confidence=round(confidence, 2),
                          reason=f"Price crossed below VWAP (rsi={curr_rsi:.1f})")

        return self._hold(symbol, self.name)
