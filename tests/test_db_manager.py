"""
Module: tests/test_db_manager.py
Description: Unit tests for DatabaseManager SQLite schema and deduplication.
"""

import os
import pytest
from db.manager import DatabaseManager
from db.schema import SharedLink


@pytest.fixture
def temp_db(tmp_path):
    db_file = str(tmp_path / "test_ai_links.db")
    db_mgr = DatabaseManager(db_path=db_file)
    yield db_mgr


def test_insert_single_link(temp_db):
    link = SharedLink(
        ai_platform="Claude",
        chat_uuid="11111111-2222-3333-4444-555555555555",
        canonical_url="https://claude.ai/share/11111111-2222-3333-4444-555555555555",
        source_aggregator="hacker_news",
        source_url="https://news.ycombinator.com/item?id=1000",
        author="testuser",
    )
    assert temp_db.insert_link(link) is True
    assert temp_db.get_total_count() == 1


def test_insert_duplicate_link(temp_db):
    link1 = SharedLink(
        ai_platform="Claude",
        chat_uuid="11111111-2222-3333-4444-555555555555",
        canonical_url="https://claude.ai/share/11111111-2222-3333-4444-555555555555",
        source_aggregator="hacker_news",
        source_url="https://news.ycombinator.com/item?id=1000",
        author="testuser1",
    )
    link2 = SharedLink(
        ai_platform="Claude",
        chat_uuid="11111111-2222-3333-4444-555555555555",
        canonical_url="https://claude.ai/share/11111111-2222-3333-4444-555555555555",
        source_aggregator="reddit",
        source_url="https://reddit.com/r/ChatGPT",
        author="testuser2",
    )
    assert temp_db.insert_link(link1) is True
    assert temp_db.insert_link(link2) is False  # Duplicate UUID ignored
    assert temp_db.get_total_count() == 1


def test_batch_insert(temp_db):
    links = [
        SharedLink(
            ai_platform="Claude",
            chat_uuid="11111111-2222-3333-4444-555555555555",
            canonical_url="https://claude.ai/share/11111111-2222-3333-4444-555555555555",
            source_aggregator="hacker_news",
            source_url="https://news.ycombinator.com/item?id=1000",
        ),
        SharedLink(
            ai_platform="ChatGPT",
            chat_uuid="22222222-3333-4444-5555-666666666666",
            canonical_url="https://chatgpt.com/share/22222222-3333-4444-5555-666666666666",
            source_aggregator="github",
            source_url="https://github.com/issue/1",
        ),
        SharedLink(
            ai_platform="Claude",
            chat_uuid="11111111-2222-3333-4444-555555555555",  # Duplicate
            canonical_url="https://claude.ai/share/11111111-2222-3333-4444-555555555555",
            source_aggregator="reddit",
            source_url="https://reddit.com/r/test",
        ),
    ]
    inserted = temp_db.insert_links_batch(links)
    assert inserted == 2
    assert temp_db.get_total_count() == 2
    stats_plat = temp_db.get_stats_by_platform()
    assert stats_plat["Claude"] == 1
    assert stats_plat["ChatGPT"] == 1


def test_insert_link_with_metadata(temp_db):
    link = SharedLink(
        ai_platform="ChatGPT",
        chat_uuid="99999999-8888-7777-6666-555555555555",
        canonical_url="https://chatgpt.com/share/99999999-8888-7777-6666-555555555555",
        source_aggregator="github",
        source_url="https://github.com/issue/42",
        author="devuser",
        chat_title="Regex Error Fix",
        model_name="gpt-4o",
        chat_created_at="2024-03-01T10:00:00+00:00",
        chat_updated_at="2024-03-01T11:30:00+00:00",
        post_created_at="2024-03-01T12:00:00+00:00",
    )
    assert temp_db.insert_link(link) is True

    with temp_db.get_connection() as conn:
        row = conn.execute(
            "SELECT chat_title, model_name, chat_created_at, chat_updated_at, post_created_at FROM shared_links WHERE chat_uuid = ?",
            (link.chat_uuid,),
        ).fetchone()
        assert row["chat_title"] == "Regex Error Fix"
        assert row["model_name"] == "gpt-4o"
        assert row["chat_created_at"] == "2024-03-01T10:00:00+00:00"
        assert row["chat_updated_at"] == "2024-03-01T11:30:00+00:00"
        assert row["post_created_at"] == "2024-03-01T12:00:00+00:00"


def test_auto_migration_for_legacy_db(tmp_path):
    import sqlite3

    db_file = str(tmp_path / "legacy_ai_links.db")
    conn = sqlite3.connect(db_file)
    conn.execute(
        """
        CREATE TABLE shared_links (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ai_platform TEXT NOT NULL,
            chat_uuid TEXT NOT NULL UNIQUE,
            canonical_url TEXT NOT NULL,
            source_aggregator TEXT NOT NULL,
            source_url TEXT NOT NULL
        );
    """
    )
    conn.execute(
        """
        INSERT INTO shared_links (ai_platform, chat_uuid, canonical_url, source_aggregator, source_url)
        VALUES ('ChatGPT', 'old-uuid-1234', 'https://chatgpt.com/share/old-uuid-1234', 'reddit', 'https://reddit.com/r/test')
    """
    )
    conn.commit()
    conn.close()

    # Initializing DatabaseManager should automatically run migrations and add missing columns including updated_at
    db_mgr = DatabaseManager(db_path=db_file)

    link_update = SharedLink(
        ai_platform="ChatGPT",
        chat_uuid="old-uuid-1234",
        canonical_url="https://chatgpt.com/share/old-uuid-1234",
        source_aggregator="reddit",
        source_url="https://reddit.com/r/test",
        chat_title="Backfilled Title",
        model_name="gpt-4",
    )

    updated_count = db_mgr.update_null_metadata_batch([link_update])
    assert updated_count == 1

    with db_mgr.get_connection() as conn:
        row = conn.execute(
            "SELECT chat_title, model_name, updated_at FROM shared_links WHERE chat_uuid = ?",
            ("old-uuid-1234",),
        ).fetchone()
        assert row["chat_title"] == "Backfilled Title"
        assert row["model_name"] == "gpt-4"
        assert row["updated_at"] is not None

