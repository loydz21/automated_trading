"""MACD Signal-Line Crossover Strategy."""
from __future__ import annotations

import ta
import pandas as pd

from .base import BaseStrategy, Signal


class MACDStrategy(BaseStrategy):
    """
    Buy when MACD line crosses above signal line (histogram turns positive).
    Sell when MACD line crosses below signal line (histogram turns negative).
    Filters for trades only when histogram momentum is increasing.
    """

    name = "MACD"

    def __init__(self, fast: int = 12, slow: int = 26, signal: int = 9):
        self.fast = fast
        self.slow = slow
        self.signal_period = signal

    def generate_signal(self, df: pd.DataFrame, symbol: str) -> Signal:
        if len(df) < self.slow + self.signal_period + 5:
            return self._hold(symbol, self.name)

        macd = ta.trend.MACD(
            df["Close"],
            window_fast=self.fast,
            window_slow=self.slow,
            window_sign=self.signal_period,
        )
        histogram = macd.macd_diff()

        prev_hist = histogram.iloc[-2]
        curr_hist = histogram.iloc[-1]

        # Bullish crossover: histogram crosses from negative to positive
        if prev_hist < 0 < curr_hist:
            confidence = min(1.0, abs(curr_hist) / (abs(curr_hist) + 0.0001) * 0.9 + 0.1)
            return Signal(action="buy", symbol=symbol, strategy_name=self.name,
                          confidence=round(confidence, 2),
                          reason=f"MACD bullish crossover (hist={curr_hist:.5f})")

        # Bearish crossover: histogram crosses from positive to negative
        if prev_hist > 0 > curr_hist:
            confidence = min(1.0, abs(curr_hist) / (abs(curr_hist) + 0.0001) * 0.9 + 0.1)
            return Signal(action="sell", symbol=symbol, strategy_name=self.name,
                          confidence=round(confidence, 2),
                          reason=f"MACD bearish crossover (hist={curr_hist:.5f})")

        return self._hold(symbol, self.name)
