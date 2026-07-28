"""
Module: db/schema.py
Description: Defines the SQLite database schema and the SharedLink data model with rich temporal metadata.
"""

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Optional


@dataclass
class SharedLink:
    """
    Represents an extracted AI chat share link along with source attribution and temporal metadata.
    """

    ai_platform: str
    chat_uuid: str
    canonical_url: str
    source_aggregator: str
    source_url: str
    raw_url: str = ""
    author: Optional[str] = None
    chat_title: Optional[str] = None
    model_name: Optional[str] = None
    chat_created_at: Optional[str] = None
    chat_updated_at: Optional[str] = None
    post_created_at: Optional[str] = None
    discovered_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )
    updated_at: Optional[str] = None


CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS shared_links (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ai_platform TEXT NOT NULL,
    chat_uuid TEXT NOT NULL UNIQUE,
    canonical_url TEXT NOT NULL,
    raw_url TEXT,
    source_aggregator TEXT NOT NULL,
    source_url TEXT NOT NULL,
    author TEXT,
    chat_title TEXT,
    model_name TEXT,
    chat_created_at DATETIME,
    chat_updated_at DATETIME,
    post_created_at DATETIME,
    discovered_at DATETIME DEFAULT CURRENT_TIMESTAMP,
    updated_at DATETIME
);
CREATE INDEX IF NOT EXISTS idx_platform ON shared_links(ai_platform);
CREATE INDEX IF NOT EXISTS idx_source ON shared_links(source_aggregator);
CREATE INDEX IF NOT EXISTS idx_discovered ON shared_links(discovered_at);
"""
