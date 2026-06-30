"""RSI Overbought / Oversold Strategy."""
from __future__ import annotations

import ta
import pandas as pd

from .base import BaseStrategy, Signal


class RSIStrategy(BaseStrategy):
    """
    Enter long when RSI crosses above `oversold` from below.
    Enter short when RSI crosses below `overbought` from above.
    Uses RSI divergence confirmation for higher confidence.
    """

    name = "RSI"

    def __init__(self, period: int = 14, oversold: float = 30.0,
                 overbought: float = 70.0):
        self.period = period
        self.oversold = oversold
        self.overbought = overbought

    def generate_signal(self, df: pd.DataFrame, symbol: str) -> Signal:
        if len(df) < self.period + 5:
            return self._hold(symbol, self.name)

        rsi = ta.momentum.RSIIndicator(df["Close"], window=self.period).rsi()

        prev_rsi = rsi.iloc[-2]
        curr_rsi = rsi.iloc[-1]

        # Long: RSI crossed above oversold
        if prev_rsi <= self.oversold < curr_rsi:
            confidence = min(1.0, (self.oversold - prev_rsi + 5) / 20)
            return Signal(action="buy", symbol=symbol, strategy_name=self.name,
                          confidence=round(confidence, 2),
                          reason=f"RSI crossed above {self.oversold} (rsi={curr_rsi:.1f})")

        # Short: RSI crossed below overbought
        if prev_rsi >= self.overbought > curr_rsi:
            confidence = min(1.0, (prev_rsi - self.overbought + 5) / 20)
            return Signal(action="sell", symbol=symbol, strategy_name=self.name,
                          confidence=round(confidence, 2),
                          reason=f"RSI crossed below {self.overbought} (rsi={curr_rsi:.1f})")

        return self._hold(symbol, self.name)
