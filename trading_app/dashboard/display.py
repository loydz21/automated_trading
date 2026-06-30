"""
Rich terminal dashboard for the trading app.
Displays live stats, current rankings, open positions, and account info.
"""
from __future__ import annotations

import threading
from datetime import datetime, timezone
from typing import List, Optional

from rich import box
from rich.columns import Columns
from rich.console import Console
from rich.layout import Layout
from rich.live import Live
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from trading_app.core.mt5_connector import AccountInfo, MockMT5Connector, OpenPosition, RealMT5Connector
from trading_app.core.strategy_evaluator import EvaluationReport
from trading_app.core.trading_engine import EngineStats

console = Console()


def _make_header(stats: EngineStats) -> Panel:
    now = datetime.now(tz=timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    runtime = datetime.now(tz=timezone.utc) - stats.start_time
    h, rem = divmod(int(runtime.total_seconds()), 3600)
    m, s = divmod(rem, 60)

    text = Text()
    text.append("  AUTOMATED TRADING BOT  ", style="bold white on blue")
    text.append(f"   {now}   ", style="dim")
    text.append(f"Uptime: {h:02d}:{m:02d}:{s:02d}  ", style="cyan")
    text.append(f"Cycles: {stats.cycles}  ", style="green")
    text.append(f"Orders: {stats.orders_placed}  ", style="bright_green")
    text.append(f"Errors: {stats.errors}", style="red" if stats.errors else "dim")
    return Panel(text, box=box.DOUBLE_EDGE, style="blue")


def _make_account_panel(account: Optional[AccountInfo]) -> Panel:
    if account is None:
        return Panel("[dim]No account data[/dim]", title="Account", box=box.ROUNDED)

    t = Table(box=None, show_header=False, padding=(0, 1))
    t.add_column("key", style="dim", width=14)
    t.add_column("value", style="bold")

    profit_color = "bright_green" if account.profit >= 0 else "red"
    t.add_row("Login", str(account.login))
    t.add_row("Balance", f"[white]{account.balance:,.2f} {account.currency}[/white]")
    t.add_row("Equity", f"[white]{account.equity:,.2f} {account.currency}[/white]")
    t.add_row("Free Margin", f"{account.free_margin:,.2f}")
    t.add_row("Floating P&L", f"[{profit_color}]{account.profit:+.2f} {account.currency}[/{profit_color}]")
    t.add_row("Leverage", f"1:{account.leverage}")
    return Panel(t, title="[bold]Account[/bold]", box=box.ROUNDED, border_style="green")


def _make_strategy_panel(report: Optional[EvaluationReport]) -> Panel:
    if report is None or not report.rankings:
        return Panel("[dim]Evaluation pending…[/dim]", title="Strategy Rankings",
                     box=box.ROUNDED)

    t = Table(box=box.SIMPLE_HEAD, show_header=True, header_style="bold magenta")
    t.add_column("#", width=3)
    t.add_column("Strategy", min_width=18)
    t.add_column("Symbol", width=8)
    t.add_column("Win %", justify="right", width=7)
    t.add_column("PF", justify="right", width=6)
    t.add_column("Trades", justify="right", width=7)
    t.add_column("Score", justify="right", width=6)

    for i, r in enumerate(report.rankings[:10], 1):
        win_color = "bright_green" if r.win_rate >= 0.60 else "yellow" if r.win_rate >= 0.50 else "red"
        is_best = "★ " if r == report.best else "  "
        t.add_row(
            f"{i}",
            f"[bold]{is_best}{r.strategy.name}[/bold]",
            r.symbol,
            f"[{win_color}]{r.win_rate * 100:.1f}%[/{win_color}]",
            f"{r.profit_factor:.2f}",
            str(r.total_trades),
            f"{r.score:.3f}",
        )

    ts = datetime.fromtimestamp(report.timestamp, tz=timezone.utc).strftime("%H:%M:%S")
    return Panel(t, title=f"[bold]Strategy Rankings[/bold]  [dim](eval @ {ts})[/dim]",
                 box=box.ROUNDED, border_style="magenta")


def _make_positions_panel(positions: List[OpenPosition]) -> Panel:
    if not positions:
        return Panel("[dim]No open positions[/dim]", title="Open Positions",
                     box=box.ROUNDED)

    t = Table(box=box.SIMPLE_HEAD, show_header=True, header_style="bold cyan")
    t.add_column("Ticket", width=8)
    t.add_column("Symbol", width=8)
    t.add_column("Side", width=5)
    t.add_column("Lots", justify="right", width=6)
    t.add_column("Open @", justify="right", width=10)
    t.add_column("SL", justify="right", width=10)
    t.add_column("TP", justify="right", width=10)
    t.add_column("P&L", justify="right", width=10)

    for p in positions:
        side_color = "bright_green" if p.side == "buy" else "red"
        pnl_color = "bright_green" if p.profit >= 0 else "red"
        t.add_row(
            str(p.ticket),
            p.symbol,
            f"[{side_color}]{p.side.upper()}[/{side_color}]",
            f"{p.volume:.2f}",
            f"{p.open_price:.5f}",
            f"{p.sl:.5f}",
            f"{p.tp:.5f}",
            f"[{pnl_color}]{p.profit:+.2f}[/{pnl_color}]",
        )

    return Panel(t, title="[bold]Open Positions[/bold]", box=box.ROUNDED,
                 border_style="cyan")


def _make_engine_stats_panel(stats: EngineStats,
                              report: Optional[EvaluationReport]) -> Panel:
    t = Table(box=None, show_header=False, padding=(0, 1))
    t.add_column("key", style="dim", width=20)
    t.add_column("value", style="bold")

    best_str = "—"
    if report and report.best:
        best_str = (f"{report.best.strategy.name} / {report.best.symbol}  "
                    f"({report.best.win_rate * 100:.1f}%)")

    last_eval = (stats.last_evaluation.strftime("%H:%M:%S")
                 if stats.last_evaluation else "—")

    t.add_row("Active Strategy", best_str)
    t.add_row("Orders Placed", str(stats.orders_placed))
    t.add_row("Orders Rejected", str(stats.orders_rejected))
    t.add_row("Errors", str(stats.errors))
    t.add_row("Last Evaluation", last_eval)
    t.add_row("Qualifying Strats",
              str(len(report.rankings)) if report else "—")

    return Panel(t, title="[bold]Engine Stats[/bold]", box=box.ROUNDED,
                 border_style="yellow")


class Dashboard:
    """Live Rich dashboard that refreshes every second."""

    def __init__(self, connector: RealMT5Connector | MockMT5Connector, magic: int = 202600):
        self.connector = connector
        self.magic = magic
        self._stats: EngineStats = EngineStats()
        self._report: Optional[EvaluationReport] = None
        self._lock = threading.Lock()

    def update(self, stats: EngineStats, report: Optional[EvaluationReport]) -> None:
        with self._lock:
            self._stats = stats
            self._report = report

    def _render(self) -> Layout:
        with self._lock:
            stats = self._stats
            report = self._report

        account = self.connector.get_account_info()
        positions = self.connector.get_open_positions(self.magic)

        layout = Layout()
        layout.split_column(
            Layout(name="header", size=3),
            Layout(name="top", size=12),
            Layout(name="rankings"),
            Layout(name="positions", size=10),
        )
        layout["header"].update(_make_header(stats))
        layout["top"].split_row(
            Layout(_make_account_panel(account), name="account"),
            Layout(_make_engine_stats_panel(stats, report), name="engine"),
        )
        layout["rankings"].update(_make_strategy_panel(report))
        layout["positions"].update(_make_positions_panel(positions))
        return layout

    def run_live(self, refresh_per_second: int = 1) -> None:
        with Live(self._render(), console=console, refresh_per_second=refresh_per_second,
                  screen=True) as live:
            while True:
                live.update(self._render())
                import time
                time.sleep(1 / refresh_per_second)
