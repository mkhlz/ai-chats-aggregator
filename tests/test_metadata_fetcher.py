"""
Module: tests/test_metadata_fetcher.py
Description: Unit tests for MetadataFetcher temporal metadata extraction and HTML/JSON parsing.
"""

from unittest.mock import patch, MagicMock
import pytest
from core.metadata_fetcher import MetadataFetcher, ExtractedMetadata
from db.schema import SharedLink


def test_convert_timestamp():
    fetcher = MetadataFetcher()

    # Second epoch
    iso_sec = fetcher._convert_timestamp(1710000000)
    assert iso_sec is not None
    assert "2024-03" in iso_sec

    # Millisecond epoch
    iso_ms = fetcher._convert_timestamp(1710000000000)
    assert iso_ms is not None
    assert "2024-03" in iso_ms

    # Already ISO string
    iso_str = fetcher._convert_timestamp("2024-03-01T12:00:00Z")
    assert iso_str == "2024-03-01T12:00:00Z"


@patch("core.metadata_fetcher.requests.get")
def test_fetch_metadata_chatgpt(mock_get):
    html_content = """
    <html>
        <head>
            <meta property="og:title" content="Python Regex Help">
        </head>
        <body>
            <script id="__NEXT_DATA__" type="application/json">
            {"props": {"pageProps": {"create_time": 1710000000, "update_time": 1710003600, "default_model_slug": "gpt-4o"}}}
            </script>
        </body>
    </html>
    """
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.text = html_content
    mock_get.return_value = mock_resp

    fetcher = MetadataFetcher()
    meta = fetcher.fetch_metadata("https://chatgpt.com/share/test-uuid", "ChatGPT")

    assert meta.chat_title == "Python Regex Help"
    assert meta.model_name == "gpt-4o"
    assert meta.chat_created_at is not None
    assert meta.chat_updated_at is not None
    assert "2024-03" in meta.chat_created_at


@patch("core.metadata_fetcher.requests.get")
def test_enrich_link(mock_get):
    html_content = """
    <html>
        <head><title>Claude Code Discussion</title></head>
        <body>
            <script>{"created_at": "2024-05-10T14:30:00Z", "model": "claude-3-5-sonnet"}</script>
        </body>
    </html>
    """
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.text = html_content
    mock_get.return_value = mock_resp

    fetcher = MetadataFetcher()
    link = SharedLink(
        ai_platform="Claude",
        chat_uuid="test-claude-uuid",
        canonical_url="https://claude.ai/share/test-claude-uuid",
        source_aggregator="reddit",
        source_url="https://reddit.com/r/ClaudeAI",
    )

    enriched = fetcher.enrich_link(link)
    assert enriched.chat_title == "Claude Code Discussion"
    assert enriched.model_name == "claude-3-5-sonnet"
    assert enriched.chat_created_at == "2024-05-10T14:30:00Z"
