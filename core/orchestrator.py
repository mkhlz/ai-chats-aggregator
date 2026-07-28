"""
Module: core/orchestrator.py
Description: Parallel execution engine and dynamic monitor plugin discovery.
"""

import importlib
import inspect
import logging
import os
import pkgutil
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import List, Dict, Type
from core.base_monitor import BaseMonitor
from core.metadata_fetcher import MetadataFetcher
from db.manager import DatabaseManager
from config import get_config

logger = logging.getLogger(__name__)


class MonitorOrchestrator:
    """
    Orchestrates dynamic discovery and concurrent execution of domain monitors.
    """

    def __init__(self, db_manager: DatabaseManager):
        self.config = get_config()
        self.db_manager = db_manager
        self.metadata_fetcher = MetadataFetcher()
        self.monitors: List[BaseMonitor] = []

    def discover_monitors(self, package_name: str = "monitors") -> List[BaseMonitor]:
        """
        Dynamically discover and instantiate all BaseMonitor subclasses in the monitors/ package.
        """
        discovered: List[BaseMonitor] = []
        try:
            package = importlib.import_module(package_name)
        except ImportError as e:
            logger.error(f"Failed to import package '{package_name}': {e}")
            return discovered

        package_path = getattr(package, "__path__", None)
        if not package_path:
            logger.error(f"Package '{package_name}' has no __path__ attribute.")
            return discovered

        for _, module_name, is_pkg in pkgutil.iter_modules(package_path):
            if is_pkg:
                continue
            full_module_name = f"{package_name}.{module_name}"
            try:
                module = importlib.import_module(full_module_name)
                for attr_name in dir(module):
                    attr = getattr(module, attr_name)
                    if (
                        inspect.isclass(attr)
                        and issubclass(attr, BaseMonitor)
                        and attr is not BaseMonitor
                    ):
                        try:
                            # Instantiate monitor to inspect name property
                            instance = attr()
                            if self.config.is_monitor_enabled(instance.name):
                                discovered.append(instance)
                                logger.info(
                                    f"Registered monitor plugin: '{instance.name}' from"
                                    f" {full_module_name}"
                                )
                            else:
                                logger.debug(
                                    f"Monitor '{instance.name}' disabled in configuration."
                                )
                                instance.shutdown()
                        except Exception as instantiate_err:
                            logger.error(
                                f"Failed to instantiate monitor class {attr_name} in"
                                f" {full_module_name}: {instantiate_err}"
                            )
            except Exception as import_err:
                logger.error(
                                f"Error importing monitor module '{full_module_name}': {import_err}"
                            )

        self.monitors = discovered
        return discovered

    def run_cycle(self) -> Dict[str, int]:
        """
        Execute one complete scraping cycle across all active monitors in parallel.
        
        Returns:
            Dictionary mapping monitor name to count of newly discovered links.
        """
        if not self.monitors:
            logger.warning("No enabled monitors to execute.")
            return {}

        results: Dict[str, int] = {m.name: 0 for m in self.monitors}

        with ThreadPoolExecutor(max_workers=max(len(self.monitors), 4)) as executor:
            future_to_monitor = {
                executor.submit(monitor.execute_step): monitor
                for monitor in self.monitors
            }

            for future in as_completed(future_to_monitor):
                monitor = future_to_monitor[future]
                try:
                    links = future.result()
                    if links:
                        self.db_manager.update_null_metadata_batch(links)
                        new_links = self.db_manager.filter_new_links(links)
                        if new_links:
                            self.metadata_fetcher.enrich_links(new_links)
                            inserted_count = self.db_manager.insert_links_batch(
                                new_links
                            )
                        else:
                            inserted_count = 0
                        results[monitor.name] = inserted_count
                        logger.info(
                            f"[{monitor.name}] Found {len(links)} links, inserted"
                            f" {inserted_count} new unique records."
                        )
                except Exception as exc:
                    logger.error(f"[{monitor.name}] Unhandled error in cycle: {exc}")

        return results

    def backfill_null_metadata(self) -> int:
        """
        Fetches metadata for any rows in the database that currently have NULL chat_title.
        """
        from db.schema import SharedLink

        with self.db_manager.get_connection() as conn:
            rows = conn.execute(
                "SELECT * FROM shared_links WHERE chat_title IS NULL OR chat_created_at IS NULL"
            ).fetchall()
        if not rows:
            logger.info("No NULL metadata rows found to backfill.")
            return 0

        links = [
            SharedLink(
                ai_platform=row["ai_platform"],
                chat_uuid=row["chat_uuid"],
                canonical_url=row["canonical_url"],
                source_aggregator=row["source_aggregator"],
                source_url=row["source_url"],
                raw_url=row["raw_url"],
                author=row["author"],
                post_created_at=row["post_created_at"],
            )
            for row in rows
        ]
        logger.info(f"Backfilling metadata for {len(links)} existing records...")
        self.metadata_fetcher.enrich_links(links)
        updated = self.db_manager.update_null_metadata_batch(links)
        logger.info(f"Backfill complete. Updated {updated} records.")
        return updated

    def shutdown_all(self) -> None:
        """Shutdown all registered monitors cleanly."""
        for monitor in self.monitors:
            try:
                monitor.shutdown()
            except Exception as e:
                logger.warning(f"Error shutting down monitor '{monitor.name}': {e}")
