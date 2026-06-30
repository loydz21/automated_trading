"""Bollinger Bands Mean-Reversion Strategy."""
from __future__ import annotations

import ta
import pandas as pd

from .base import BaseStrategy, Signal


class BollingerBandsStrategy(BaseStrategy):
    """
    Buy when price closes below the lower band (mean-reversion entry).
    Sell when price closes above the upper band.
    Adds RSI confirmation to filter false breakouts.
    """

    name = "BollingerBands"

    def __init__(self, window: int = 20, std: float = 2.0,
                 rsi_period: int = 14):
        self.window = window
        self.std = std
        self.rsi_period = rsi_period

    def generate_signal(self, df: pd.DataFrame, symbol: str) -> Signal:
        if len(df) < self.window + 5:
            return self._hold(symbol, self.name)

        bb = ta.volatility.BollingerBands(
            df["Close"], window=self.window, window_dev=self.std
        )
        upper = bb.bollinger_hband()
        lower = bb.bollinger_lband()
        rsi = ta.momentum.RSIIndicator(df["Close"], window=self.rsi_period).rsi()

        close = df["Close"].iloc[-1]
        prev_close = df["Close"].iloc[-2]
        curr_upper = upper.iloc[-1]
        curr_lower = lower.iloc[-1]
        curr_rsi = rsi.iloc[-1]

        # Buy: close touches/breaks lower band AND RSI not too low (avoiding falling knife)
        if prev_close >= curr_lower and close < curr_lower and curr_rsi < 40:
            band_pct = (curr_lower - close) / curr_lower * 100
            confidence = min(1.0, 0.5 + band_pct * 5)
            return Signal(action="buy", symbol=symbol, strategy_name=self.name,
                          confidence=round(confidence, 2),
                          reason=f"Price below BB lower (close={close:.5f} band={curr_lower:.5f})")

        # Sell: close touches/breaks upper band AND RSI not too high
        if prev_close <= curr_upper and close > curr_upper and curr_rsi > 60:
            band_pct = (close - curr_upper) / curr_upper * 100
            confidence = min(1.0, 0.5 + band_pct * 5)
            return Signal(action="sell", symbol=symbol, strategy_name=self.name,
                          confidence=round(confidence, 2),
                          reason=f"Price above BB upper (close={close:.5f} band={curr_upper:.5f})")

        return self._hold(symbol, self.name)
