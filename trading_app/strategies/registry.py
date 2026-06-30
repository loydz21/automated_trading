"""Registry of all available strategies."""
from __future__ import annotations

from typing import Dict, List

from .base import BaseStrategy
from .rsi_strategy import RSIStrategy
from .macd_strategy import MACDStrategy
from .bollinger_strategy import BollingerBandsStrategy
from .ema_crossover_strategy import EMACrossoverStrategy
from .stochastic_strategy import StochasticStrategy
from .ichimoku_strategy import IchimokuStrategy
from .vwap_strategy import VWAPStrategy
from .supertrend_strategy import SuperTrendStrategy


def build_all_strategies() -> List[BaseStrategy]:
    """Return one instance of every available strategy."""
    return [
        RSIStrategy(period=14, oversold=30, overbought=70),
        RSIStrategy(period=7, oversold=25, overbought=75),    # faster RSI variant
        MACDStrategy(fast=12, slow=26, signal=9),
        MACDStrategy(fast=5, slow=13, signal=5),              # scalp MACD
        BollingerBandsStrategy(window=20, std=2.0),
        BollingerBandsStrategy(window=10, std=1.5),           # tight bands
        EMACrossoverStrategy(fast=9, slow=21),
        EMACrossoverStrategy(fast=20, slow=50),               # swing EMA
        StochasticStrategy(k_window=14, d_window=3),
        IchimokuStrategy(),
        VWAPStrategy(),
        SuperTrendStrategy(period=10, multiplier=3.0),
        SuperTrendStrategy(period=7, multiplier=2.0),
    ]


STRATEGY_MAP: Dict[str, type] = {
    "RSI": RSIStrategy,
    "MACD": MACDStrategy,
    "BollingerBands": BollingerBandsStrategy,
    "EMACrossover": EMACrossoverStrategy,
    "Stochastic": StochasticStrategy,
    "Ichimoku": IchimokuStrategy,
    "VWAP": VWAPStrategy,
    "SuperTrend": SuperTrendStrategy,
}
