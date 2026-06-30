"""Central configuration for the trading app."""
from __future__ import annotations

import os
from pathlib import Path
from typing import List, Optional

from dotenv import load_dotenv
from pydantic import BaseModel, Field

# Load .env from the workspace root
load_dotenv(Path(__file__).resolve().parents[2] / ".env")


class MT5Config(BaseModel):
    """MetaTrader 5 connection settings."""

    login: int = Field(default_factory=lambda: int(os.getenv("MT5_LOGIN", "0")))
    password: str = Field(default_factory=lambda: os.getenv("MT5_PASSWORD", ""))
    server: str = Field(default_factory=lambda: os.getenv("MT5_SERVER", ""))
    path: Optional[str] = Field(
        default_factory=lambda: os.getenv("MT5_PATH", None),
        description="Absolute path to terminal64.exe (optional)",
    )
    timeout: int = 60_000
    # If True, use the mock connector instead of real MT5 (useful on Linux)
    use_mock: bool = Field(
        default_factory=lambda: os.getenv("MT5_USE_MOCK", "false").lower() == "true"
    )


class TradingConfig(BaseModel):
    """Runtime trading parameters."""

    symbols: List[str] = Field(
        default_factory=lambda: os.getenv(
            "TRADING_SYMBOLS", "EURUSD,GBPUSD,USDJPY,XAUUSD"
        ).split(",")
    )
    timeframe: str = Field(
        default_factory=lambda: os.getenv("TRADING_TIMEFRAME", "M15")
    )
    lot_size: float = Field(
        default_factory=lambda: float(os.getenv("TRADING_LOT_SIZE", "0.01"))
    )
    max_open_trades: int = Field(
        default_factory=lambda: int(os.getenv("MAX_OPEN_TRADES", "3"))
    )
    risk_percent: float = Field(
        default_factory=lambda: float(os.getenv("RISK_PERCENT", "1.0")),
        description="Risk % of account balance per trade",
    )
    sl_pips: int = Field(
        default_factory=lambda: int(os.getenv("SL_PIPS", "30"))
    )
    tp_pips: int = Field(
        default_factory=lambda: int(os.getenv("TP_PIPS", "60"))
    )
    magic_number: int = 202600

    # Strategy evaluation window (number of bars used for win-rate back-scan)
    eval_bars: int = Field(
        default_factory=lambda: int(os.getenv("EVAL_BARS", "200"))
    )
    # How often (seconds) to re-rank strategies
    rank_interval_seconds: int = Field(
        default_factory=lambda: int(os.getenv("RANK_INTERVAL_SECONDS", "300"))
    )
    # Minimum win-rate (0–1) to allow a strategy to trade
    min_win_rate: float = Field(
        default_factory=lambda: float(os.getenv("MIN_WIN_RATE", "0.50"))
    )


class AppConfig(BaseModel):
    mt5: MT5Config = Field(default_factory=MT5Config)
    trading: TradingConfig = Field(default_factory=TradingConfig)
    log_level: str = Field(
        default_factory=lambda: os.getenv("LOG_LEVEL", "INFO")
    )
    data_dir: Path = Field(
        default_factory=lambda: Path(os.getenv("DATA_DIR", "data"))
    )


# Module-level singleton
config = AppConfig()
