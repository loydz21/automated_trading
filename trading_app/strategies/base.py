"""Base class for all trading strategies."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Optional

import pandas as pd


@dataclass
class Signal:
    """Trading signal emitted by a strategy."""

    action: str          # "buy" | "sell" | "hold"
    symbol: str
    strategy_name: str
    confidence: float    # 0.0 – 1.0
    sl_pips: Optional[int] = None
    tp_pips: Optional[int] = None
    reason: str = ""


class BaseStrategy(ABC):
    """All strategies inherit from this class."""

    name: str = "base"

    @abstractmethod
    def generate_signal(self, df: pd.DataFrame, symbol: str) -> Signal:
        """
        Analyse the OHLCV dataframe and return a Signal.

        Parameters
        ----------
        df : pd.DataFrame
            OHLCV data with columns Open, High, Low, Close, Volume.
            Index must be a DatetimeIndex sorted ascending.
        symbol : str
            The trading symbol (e.g. "EURUSD").
        """

    @staticmethod
    def _hold(symbol: str, strategy_name: str) -> Signal:
        return Signal(action="hold", symbol=symbol,
                      strategy_name=strategy_name, confidence=0.0)
