"""
Strategy Evaluator
==================
Runs a quick backtest on recent market data for every strategy × symbol,
ranks them by win-rate, and returns the top strategy to trade.

The evaluator is called periodically by the trading engine and its rankings
are cached to avoid redundant computation.
"""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

import pandas as pd

from trading_app.core.backtester import BacktestResult, backtest_strategy
from trading_app.strategies.base import BaseStrategy

logger = logging.getLogger(__name__)


@dataclass
class RankedStrategy:
    strategy: BaseStrategy
    symbol: str
    win_rate: float
    profit_factor: float
    total_trades: int
    score: float = 0.0        # composite score used for ranking

    def __post_init__(self):
        # Score = win_rate * 0.6 + normalised PF * 0.4
        pf_norm = min(self.profit_factor, 5.0) / 5.0
        self.score = self.win_rate * 0.6 + pf_norm * 0.4


@dataclass
class EvaluationReport:
    timestamp: float = field(default_factory=time.time)
    rankings: List[RankedStrategy] = field(default_factory=list)
    best: Optional[RankedStrategy] = None
    best_per_symbol: Dict[str, RankedStrategy] = field(default_factory=dict)


class StrategyEvaluator:
    """
    Evaluates and ranks all strategies on live OHLCV data.

    Parameters
    ----------
    strategies  : list of strategy instances to evaluate
    min_win_rate: discard strategies below this win-rate (0–1)
    min_trades  : discard strategies with fewer back-tests than this
    """

    def __init__(
        self,
        strategies: List[BaseStrategy],
        min_win_rate: float = 0.50,
        min_trades: int = 5,
        sl_pips: int = 30,
        tp_pips: int = 60,
    ):
        self.strategies = strategies
        self.min_win_rate = min_win_rate
        self.min_trades = min_trades
        self.sl_pips = sl_pips
        self.tp_pips = tp_pips
        self._last_report: Optional[EvaluationReport] = None
        self._last_eval_time: float = 0.0

    def evaluate(
        self,
        ohlcv_data: Dict[str, pd.DataFrame],
        force: bool = False,
        cache_seconds: int = 300,
    ) -> EvaluationReport:
        """
        Evaluate all strategies against the provided OHLCV data.

        Parameters
        ----------
        ohlcv_data     : dict mapping symbol → DataFrame (OHLCV)
        force          : skip cache check and re-evaluate
        cache_seconds  : seconds to reuse the last report
        """
        now = time.time()
        if (not force and self._last_report is not None
                and (now - self._last_eval_time) < cache_seconds):
            logger.debug("Using cached evaluation report.")
            return self._last_report

        logger.info("Running strategy evaluation on %d symbols × %d strategies …",
                    len(ohlcv_data), len(self.strategies))

        ranked: List[RankedStrategy] = []

        for symbol, df in ohlcv_data.items():
            if df is None or len(df) < 70:
                logger.warning("Not enough data for %s, skipping.", symbol)
                continue

            for strategy in self.strategies:
                try:
                    result: BacktestResult = backtest_strategy(
                        strategy, df, symbol,
                        sl_pips=self.sl_pips,
                        tp_pips=self.tp_pips,
                    )
                except Exception as exc:  # noqa: BLE001
                    logger.warning("Backtest failed for %s/%s: %s",
                                   strategy.name, symbol, exc)
                    continue

                if result.total_trades < self.min_trades:
                    continue
                if result.win_rate < self.min_win_rate:
                    continue

                ranked.append(RankedStrategy(
                    strategy=strategy,
                    symbol=symbol,
                    win_rate=result.win_rate,
                    profit_factor=result.profit_factor,
                    total_trades=result.total_trades,
                ))

        # Sort by composite score descending
        ranked.sort(key=lambda r: r.score, reverse=True)

        # Best per symbol
        best_per_symbol: Dict[str, RankedStrategy] = {}
        for r in ranked:
            if r.symbol not in best_per_symbol:
                best_per_symbol[r.symbol] = r

        report = EvaluationReport(
            timestamp=now,
            rankings=ranked,
            best=ranked[0] if ranked else None,
            best_per_symbol=best_per_symbol,
        )

        self._last_report = report
        self._last_eval_time = now

        self._log_report(report)
        return report

    @staticmethod
    def _log_report(report: EvaluationReport) -> None:
        if not report.rankings:
            logger.warning("No strategy passed the minimum thresholds.")
            return
        logger.info("=== Strategy Rankings ===")
        for i, r in enumerate(report.rankings[:10], 1):
            logger.info(
                "#%02d  %-22s  %s  win=%.1f%%  PF=%.2f  trades=%d  score=%.3f",
                i, r.strategy.name, r.symbol,
                r.win_rate * 100, r.profit_factor,
                r.total_trades, r.score,
            )
        if report.best:
            logger.info(
                ">>> BEST OVERALL: %s on %s  win=%.1f%%",
                report.best.strategy.name, report.best.symbol,
                report.best.win_rate * 100,
            )
