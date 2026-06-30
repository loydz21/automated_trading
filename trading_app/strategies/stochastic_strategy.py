"""Stochastic Oscillator Strategy."""
from __future__ import annotations

import ta
import pandas as pd

from .base import BaseStrategy, Signal


class StochasticStrategy(BaseStrategy):
    """
    Buy when %K crosses above %D in the oversold zone (<20).
    Sell when %K crosses below %D in the overbought zone (>80).
    """

    name = "Stochastic"

    def __init__(self, k_window: int = 14, d_window: int = 3,
                 smooth_window: int = 3, oversold: float = 20.0,
                 overbought: float = 80.0):
        self.k_window = k_window
        self.d_window = d_window
        self.smooth_window = smooth_window
        self.oversold = oversold
        self.overbought = overbought

    def generate_signal(self, df: pd.DataFrame, symbol: str) -> Signal:
        if len(df) < self.k_window + self.d_window + 5:
            return self._hold(symbol, self.name)

        stoch = ta.momentum.StochasticOscillator(
            df["High"], df["Low"], df["Close"],
            window=self.k_window,
            smooth_window=self.d_window,
        )
        k = stoch.stoch()
        d = stoch.stoch_signal()

        prev_k, curr_k = k.iloc[-2], k.iloc[-1]
        prev_d, curr_d = d.iloc[-2], d.iloc[-1]

        # Buy signal: %K crosses above %D in oversold
        if prev_k <= prev_d and curr_k > curr_d and curr_k < self.oversold + 20:
            confidence = min(1.0, (self.oversold - min(curr_k, curr_d) + 5) / 30)
            confidence = max(0.3, confidence)
            return Signal(action="buy", symbol=symbol, strategy_name=self.name,
                          confidence=round(confidence, 2),
                          reason=f"Stoch %K crossed above %D (K={curr_k:.1f} D={curr_d:.1f})")

        # Sell signal: %K crosses below %D in overbought
        if prev_k >= prev_d and curr_k < curr_d and curr_k > self.overbought - 20:
            confidence = min(1.0, (max(curr_k, curr_d) - self.overbought + 5) / 30)
            confidence = max(0.3, confidence)
            return Signal(action="sell", symbol=symbol, strategy_name=self.name,
                          confidence=round(confidence, 2),
                          reason=f"Stoch %K crossed below %D (K={curr_k:.1f} D={curr_d:.1f})")

        return self._hold(symbol, self.name)
