"""EMA Golden/Death Cross Strategy."""
from __future__ import annotations

import ta
import pandas as pd

from .base import BaseStrategy, Signal


class EMACrossoverStrategy(BaseStrategy):
    """
    Golden Cross: fast EMA crosses above slow EMA → Buy.
    Death Cross: fast EMA crosses below slow EMA → Sell.
    Uses ADX to confirm trend strength before entry.
    """

    name = "EMACrossover"

    def __init__(self, fast: int = 9, slow: int = 21, adx_period: int = 14,
                 adx_min: float = 20.0):
        self.fast = fast
        self.slow = slow
        self.adx_period = adx_period
        self.adx_min = adx_min

    def generate_signal(self, df: pd.DataFrame, symbol: str) -> Signal:
        if len(df) < self.slow + self.adx_period + 5:
            return self._hold(symbol, self.name)

        ema_fast = ta.trend.EMAIndicator(df["Close"], window=self.fast).ema_indicator()
        ema_slow = ta.trend.EMAIndicator(df["Close"], window=self.slow).ema_indicator()
        adx = ta.trend.ADXIndicator(
            df["High"], df["Low"], df["Close"], window=self.adx_period
        ).adx()

        curr_adx = adx.iloc[-1]
        prev_fast, curr_fast = ema_fast.iloc[-2], ema_fast.iloc[-1]
        prev_slow, curr_slow = ema_slow.iloc[-2], ema_slow.iloc[-1]

        trend_strong = curr_adx >= self.adx_min

        # Golden cross
        if prev_fast <= prev_slow and curr_fast > curr_slow:
            confidence = min(1.0, 0.6 + (curr_adx - self.adx_min) / 50) if trend_strong else 0.4
            return Signal(action="buy", symbol=symbol, strategy_name=self.name,
                          confidence=round(confidence, 2),
                          reason=f"EMA golden cross (ADX={curr_adx:.1f})")

        # Death cross
        if prev_fast >= prev_slow and curr_fast < curr_slow:
            confidence = min(1.0, 0.6 + (curr_adx - self.adx_min) / 50) if trend_strong else 0.4
            return Signal(action="sell", symbol=symbol, strategy_name=self.name,
                          confidence=round(confidence, 2),
                          reason=f"EMA death cross (ADX={curr_adx:.1f})")

        return self._hold(symbol, self.name)
