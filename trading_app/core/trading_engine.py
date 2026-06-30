"""
Trading Engine
==============
The core loop that:
  1. Fetches live OHLCV from MT5
  2. Runs the strategy evaluator periodically
  3. Selects the best strategy (highest win-rate) per symbol
  4. Generates live signals and places orders
  5. Manages open positions (trail, close on signal reversal)
"""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Callable, Dict, List, Optional

import pandas as pd

from trading_app.config.settings import AppConfig
from trading_app.core.mt5_connector import (
    MockMT5Connector,
    OpenPosition,
    RealMT5Connector,
    TradeResult,
)
from trading_app.core.strategy_evaluator import EvaluationReport, StrategyEvaluator
from trading_app.strategies.base import BaseStrategy, Signal
from trading_app.strategies.registry import build_all_strategies
from trading_app.utils.risk_manager import RiskManager

logger = logging.getLogger(__name__)


@dataclass
class EngineStats:
    start_time: datetime = field(default_factory=lambda: datetime.now(tz=timezone.utc))
    cycles: int = 0
    orders_placed: int = 0
    orders_rejected: int = 0
    errors: int = 0
    last_evaluation: Optional[datetime] = None
    active_strategy: str = "none"
    active_symbol: str = "none"


class TradingEngine:
    """
    Main engine loop.

    Parameters
    ----------
    config    : AppConfig
    connector : MT5 connector (real or mock)
    on_update : optional callback called after each cycle with EngineStats
    """

    def __init__(
        self,
        config: AppConfig,
        connector: RealMT5Connector | MockMT5Connector,
        on_update: Optional[Callable[[EngineStats, EvaluationReport | None], None]] = None,
    ):
        self.config = config
        self.connector = connector
        self.on_update = on_update
        self.stats = EngineStats()
        self._running = False

        strategies = build_all_strategies()
        self.evaluator = StrategyEvaluator(
            strategies=strategies,
            min_win_rate=config.trading.min_win_rate,
            sl_pips=config.trading.sl_pips,
            tp_pips=config.trading.tp_pips,
        )
        self.risk_manager = RiskManager(
            risk_percent=config.trading.risk_percent,
            max_open_trades=config.trading.max_open_trades,
            sl_pips=config.trading.sl_pips,
            tp_pips=config.trading.tp_pips,
            magic=config.trading.magic_number,
        )
        self._last_eval_time: float = 0.0
        self._last_report: Optional[EvaluationReport] = None
        self._active_strategies: Dict[str, BaseStrategy] = {}

    # ------------------------------------------------------------------ #
    #  Public API                                                          #
    # ------------------------------------------------------------------ #

    def start(self) -> None:
        if not self.connector.connect():
            raise RuntimeError("Failed to connect to MT5.")
        self._running = True
        logger.info("Trading engine started.")
        try:
            self._loop()
        finally:
            self._running = False
            self.connector.disconnect()
            logger.info("Trading engine stopped.")

    def stop(self) -> None:
        logger.info("Stop requested.")
        self._running = False

    # ------------------------------------------------------------------ #
    #  Internal loop                                                      #
    # ------------------------------------------------------------------ #

    def _loop(self) -> None:
        tf = self.config.trading.timeframe
        bars = self.config.trading.eval_bars
        symbols = self.config.trading.symbols
        rank_interval = self.config.trading.rank_interval_seconds

        while self._running:
            cycle_start = time.time()
            self.stats.cycles += 1

            try:
                # 1. Fetch OHLCV for all symbols
                ohlcv_data: Dict[str, pd.DataFrame] = {}
                for sym in symbols:
                    df = self.connector.get_ohlcv(sym, tf, bars)
                    if df is not None and not df.empty:
                        ohlcv_data[sym] = df

                # 2. Re-evaluate strategies if interval elapsed
                now = time.time()
                if now - self._last_eval_time >= rank_interval:
                    self._last_report = self.evaluator.evaluate(
                        ohlcv_data, force=True
                    )
                    self._last_eval_time = now
                    self.stats.last_evaluation = datetime.now(tz=timezone.utc)
                    # Update active strategy map
                    self._active_strategies = {}
                    if self._last_report:
                        for sym, ranked in self._last_report.best_per_symbol.items():
                            self._active_strategies[sym] = ranked.strategy
                            logger.info(
                                "Active strategy for %s → %s (win=%.1f%%)",
                                sym, ranked.strategy.name, ranked.win_rate * 100,
                            )
                        if self._last_report.best:
                            self.stats.active_strategy = self._last_report.best.strategy.name
                            self.stats.active_symbol = self._last_report.best.symbol

                # 3. Generate live signals and act
                open_positions: List[OpenPosition] = self.connector.get_open_positions(
                    self.config.trading.magic_number
                )
                open_symbols = {p.symbol for p in open_positions}

                for sym, df in ohlcv_data.items():
                    strategy = self._active_strategies.get(sym)
                    if strategy is None:
                        continue  # no qualifying strategy for this symbol

                    try:
                        signal: Signal = strategy.generate_signal(df, sym)
                    except Exception as exc:  # noqa: BLE001
                        logger.warning("Signal error %s/%s: %s", strategy.name, sym, exc)
                        self.stats.errors += 1
                        continue

                    if signal.action == "hold":
                        continue

                    # Skip if already in a trade for this symbol
                    if sym in open_symbols:
                        logger.debug("Already in trade for %s, skipping signal.", sym)
                        continue

                    # Check global trade count
                    if not self.risk_manager.can_trade(len(open_positions)):
                        continue

                    # Get current price
                    tick = self.connector.get_tick(sym)
                    if tick is None:
                        continue

                    account = self.connector.get_account_info()
                    price = tick.ask if signal.action == "buy" else tick.bid

                    order = self.risk_manager.build_order(
                        symbol=sym,
                        side=signal.action,
                        current_price=price,
                        balance=account.balance if account else 10_000,
                        strategy_name=strategy.name,
                    )

                    result: TradeResult = self.connector.place_order(
                        symbol=order.symbol,
                        side=order.side,
                        volume=order.volume,
                        sl=order.sl,
                        tp=order.tp,
                        magic=self.config.trading.magic_number,
                        comment=order.comment,
                    )

                    if result.success:
                        self.stats.orders_placed += 1
                        logger.info(
                            "ORDER PLACED  #%s  %s  %s  %.2f lots  "
                            "SL=%.5f  TP=%.5f  strategy=%s  conf=%.2f",
                            result.order_id, sym, signal.action.upper(),
                            order.volume, order.sl, order.tp,
                            strategy.name, signal.confidence,
                        )
                        open_symbols.add(sym)
                    else:
                        self.stats.orders_rejected += 1
                        logger.warning(
                            "ORDER REJECTED  %s  %s: %s (code=%s)",
                            sym, signal.action, result.comment, result.retcode,
                        )

            except Exception as exc:  # noqa: BLE001
                logger.error("Engine cycle error: %s", exc, exc_info=True)
                self.stats.errors += 1

            # Notify dashboard
            if self.on_update:
                try:
                    self.on_update(self.stats, self._last_report)
                except Exception:  # noqa: BLE001
                    pass

            # Sleep for the rest of the candle time (approximately)
            elapsed = time.time() - cycle_start
            sleep_sec = max(1, 10 - elapsed)  # check every ~10s
            time.sleep(sleep_sec)
