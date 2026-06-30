"""
Fast vectorised backtester.
Used by the strategy evaluator to compute win-rates on recent OHLCV bars.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import List, Optional

import pandas as pd

from trading_app.strategies.base import BaseStrategy, Signal

logger = logging.getLogger(__name__)


@dataclass
class Trade:
    entry_bar: int
    exit_bar: int
    side: str
    entry_price: float
    exit_price: float
    pnl_pips: float
    win: bool


@dataclass
class BacktestResult:
    strategy_name: str
    symbol: str
    total_trades: int = 0
    wins: int = 0
    losses: int = 0
    win_rate: float = 0.0
    avg_win_pips: float = 0.0
    avg_loss_pips: float = 0.0
    profit_factor: float = 0.0
    max_drawdown_pips: float = 0.0
    trades: List[Trade] = field(default_factory=list)

    def summary(self) -> str:
        return (
            f"{self.strategy_name:<22} | "
            f"trades={self.total_trades:>4} | "
            f"win%={self.win_rate * 100:>5.1f}% | "
            f"PF={self.profit_factor:>5.2f} | "
            f"DD={self.max_drawdown_pips:>6.1f}p"
        )


def _pip_value(symbol: str) -> float:
    """Return pip size for common symbols."""
    jpy_pairs = {"USDJPY", "EURJPY", "GBPJPY", "CADJPY", "AUDJPY", "NZDJPY", "CHFJPY"}
    if symbol.upper() in jpy_pairs:
        return 0.01
    if "XAU" in symbol.upper():
        return 0.1
    return 0.0001


def backtest_strategy(
    strategy: BaseStrategy,
    df: pd.DataFrame,
    symbol: str,
    sl_pips: int = 30,
    tp_pips: int = 60,
    warm_up: int = 60,
) -> BacktestResult:
    """
    Walk-forward backtest:
    Slide a growing window over `df`, generate signals, simulate trades.
    Each trade exits at TP, SL, or end of data.
    """
    pip = _pip_value(symbol)
    sl_price = sl_pips * pip
    tp_price = tp_pips * pip

    result = BacktestResult(strategy_name=f"{strategy.name}", symbol=symbol)

    in_trade = False
    entry_bar = 0
    entry_price = 0.0
    trade_side = "buy"

    gross_win = 0.0
    gross_loss = 0.0
    equity_curve: List[float] = [0.0]
    peak = 0.0

    for i in range(warm_up, len(df)):
        window = df.iloc[:i]

        close = df["Close"].iloc[i]

        if in_trade:
            pnl = (close - entry_price) if trade_side == "buy" else (entry_price - close)

            # Check SL/TP exit
            hit_tp = pnl >= tp_price
            hit_sl = pnl <= -sl_price
            last_bar = i == len(df) - 1

            if hit_tp or hit_sl or last_bar:
                pnl_pips = pnl / pip
                win = pnl_pips > 0
                result.trades.append(Trade(
                    entry_bar=entry_bar,
                    exit_bar=i,
                    side=trade_side,
                    entry_price=entry_price,
                    exit_price=close,
                    pnl_pips=pnl_pips,
                    win=win,
                ))
                if win:
                    result.wins += 1
                    gross_win += pnl_pips
                else:
                    result.losses += 1
                    gross_loss += abs(pnl_pips)

                result.total_trades += 1
                equity_curve.append(equity_curve[-1] + pnl_pips)
                peak = max(peak, equity_curve[-1])
                dd = peak - equity_curve[-1]
                result.max_drawdown_pips = max(result.max_drawdown_pips, dd)
                in_trade = False
            continue

        # Not in trade – look for entry
        try:
            signal: Signal = strategy.generate_signal(window, symbol)
        except Exception as exc:  # noqa: BLE001
            logger.debug("Strategy %s raised: %s", strategy.name, exc)
            continue

        if signal.action in ("buy", "sell"):
            in_trade = True
            entry_bar = i
            entry_price = close
            trade_side = signal.action

    # Final stats
    if result.total_trades > 0:
        result.win_rate = result.wins / result.total_trades
        result.avg_win_pips = gross_win / result.wins if result.wins else 0.0
        result.avg_loss_pips = gross_loss / result.losses if result.losses else 0.0
        result.profit_factor = gross_win / gross_loss if gross_loss > 0 else float("inf")

    return result
