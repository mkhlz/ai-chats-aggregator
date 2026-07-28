"""
Module: main.py
Description: CLI entry point for running the ai-chats-aggregator multi-domain ensemble.
"""

import argparse
import logging
import time
import sys
from typing import Dict
from rich.console import Console
from rich.table import Table
from rich.panel import Panel

from config import get_config
from db.manager import DatabaseManager
from core.orchestrator import MonitorOrchestrator

console = Console()


def setup_logging(log_level: str) -> None:
    """Configure structured logging for stdout."""
    numeric_level = getattr(logging, log_level.upper(), logging.INFO)
    logging.basicConfig(
        level=numeric_level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )


def print_stats(db_manager: DatabaseManager) -> None:
    """Print database statistics formatted as Rich tables."""
    total = db_manager.get_total_count()
    by_platform = db_manager.get_stats_by_platform()
    by_aggregator = db_manager.get_stats_by_aggregator()

    console.print(Panel.fit(f"[bold green]Total Archived AI Chat Links: {total}[/bold green]", title="Archive Overview"))

    table_plat = Table(title="By AI Platform")
    table_plat.add_column("AI Platform", style="cyan", justify="left")
    table_plat.add_column("Unique Links", style="magenta", justify="right")
    for plat, count in sorted(by_platform.items(), key=lambda x: x[1], reverse=True):
        table_plat.add_row(plat, str(count))
    console.print(table_plat)

    table_agg = Table(title="By Source Aggregator")
    table_agg.add_column("Source Aggregator", style="cyan", justify="left")
    table_agg.add_column("Unique Links", style="magenta", justify="right")
    for agg, count in sorted(by_aggregator.items(), key=lambda x: x[1], reverse=True):
        table_agg.add_row(agg, str(count))
    console.print(table_agg)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="ai-chats-aggregator — Enterprise Multi-Domain AI Link Scraper"
    )
    parser.add_argument(
        "--once",
        action="store_true",
        help="Run a single scraping cycle across all enabled monitors and exit.",
    )
    parser.add_argument(
        "--stats",
        action="store_true",
        help="Print archive database statistics and exit.",
    )
    parser.add_argument(
        "--backfill",
        action="store_true",
        help="Fetch and populate metadata for existing records where metadata is NULL.",
    )
    parser.add_argument(
        "--db-path",
        type=str,
        default=None,
        help="Override default SQLite database file path.",
    )
    parser.add_argument(
        "--log-level",
        type=str,
        default=None,
        help="Logging level (DEBUG, INFO, WARNING, ERROR).",
    )
    args = parser.parse_args()

    config = get_config()
    log_level = args.log_level or config.log_level
    setup_logging(log_level)

    db_path = args.db_path or config.database_path
    db_manager = DatabaseManager(db_path=db_path)

    if args.stats:
        print_stats(db_manager)
        return

    orchestrator = MonitorOrchestrator(db_manager=db_manager)
    if args.backfill:
        console.print("[cyan]Backfilling metadata for existing records...[/cyan]")
        updated = orchestrator.backfill_null_metadata()
        console.print(f"[bold green]Backfilled metadata for {updated} records.[/bold green]")
        return
    monitors = orchestrator.discover_monitors()

    if not monitors:
        console.print("[bold red]No monitors discovered or enabled. Exiting.[/bold red]")
        sys.exit(1)

    console.print(
        f"[bold green]Started ai-chats-aggregator with {len(monitors)} active monitors:"
        f" {', '.join(m.name for m in monitors)}[/bold green]"
    )

    try:
        if args.once:
            console.print("[cyan]Running single cycle across all monitors...[/cyan]")
            cycle_results = orchestrator.run_cycle()
            console.print("[green]Cycle complete.[/green]")
            for name, count in cycle_results.items():
                console.print(f"  • {name}: [bold magenta]+{count}[/bold magenta] new unique links")
            print_stats(db_manager)
        else:
            console.print(
                f"[cyan]Entering continuous polling loop (interval:"
                f" {config.poll_interval_seconds}s)... Press Ctrl+C to stop.[/cyan]"
            )
            while True:
                cycle_results = orchestrator.run_cycle()
                total_new = sum(cycle_results.values())
                if total_new > 0:
                    console.print(
                        f"[bold green]Cycle complete. Added {total_new} new unique AI share"
                        " links![/bold green]"
                    )
                time.sleep(config.poll_interval_seconds)
    except KeyboardInterrupt:
        console.print("\n[yellow]Shutdown signal received. Closing monitors...[/yellow]")
    finally:
        orchestrator.shutdown_all()
        console.print("[bold green]Goodbye![/bold green]")


if __name__ == "__main__":
    main()
