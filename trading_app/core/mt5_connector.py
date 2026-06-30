"""
MT5 Connector
=============
Wraps the MetaTrader5 Python library with:
  - Real MT5 connection (Windows / mt5linux bridge)
  - Mock connector for unit-testing and Linux dev environments
  - Unified interface used by every other module
"""
from __future__ import annotations

import logging
import random
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

# --------------------------------------------------------------------------- #
#  Timeframe constant map (string -> MT5 int)                                 #
# --------------------------------------------------------------------------- #
TIMEFRAMES: Dict[str, int] = {
    "M1": 1,
    "M5": 5,
    "M15": 15,
    "M30": 30,
    "H1": 16385,
    "H4": 16388,
    "D1": 16408,
    "W1": 32769,
    "MN1": 49153,
}


@dataclass
class TickInfo:
    symbol: str
    bid: float
    ask: float
    time: datetime
    spread: float = 0.0


@dataclass
class AccountInfo:
    login: int
    balance: float
    equity: float
    margin: float
    free_margin: float
    profit: float
    currency: str = "USD"
    leverage: int = 100


@dataclass
class TradeResult:
    success: bool
    order_id: int = 0
    comment: str = ""
    retcode: int = 0


@dataclass
class OpenPosition:
    ticket: int
    symbol: str
    side: str          # "buy" | "sell"
    volume: float
    open_price: float
    sl: float
    tp: float
    profit: float
    magic: int = 0
    comment: str = ""


# --------------------------------------------------------------------------- #
#  Real MT5 Connector                                                         #
# --------------------------------------------------------------------------- #
class RealMT5Connector:
    """Thin wrapper around the MetaTrader5 package."""

    def __init__(self, login: int, password: str, server: str,
                 path: Optional[str] = None, timeout: int = 60_000):
        self.login = login
        self.password = password
        self.server = server
        self.path = path
        self.timeout = timeout
        self._mt5 = None

    def connect(self) -> bool:
        try:
            import MetaTrader5 as mt5  # noqa: PLC0415
            self._mt5 = mt5
        except ImportError:
            logger.error(
                "MetaTrader5 package not found. "
                "Install it on Windows: pip install MetaTrader5\n"
                "On Linux use the mt5linux bridge or set MT5_USE_MOCK=true."
            )
            return False

        kwargs: dict = dict(login=self.login, password=self.password,
                            server=self.server, timeout=self.timeout)
        if self.path:
            kwargs["path"] = self.path

        if not self._mt5.initialize(**kwargs):
            logger.error("MT5 initialize failed: %s", self._mt5.last_error())
            return False

        info = self._mt5.account_info()
        if info is None:
            logger.error("Could not retrieve account info after connecting.")
            return False

        logger.info("Connected to MT5  login=%s  server=%s  balance=%.2f %s",
                    info.login, self.server, info.balance, info.currency)
        return True

    def disconnect(self) -> None:
        if self._mt5:
            self._mt5.shutdown()
            logger.info("MT5 disconnected.")

    def is_connected(self) -> bool:
        if not self._mt5:
            return False
        try:
            return self._mt5.terminal_info() is not None
        except Exception:
            return False

    def get_account_info(self) -> Optional[AccountInfo]:
        info = self._mt5.account_info()
        if info is None:
            return None
        return AccountInfo(
            login=info.login,
            balance=info.balance,
            equity=info.equity,
            margin=info.margin,
            free_margin=info.margin_free,
            profit=info.profit,
            currency=info.currency,
            leverage=info.leverage,
        )

    def get_tick(self, symbol: str) -> Optional[TickInfo]:
        tick = self._mt5.symbol_info_tick(symbol)
        if tick is None:
            return None
        return TickInfo(
            symbol=symbol,
            bid=tick.bid,
            ask=tick.ask,
            time=datetime.fromtimestamp(tick.time, tz=timezone.utc),
            spread=round(tick.ask - tick.bid, 5),
        )

    def get_ohlcv(self, symbol: str, timeframe: str, bars: int) -> Optional[pd.DataFrame]:
        tf = TIMEFRAMES.get(timeframe.upper())
        if tf is None:
            logger.error("Unknown timeframe: %s", timeframe)
            return None
        rates = self._mt5.copy_rates_from_pos(symbol, tf, 0, bars)
        if rates is None or len(rates) == 0:
            return None
        df = pd.DataFrame(rates)
        df["time"] = pd.to_datetime(df["time"], unit="s", utc=True)
        df.set_index("time", inplace=True)
        df.rename(columns={"open": "Open", "high": "High",
                            "low": "Low", "close": "Close",
                            "tick_volume": "Volume"}, inplace=True)
        return df[["Open", "High", "Low", "Close", "Volume"]]

    def place_order(self, symbol: str, side: str, volume: float,
                    sl: float = 0.0, tp: float = 0.0,
                    magic: int = 202600, comment: str = "") -> TradeResult:
        import MetaTrader5 as mt5  # noqa: PLC0415

        tick = self._mt5.symbol_info_tick(symbol)
        if tick is None:
            return TradeResult(success=False, comment="No tick data")

        order_type = (mt5.ORDER_TYPE_BUY if side == "buy"
                      else mt5.ORDER_TYPE_SELL)
        price = tick.ask if side == "buy" else tick.bid

        request = {
            "action": mt5.TRADE_ACTION_DEAL,
            "symbol": symbol,
            "volume": volume,
            "type": order_type,
            "price": price,
            "sl": sl,
            "tp": tp,
            "deviation": 10,
            "magic": magic,
            "comment": comment,
            "type_time": mt5.ORDER_TIME_GTC,
            "type_filling": mt5.ORDER_FILLING_IOC,
        }

        result = self._mt5.order_send(request)
        if result is None:
            return TradeResult(success=False, comment="order_send returned None")

        if result.retcode != mt5.TRADE_RETCODE_DONE:
            return TradeResult(
                success=False,
                retcode=result.retcode,
                comment=result.comment,
            )
        return TradeResult(success=True, order_id=result.order,
                           retcode=result.retcode, comment=result.comment)

    def close_position(self, ticket: int) -> TradeResult:
        import MetaTrader5 as mt5  # noqa: PLC0415

        positions = self._mt5.positions_get(ticket=ticket)
        if not positions:
            return TradeResult(success=False, comment="Position not found")

        pos = positions[0]
        side = "sell" if pos.type == mt5.ORDER_TYPE_BUY else "buy"
        return self.place_order(
            symbol=pos.symbol,
            side=side,
            volume=pos.volume,
            magic=pos.magic,
            comment=f"close #{ticket}",
        )

    def get_open_positions(self, magic: int = 202600) -> List[OpenPosition]:
        positions = self._mt5.positions_get()
        if positions is None:
            return []
        result = []
        for p in positions:
            if magic and p.magic != magic:
                continue
            result.append(OpenPosition(
                ticket=p.ticket,
                symbol=p.symbol,
                side="buy" if p.type == 0 else "sell",
                volume=p.volume,
                open_price=p.price_open,
                sl=p.sl,
                tp=p.tp,
                profit=p.profit,
                magic=p.magic,
                comment=p.comment,
            ))
        return result


# --------------------------------------------------------------------------- #
#  Mock Connector (Linux / testing)                                           #
# --------------------------------------------------------------------------- #
class MockMT5Connector:
    """
    Generates synthetic OHLCV data and simulates order execution.
    Used when MetaTrader5 is unavailable (Linux CI, unit tests, demos).
    """

    _SYMBOL_PRICES: Dict[str, float] = {
        "EURUSD": 1.0850,
        "GBPUSD": 1.2650,
        "USDJPY": 149.50,
        "XAUUSD": 2320.00,
        "USDCAD": 1.3600,
        "AUDUSD": 0.6550,
        "NZDUSD": 0.6050,
        "USDCHF": 0.9050,
    }

    def __init__(self, *_, **__):
        self._positions: Dict[int, OpenPosition] = {}
        self._next_ticket = 10001
        self._balance = 10_000.0
        self._equity = 10_000.0
        logger.info("MockMT5Connector initialised (paper-trading mode).")

    def connect(self) -> bool:
        logger.info("Mock MT5 connected (demo mode).")
        return True

    def disconnect(self) -> None:
        logger.info("Mock MT5 disconnected.")

    def is_connected(self) -> bool:
        return True

    def get_account_info(self) -> AccountInfo:
        profit = sum(p.profit for p in self._positions.values())
        return AccountInfo(
            login=9999999,
            balance=self._balance,
            equity=self._balance + profit,
            margin=sum(p.volume * 1000 for p in self._positions.values()),
            free_margin=self._balance - sum(p.volume * 1000 for p in self._positions.values()),
            profit=profit,
            currency="USD",
            leverage=500,
        )

    def get_tick(self, symbol: str) -> TickInfo:
        base = self._SYMBOL_PRICES.get(symbol, 1.0)
        noise = random.gauss(0, base * 0.0001)
        bid = round(base + noise, 5)
        ask = round(bid + base * 0.0002, 5)
        return TickInfo(
            symbol=symbol,
            bid=bid,
            ask=ask,
            time=datetime.now(tz=timezone.utc),
            spread=round(ask - bid, 5),
        )

    def get_ohlcv(self, symbol: str, timeframe: str, bars: int) -> pd.DataFrame:
        """Generate realistic-looking OHLCV using geometric Brownian motion."""
        tf_minutes = {
            "M1": 1, "M5": 5, "M15": 15, "M30": 30,
            "H1": 60, "H4": 240, "D1": 1440, "W1": 10080,
        }
        minutes = tf_minutes.get(timeframe.upper(), 15)
        end = datetime.now(tz=timezone.utc)
        start = end - timedelta(minutes=minutes * bars)
        times = pd.date_range(start=start, periods=bars, freq=f"{minutes}min", tz="UTC")

        base_price = self._SYMBOL_PRICES.get(symbol, 1.0)
        rng = np.random.default_rng(seed=int(time.time()) % 9999)
        returns = rng.normal(0, 0.0008, bars)
        closes = base_price * np.exp(np.cumsum(returns))

        highs = closes * rng.uniform(1.0001, 1.002, bars)
        lows = closes * rng.uniform(0.998, 0.9999, bars)
        opens = np.roll(closes, 1)
        opens[0] = base_price
        volumes = rng.integers(100, 5000, bars).astype(float)

        df = pd.DataFrame({
            "Open": opens,
            "High": highs,
            "Low": lows,
            "Close": closes,
            "Volume": volumes,
        }, index=times)
        return df

    def place_order(self, symbol: str, side: str, volume: float,
                    sl: float = 0.0, tp: float = 0.0,
                    magic: int = 202600, comment: str = "") -> TradeResult:
        tick = self.get_tick(symbol)
        price = tick.ask if side == "buy" else tick.bid
        ticket = self._next_ticket
        self._next_ticket += 1
        self._positions[ticket] = OpenPosition(
            ticket=ticket,
            symbol=symbol,
            side=side,
            volume=volume,
            open_price=price,
            sl=sl,
            tp=tp,
            profit=0.0,
            magic=magic,
            comment=comment,
        )
        logger.info("MOCK ORDER  #%s  %s  %s  %.2f lots  @ %.5f",
                    ticket, symbol, side.upper(), volume, price)
        return TradeResult(success=True, order_id=ticket, comment="mock order")

    def close_position(self, ticket: int) -> TradeResult:
        pos = self._positions.pop(ticket, None)
        if pos is None:
            return TradeResult(success=False, comment="Position not found")
        tick = self.get_tick(pos.symbol)
        close_price = tick.bid if pos.side == "buy" else tick.ask
        pnl = (close_price - pos.open_price) * pos.volume * 100_000
        if pos.side == "sell":
            pnl = -pnl
        self._balance += pnl
        logger.info("MOCK CLOSE  #%s  PnL=%.2f USD", ticket, pnl)
        return TradeResult(success=True, order_id=ticket, comment=f"closed pnl={pnl:.2f}")

    def get_open_positions(self, magic: int = 202600) -> List[OpenPosition]:
        return [p for p in self._positions.values() if p.magic == magic]


# --------------------------------------------------------------------------- #
#  Factory                                                                     #
# --------------------------------------------------------------------------- #
def create_connector(config) -> RealMT5Connector | MockMT5Connector:
    """Return either a real or mock MT5 connector based on config."""
    if config.mt5.use_mock:
        return MockMT5Connector()
    return RealMT5Connector(
        login=config.mt5.login,
        password=config.mt5.password,
        server=config.mt5.server,
        path=config.mt5.path,
        timeout=config.mt5.timeout,
    )
