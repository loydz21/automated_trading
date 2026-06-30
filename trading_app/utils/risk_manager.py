"""
Risk Manager
============
Computes position size, validates SL/TP, and guards against over-trading.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Optional

logger = logging.getLogger(__name__)


@dataclass
class OrderParams:
    symbol: str
    side: str
    volume: float
    sl: float
    tp: float
    comment: str = ""


class RiskManager:
    """Enforces per-trade and portfolio risk rules."""

    def __init__(
        self,
        risk_percent: float = 1.0,
        max_open_trades: int = 3,
        sl_pips: int = 30,
        tp_pips: int = 60,
        magic: int = 202600,
    ):
        self.risk_percent = risk_percent
        self.max_open_trades = max_open_trades
        self.sl_pips = sl_pips
        self.tp_pips = tp_pips
        self.magic = magic

    def can_trade(self, open_count: int) -> bool:
        if open_count >= self.max_open_trades:
            logger.info("Max open trades (%d) reached, skipping.", self.max_open_trades)
            return False
        return True

    def calculate_lot(
        self,
        balance: float,
        sl_pips: int,
        pip_value_per_lot: float = 10.0,
        min_lot: float = 0.01,
        max_lot: float = 10.0,
        lot_step: float = 0.01,
    ) -> float:
        """Kelly-inspired fixed-fraction position sizing."""
        risk_amount = balance * (self.risk_percent / 100)
        raw_lot = risk_amount / (sl_pips * pip_value_per_lot)
        lot = max(min_lot, min(max_lot, round(raw_lot / lot_step) * lot_step))
        logger.debug(
            "Lot calc: balance=%.2f risk=%.2f% raw=%.4f final=%.2f",
            balance, self.risk_percent, raw_lot, lot,
        )
        return lot

    def build_order(
        self,
        symbol: str,
        side: str,
        current_price: float,
        balance: float,
        pip_size: Optional[float] = None,
        strategy_name: str = "",
    ) -> OrderParams:
        """Return a fully configured OrderParams ready to send."""
        if pip_size is None:
            jpy = {"USDJPY", "EURJPY", "GBPJPY", "CADJPY", "AUDJPY", "NZDJPY"}
            pip_size = 0.01 if symbol.upper() in jpy else 0.0001

        sl_price = self.sl_pips * pip_size
        tp_price = self.tp_pips * pip_size

        if side == "buy":
            sl = current_price - sl_price
            tp = current_price + tp_price
        else:
            sl = current_price + sl_price
            tp = current_price - tp_price

        volume = self.calculate_lot(balance, self.sl_pips)

        return OrderParams(
            symbol=symbol,
            side=side,
            volume=volume,
            sl=round(sl, 5),
            tp=round(tp, 5),
            comment=f"{strategy_name}|{self.magic}",
        )
