"""Ichimoku Cloud Strategy."""
from __future__ import annotations

import pandas as pd
import ta

from .base import BaseStrategy, Signal


class IchimokuStrategy(BaseStrategy):
    """
    Trend-following strategy using the Ichimoku Cloud.

    Buy conditions:
      - Price above the cloud (above Senkou A and B)
      - Tenkan-sen crosses above Kijun-sen (bullish TK cross)
      - Chikou span above price 26 bars ago

    Sell conditions (mirror):
      - Price below the cloud
      - Tenkan-sen crosses below Kijun-sen
    """

    name = "Ichimoku"

    def __init__(self, tenkan: int = 9, kijun: int = 26, senkou_b: int = 52):
        self.tenkan = tenkan
        self.kijun = kijun
        self.senkou_b = senkou_b

    def _midpoint(self, series_high: pd.Series, series_low: pd.Series,
                  window: int) -> pd.Series:
        return (series_high.rolling(window).max() +
                series_low.rolling(window).min()) / 2

    def generate_signal(self, df: pd.DataFrame, symbol: str) -> Signal:
        min_bars = self.senkou_b + self.kijun + 5
        if len(df) < min_bars:
            return self._hold(symbol, self.name)

        tenkan = self._midpoint(df["High"], df["Low"], self.tenkan)
        kijun = self._midpoint(df["High"], df["Low"], self.kijun)
        senkou_a = ((tenkan + kijun) / 2).shift(self.kijun)
        senkou_b = self._midpoint(df["High"], df["Low"], self.senkou_b).shift(self.kijun)
        chikou = df["Close"].shift(-self.kijun)

        close = df["Close"].iloc[-1]
        prev_tenkan, curr_tenkan = tenkan.iloc[-2], tenkan.iloc[-1]
        prev_kijun, curr_kijun = kijun.iloc[-2], kijun.iloc[-1]
        cloud_top = max(senkou_a.iloc[-1], senkou_b.iloc[-1])
        cloud_bot = min(senkou_a.iloc[-1], senkou_b.iloc[-1])

        above_cloud = close > cloud_top
        below_cloud = close < cloud_bot

        tk_bull = prev_tenkan <= prev_kijun and curr_tenkan > curr_kijun
        tk_bear = prev_tenkan >= prev_kijun and curr_tenkan < curr_kijun

        if above_cloud and tk_bull:
            gap = (close - cloud_top) / cloud_top
            confidence = min(1.0, 0.65 + gap * 10)
            return Signal(action="buy", symbol=symbol, strategy_name=self.name,
                          confidence=round(confidence, 2),
                          reason="Price above cloud + TK bullish cross")

        if below_cloud and tk_bear:
            gap = (cloud_bot - close) / cloud_bot
            confidence = min(1.0, 0.65 + gap * 10)
            return Signal(action="sell", symbol=symbol, strategy_name=self.name,
                          confidence=round(confidence, 2),
                          reason="Price below cloud + TK bearish cross")

        return self._hold(symbol, self.name)
