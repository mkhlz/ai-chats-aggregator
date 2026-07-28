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
        "--backfill-hn",
        action="store_true",
        help="Retrospectively harvest 2,400+ historical AI chat links from Hacker News via Algolia Search API.",
    )
    parser.add_argument(
        "--historical",
        action="store_true",
        help="Retrospectively harvest historical AI chat links from since-year (default 2022) till date across all monitors.",
    )
    parser.add_argument(
        "--since-year",
        type=int,
        default=2022,
        help="Start year for historical harvesting (default: 2022).",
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
    if args.backfill_hn:
        console.print("[cyan]Harvesting historical AI chat links from Hacker News (Algolia API)...[/cyan]")
        from monitors.hacker_news import HackerNewsMonitor
        hn_monitor = HackerNewsMonitor()
        links = hn_monitor.fetch_historical(since_year=2022)
        console.print(f"[bold green]Discovered {len(links)} historical links from Hacker News![/bold green]")
        inserted_count = db_manager.insert_links_batch(links)
        console.print(f"[bold magenta]Inserted {inserted_count} new unique historical records![/bold magenta]")
        if inserted_count > 0:
            orchestrator.backfill_null_metadata()
        print_stats(db_manager)
        return
    if args.historical:
        console.print(f"[cyan]Harvesting historical AI chat links from {args.since_year} till date across all monitors...[/cyan]")
        monitors = orchestrator.discover_monitors()
        total_inserted = 0
        for monitor in monitors:
            console.print(f"  • Harvesting historical data from [bold cyan]{monitor.name}[/bold cyan]...")
            try:
                links = monitor.fetch_historical(since_year=args.since_year)
                inserted_count = db_manager.insert_links_batch(links)
                console.print(f"    -> [bold green]Discovered {len(links)} links, inserted {inserted_count} new unique records[/bold green]")
                total_inserted += inserted_count
            except Exception as e:
                console.print(f"    -> [red]Failed historical harvest for {monitor.name}: {e}[/red]")

        console.print(f"[bold magenta]Total new unique historical records inserted across all monitors: {total_inserted}[/bold magenta]")
        if total_inserted > 0:
            console.print("[cyan]Enriching metadata for newly discovered historical records...[/cyan]")
            orchestrator.backfill_null_metadata()
        print_stats(db_manager)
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
