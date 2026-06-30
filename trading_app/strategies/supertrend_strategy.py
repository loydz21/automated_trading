"""SuperTrend Indicator Strategy."""
from __future__ import annotations

import numpy as np
import pandas as pd

from .base import BaseStrategy, Signal


class SuperTrendStrategy(BaseStrategy):
    """
    Classic SuperTrend indicator.
    Buy when SuperTrend flips from bearish to bullish.
    Sell when SuperTrend flips from bullish to bearish.
    """

    name = "SuperTrend"

    def __init__(self, period: int = 10, multiplier: float = 3.0):
        self.period = period
        self.multiplier = multiplier

    def _supertrend(self, df: pd.DataFrame) -> pd.Series:
        """Return SuperTrend line (+1 = bullish, -1 = bearish)."""
        hl2 = (df["High"] + df["Low"]) / 2
        atr = df["Close"].diff().abs().rolling(self.period).mean()  # simplified ATR

        upper_band = hl2 + self.multiplier * atr
        lower_band = hl2 - self.multiplier * atr

        supertrend = pd.Series(index=df.index, dtype=float)
        direction = pd.Series(index=df.index, dtype=int)

        for i in range(1, len(df)):
            close = df["Close"].iloc[i]
            prev_close = df["Close"].iloc[i - 1]

            prev_upper = upper_band.iloc[i - 1]
            prev_lower = lower_band.iloc[i - 1]
            curr_upper = upper_band.iloc[i]
            curr_lower = lower_band.iloc[i]

            # Adjust bands
            final_upper = curr_upper if (curr_upper < prev_upper or prev_close > prev_upper) \
                else prev_upper
            final_lower = curr_lower if (curr_lower > prev_lower or prev_close < prev_lower) \
                else prev_lower

            prev_dir = direction.iloc[i - 1] if i > 1 else 1

            if prev_dir == -1 and close > final_upper:
                direction.iloc[i] = 1
            elif prev_dir == 1 and close < final_lower:
                direction.iloc[i] = -1
            else:
                direction.iloc[i] = prev_dir

            supertrend.iloc[i] = final_lower if direction.iloc[i] == 1 else final_upper

        return direction

    def generate_signal(self, df: pd.DataFrame, symbol: str) -> Signal:
        if len(df) < self.period + 5:
            return self._hold(symbol, self.name)

        direction = self._supertrend(df)

        prev_dir = direction.iloc[-2]
        curr_dir = direction.iloc[-1]

        if pd.isna(prev_dir) or pd.isna(curr_dir):
            return self._hold(symbol, self.name)

        # Flip to bullish
        if prev_dir == -1 and curr_dir == 1:
            return Signal(action="buy", symbol=symbol, strategy_name=self.name,
                          confidence=0.75,
                          reason="SuperTrend flipped bullish")

        # Flip to bearish
        if prev_dir == 1 and curr_dir == -1:
            return Signal(action="sell", symbol=symbol, strategy_name=self.name,
                          confidence=0.75,
                          reason="SuperTrend flipped bearish")

        return self._hold(symbol, self.name)
