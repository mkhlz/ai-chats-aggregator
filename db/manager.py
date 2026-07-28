"""
Module: db/manager.py
Description: SQLite Database Manager with connection pooling, deduplication, and automatic schema migrations.
"""

import logging
import sqlite3
from contextlib import contextmanager
from typing import Any, Dict, List, Optional
from db.schema import CREATE_TABLE_SQL, SharedLink

logger = logging.getLogger(__name__)


class DatabaseManager:
    """
    Manages SQLite database connections, schema initialization, auto-migrations, and transactional operations.
    """

    def __init__(self, db_path: str = "ai_links.db") -> None:
        self.db_path = db_path
        self.init_db()

    @contextmanager
    def get_connection(self):
        conn = sqlite3.connect(self.db_path, timeout=30.0)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
        finally:
            conn.close()

    def init_db(self) -> None:
        """
        Initializes the database schema and applies any necessary table migrations.
        """
        with self.get_connection() as conn:
            with conn:
                conn.execute("PRAGMA journal_mode=WAL;")
                conn.execute("PRAGMA synchronous=NORMAL;")
            self._run_migrations(conn)
            with conn:
                conn.executescript(CREATE_TABLE_SQL)
            self._run_migrations(conn)

    def _run_migrations(self, conn: sqlite3.Connection) -> None:
        """
        Safely adds new columns to existing shared_links tables without data loss.
        """
        new_columns = [
            ("raw_url", "TEXT"),
            ("author", "TEXT"),
            ("chat_title", "TEXT"),
            ("model_name", "TEXT"),
            ("chat_created_at", "DATETIME"),
            ("chat_updated_at", "DATETIME"),
            ("post_created_at", "DATETIME"),
            ("discovered_at", "DATETIME"),
            ("updated_at", "DATETIME"),
        ]
        with conn:
            cursor = conn.cursor()
            for col_name, col_type in new_columns:
                try:
                    cursor.execute(
                        f"ALTER TABLE shared_links ADD COLUMN {col_name} {col_type}"
                    )
                except sqlite3.OperationalError:
                    # Column already exists
                    pass

    def insert_link(self, link: SharedLink) -> bool:
        """
        Inserts a single SharedLink into the database.
        Returns True if a new row was inserted, False if ignored due to duplicate UUID.
        """
        sql = """
            INSERT OR IGNORE INTO shared_links (
                ai_platform,
                chat_uuid,
                canonical_url,
                raw_url,
                source_aggregator,
                source_url,
                author,
                chat_title,
                model_name,
                chat_created_at,
                chat_updated_at,
                post_created_at,
                discovered_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """
        params = (
            link.ai_platform,
            link.chat_uuid,
            link.canonical_url,
            link.raw_url,
            link.source_aggregator,
            link.source_url,
            link.author,
            link.chat_title,
            link.model_name,
            link.chat_created_at,
            link.chat_updated_at,
            link.post_created_at,
            link.discovered_at,
        )
        with self.get_connection() as conn:
            with conn:
                cursor = conn.execute(sql, params)
                return cursor.rowcount > 0

    def insert_links_batch(self, links: List[SharedLink]) -> int:
        """
        Batch inserts multiple SharedLinks within a single transaction.
        Returns the count of newly inserted rows.
        """
        if not links:
            return 0

        sql = """
            INSERT OR IGNORE INTO shared_links (
                ai_platform,
                chat_uuid,
                canonical_url,
                raw_url,
                source_aggregator,
                source_url,
                author,
                chat_title,
                model_name,
                chat_created_at,
                chat_updated_at,
                post_created_at,
                discovered_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """
        records = [
            (
                l.ai_platform,
                l.chat_uuid,
                l.canonical_url,
                l.raw_url,
                l.source_aggregator,
                l.source_url,
                l.author,
                l.chat_title,
                l.model_name,
                l.chat_created_at,
                l.chat_updated_at,
                l.post_created_at,
                l.discovered_at,
            )
            for l in links
        ]
        with self.get_connection() as conn:
            with conn:
                cursor = conn.executemany(sql, records)
                return cursor.rowcount

    def filter_new_links(self, links: List[SharedLink]) -> List[SharedLink]:
        """
        Filters a list of SharedLink objects and returns only those whose chat_uuid
        is not already stored in the database.
        """
        if not links:
            return []
        existing_uuids = set()
        with self.get_connection() as conn:
            for i in range(0, len(links), 500):
                chunk = [l.chat_uuid for l in links[i : i + 500]]
                placeholders = ",".join(["?"] * len(chunk))
                sql = f"SELECT chat_uuid FROM shared_links WHERE chat_uuid IN ({placeholders})"
                rows = conn.execute(sql, chunk).fetchall()
                for row in rows:
                    existing_uuids.add(row["chat_uuid"])
        return [l for l in links if l.chat_uuid not in existing_uuids]

    def update_null_metadata_batch(self, links: List[SharedLink]) -> int:
        """
        Updates metadata columns (chat_title, model_name, timestamps, post_created_at)
        for existing records where those columns are currently NULL, and sets updated_at timestamp.
        """
        if not links:
            return 0
        sql = """
            UPDATE shared_links
            SET
                post_created_at = COALESCE(post_created_at, ?),
                chat_title = COALESCE(chat_title, ?),
                model_name = COALESCE(model_name, ?),
                chat_created_at = COALESCE(chat_created_at, ?),
                chat_updated_at = COALESCE(chat_updated_at, ?),
                updated_at = CURRENT_TIMESTAMP
            WHERE chat_uuid = ?
        """
        records = [
            (
                l.post_created_at,
                l.chat_title,
                l.model_name,
                l.chat_created_at,
                l.chat_updated_at,
                l.chat_uuid,
            )
            for l in links
        ]
        with self.get_connection() as conn:
            with conn:
                cursor = conn.executemany(sql, records)
                return cursor.rowcount

    def get_total_count(self) -> int:
        with self.get_connection() as conn:
            row = conn.execute("SELECT COUNT(*) as count FROM shared_links").fetchone()
            return row["count"] if row else 0

    def get_stats_by_platform(self) -> Dict[str, int]:
        sql = "SELECT ai_platform, COUNT(*) as count FROM shared_links GROUP BY ai_platform ORDER BY count DESC"
        with self.get_connection() as conn:
            rows = conn.execute(sql).fetchall()
            return {row["ai_platform"]: row["count"] for row in rows}

    def get_stats_by_aggregator(self) -> Dict[str, int]:
        sql = "SELECT source_aggregator, COUNT(*) as count FROM shared_links GROUP BY source_aggregator ORDER BY count DESC"
        with self.get_connection() as conn:
            rows = conn.execute(sql).fetchall()
            return {row["source_aggregator"]: row["count"] for row in rows}
