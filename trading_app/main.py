"""
Main entry point — CLI for the Automated Trading App.

Commands
--------
  trade     — start live trading loop with dashboard
  backtest  — run a quick backtest on historical data
  rank      — evaluate and display strategy rankings without trading
  demo      — trade in mock / paper mode (no real MT5 needed)
"""
from __future__ import annotations

import logging
import signal
import sys
import threading
from pathlib import Path
from typing import List, Optional

import typer
from rich.console import Console

from trading_app.config.settings import AppConfig, config as default_config
from trading_app.core.mt5_connector import create_connector
from trading_app.core.strategy_evaluator import StrategyEvaluator
from trading_app.core.trading_engine import TradingEngine
from trading_app.strategies.registry import build_all_strategies
from trading_app.utils.logger import setup_logging

app = typer.Typer(
    name="trading-bot",
    help="Automated trading bot with adaptive strategy selection via MT5.",
    add_completion=False,
)
console = Console()


def _get_config(mock: bool = False) -> AppConfig:
    cfg = default_config.model_copy(deep=True)
    if mock:
        cfg.mt5.use_mock = True
    return cfg


# --------------------------------------------------------------------------- #
#  trade                                                                       #
# --------------------------------------------------------------------------- #
@app.command()
def trade(
    symbols: Optional[str] = typer.Option(
        None, "--symbols", "-s",
        help="Comma-separated symbols, e.g. EURUSD,XAUUSD (overrides .env)",
    ),
    timeframe: Optional[str] = typer.Option(
        None, "--timeframe", "-t",
        help="MT5 timeframe e.g. M15, H1 (overrides .env)",
    ),
    mock: bool = typer.Option(
        False, "--mock", help="Use mock connector (paper trading, no MT5 needed)"
    ),
    log_level: str = typer.Option("INFO", "--log-level"),
) -> None:
    """Start live trading with the adaptive strategy selector."""
    setup_logging(log_level, Path("logs/trading.log"))
    logger = logging.getLogger(__name__)

    cfg = _get_config(mock)
    if symbols:
        cfg.trading.symbols = [s.strip() for s in symbols.split(",")]
    if timeframe:
        cfg.trading.timeframe = timeframe.upper()

    console.print(f"\n[bold green]Starting trading bot[/bold green]  "
                  f"symbols={cfg.trading.symbols}  tf={cfg.trading.timeframe}  "
                  f"mock={'yes' if cfg.mt5.use_mock else 'no'}\n")

    connector = create_connector(cfg)
    engine = TradingEngine(config=cfg, connector=connector)

    # Set up dashboard in a background thread
    from trading_app.dashboard.display import Dashboard
    dashboard = Dashboard(connector, magic=cfg.trading.magic_number)
    engine.on_update = dashboard.update

    # Graceful shutdown
    def _shutdown(sig, frame):  # noqa: ANN001
        console.print("\n[yellow]Shutdown requested…[/yellow]")
        engine.stop()

    signal.signal(signal.SIGINT, _shutdown)
    signal.signal(signal.SIGTERM, _shutdown)

    # Run engine in a background thread; show dashboard on main thread
    engine_thread = threading.Thread(target=engine.start, daemon=True, name="engine")
    engine_thread.start()

    try:
        dashboard.run_live()
    except KeyboardInterrupt:
        engine.stop()

    engine_thread.join(timeout=10)
    console.print("[green]Bot stopped cleanly.[/green]")


# --------------------------------------------------------------------------- #
#  demo                                                                        #
# --------------------------------------------------------------------------- #
@app.command()
def demo(
    symbols: str = typer.Option(
        "EURUSD,GBPUSD,USDJPY,XAUUSD", "--symbols", "-s",
    ),
    timeframe: str = typer.Option("M15", "--timeframe", "-t"),
    log_level: str = typer.Option("INFO", "--log-level"),
) -> None:
    """Paper-trade using the mock connector (no MT5 installation required)."""
    ctx = typer.get_current_context()
    ctx.invoke(trade, symbols=symbols, timeframe=timeframe,
               mock=True, log_level=log_level)


# --------------------------------------------------------------------------- #
#  rank                                                                        #
# --------------------------------------------------------------------------- #
@app.command()
def rank(
    symbols: str = typer.Option(
        "EURUSD,GBPUSD,USDJPY,XAUUSD", "--symbols", "-s",
    ),
    timeframe: str = typer.Option("M15", "--timeframe", "-t"),
    bars: int = typer.Option(500, "--bars", "-b"),
    mock: bool = typer.Option(True, "--mock/--real"),
    top: int = typer.Option(10, "--top"),
    log_level: str = typer.Option("WARNING", "--log-level"),
) -> None:
    """Evaluate all strategies and display rankings (no live trading)."""
    setup_logging(log_level)
    cfg = _get_config(mock)
    cfg.trading.symbols = [s.strip() for s in symbols.split(",")]
    cfg.trading.timeframe = timeframe.upper()
    cfg.trading.eval_bars = bars

    connector = create_connector(cfg)
    if not connector.connect():
        console.print("[red]Could not connect to MT5.[/red]")
        raise typer.Exit(1)

    symbol_list = cfg.trading.symbols
    console.print(f"\nFetching {bars} bars for: [cyan]{', '.join(symbol_list)}[/cyan]  tf={timeframe}\n")

    ohlcv = {}
    for sym in symbol_list:
        df = connector.get_ohlcv(sym, cfg.trading.timeframe, bars)
        if df is not None:
            ohlcv[sym] = df

    strategies = build_all_strategies()
    evaluator = StrategyEvaluator(
        strategies=strategies,
        min_win_rate=0.0,   # show all for ranking view
        sl_pips=cfg.trading.sl_pips,
        tp_pips=cfg.trading.tp_pips,
    )

    report = evaluator.evaluate(ohlcv, force=True)
    connector.disconnect()

    from trading_app.dashboard.display import _make_strategy_panel
    from rich import print as rprint
    rprint(_make_strategy_panel(report))

    if report.best:
        console.print(
            f"\n[bold green]Best strategy:[/bold green] "
            f"[cyan]{report.best.strategy.name}[/cyan] on [yellow]{report.best.symbol}[/yellow]  "
            f"win={report.best.win_rate * 100:.1f}%  "
            f"PF={report.best.profit_factor:.2f}  "
            f"score={report.best.score:.3f}"
        )


# --------------------------------------------------------------------------- #
#  backtest                                                                    #
# --------------------------------------------------------------------------- #
@app.command()
def backtest(
    strategy_name: str = typer.Argument(help="Strategy name e.g. RSI, MACD, EMACrossover"),
    symbol: str = typer.Option("EURUSD", "--symbol"),
    timeframe: str = typer.Option("M15", "--timeframe"),
    bars: int = typer.Option(1000, "--bars"),
    sl: int = typer.Option(30, "--sl"),
    tp: int = typer.Option(60, "--tp"),
    mock: bool = typer.Option(True, "--mock/--real"),
    log_level: str = typer.Option("WARNING", "--log-level"),
) -> None:
    """Run a standalone backtest for a single strategy."""
    setup_logging(log_level)
    cfg = _get_config(mock)

    from trading_app.strategies.registry import STRATEGY_MAP
    from trading_app.core.backtester import backtest_strategy

    if strategy_name not in STRATEGY_MAP:
        console.print(
            f"[red]Unknown strategy: {strategy_name}[/red]\n"
            f"Available: {', '.join(STRATEGY_MAP)}"
        )
        raise typer.Exit(1)

    connector = create_connector(cfg)
    connector.connect()
    df = connector.get_ohlcv(symbol, timeframe, bars)
    connector.disconnect()

    if df is None or df.empty:
        console.print("[red]No data received.[/red]")
        raise typer.Exit(1)

    strategy_cls = STRATEGY_MAP[strategy_name]
    strategy = strategy_cls()

    console.print(
        f"\nBacktesting [cyan]{strategy_name}[/cyan] on [yellow]{symbol}[/yellow]  "
        f"tf={timeframe}  bars={bars}  SL={sl}p  TP={tp}p\n"
    )

    result = backtest_strategy(strategy, df, symbol, sl_pips=sl, tp_pips=tp)

    from rich.table import Table
    from rich import box as rbox
    t = Table(box=rbox.ROUNDED, title=f"Backtest: {strategy_name} / {symbol}")
    t.add_column("Metric", style="dim")
    t.add_column("Value", style="bold")

    t.add_row("Total Trades", str(result.total_trades))
    t.add_row("Wins", str(result.wins))
    t.add_row("Losses", str(result.losses))

    win_color = "bright_green" if result.win_rate >= 0.5 else "red"
    t.add_row("Win Rate", f"[{win_color}]{result.win_rate * 100:.1f}%[/{win_color}]")
    t.add_row("Avg Win (pips)", f"{result.avg_win_pips:.1f}")
    t.add_row("Avg Loss (pips)", f"{result.avg_loss_pips:.1f}")
    t.add_row("Profit Factor",
              f"[green]{result.profit_factor:.2f}[/green]" if result.profit_factor >= 1 else
              f"[red]{result.profit_factor:.2f}[/red]")
    t.add_row("Max Drawdown (pips)", f"{result.max_drawdown_pips:.1f}")

    console.print(t)


if __name__ == "__main__":
    app()
