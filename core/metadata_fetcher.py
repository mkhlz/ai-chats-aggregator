"""
Module: core/metadata_fetcher.py
Description: Fetches temporal metadata (chat creation/update times, chat titles, and AI model names) from public AI share URLs.
"""

import json
import logging
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, List, Optional
import requests
from bs4 import BeautifulSoup
from db.schema import SharedLink

logger = logging.getLogger(__name__)


@dataclass
class ExtractedMetadata:
    chat_title: Optional[str] = None
    model_name: Optional[str] = None
    chat_created_at: Optional[str] = None
    chat_updated_at: Optional[str] = None


class MetadataFetcher:
    """
    Lightweight, asynchronous metadata fetcher for enriching AI chat share links.
    """

    def __init__(self, timeout: int = 8, max_workers: int = 5) -> None:
        self.timeout = timeout
        self.max_workers = max_workers
        self.headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        }

    def _convert_timestamp(self, val: Any) -> Optional[str]:
        """
        Converts either a Unix epoch number or an ISO string to an ISO-8601 UTC string.
        """
        if val is None:
            return None
        try:
            if isinstance(val, (int, float)):
                # If timestamp is in milliseconds
                if val > 1e11:
                    val = val / 1000.0
                return datetime.fromtimestamp(val, tz=timezone.utc).isoformat()
            if isinstance(val, str):
                if val.isdigit() or (val.replace(".", "", 1).isdigit() and val.count(".") == 1):
                    num = float(val)
                    if num > 1e11:
                        num = num / 1000.0
                    return datetime.fromtimestamp(num, tz=timezone.utc).isoformat()
                return val
        except Exception as e:
            logger.debug(f"Error converting timestamp '{val}': {e}")
        return None

    def fetch_metadata(self, url: str, platform: str) -> ExtractedMetadata:
        """
        Fetches HTML/JSON from the share URL and extracts chat title, model name, and timestamps.
        """
        meta = ExtractedMetadata()
        try:
            res = requests.get(url, headers=self.headers, timeout=self.timeout)
            if res.status_code != 200:
                return meta

            html = res.text
            soup = BeautifulSoup(html, "html.parser")

            # 1. Title extraction from OpenGraph or <title>
            og_title = soup.find("meta", property="og:title")
            if og_title and og_title.get("content"):
                title_val = og_title["content"].strip()
                if title_val and title_val.lower() not in ["chatgpt", "claude", "share link"]:
                    meta.chat_title = title_val

            if not meta.chat_title and soup.title and soup.title.string:
                title_val = soup.title.string.strip()
                if title_val and title_val.lower() not in ["chatgpt", "claude", "share link"]:
                    meta.chat_title = title_val

            # 2. Extract JSON payloads (__NEXT_DATA__ or script blocks)
            next_data = soup.find("script", id="__NEXT_DATA__")
            if next_data and next_data.string:
                try:
                    payload = json.loads(next_data.string)
                    props = str(payload)
                    # Use regex over stringified payload for resilient extraction
                    self._extract_from_text(props, meta)
                except Exception:
                    pass

            # 3. Direct regex scans across HTML/JS bundles for embedded timestamps/models
            self._extract_from_text(html, meta)

        except Exception as e:
            logger.debug(f"Metadata fetch failed for {url}: {e}")

        return meta

    def _extract_from_text(self, text: str, meta: ExtractedMetadata) -> None:
        """
        Extracts timestamps and model identifiers from HTML/JSON text using regular expressions.
        """
        # Create/Update timestamps (Unix epoch or ISO strings)
        if not meta.chat_created_at:
            m_create = re.search(r'["\'](?:create_time|created_at|createTime)["\']\s*:\s*([0-9]{10,13}(?:\.[0-9]+)?|"[^"]+")', text, re.IGNORECASE)
            if m_create:
                raw_val = m_create.group(1).strip('"')
                meta.chat_created_at = self._convert_timestamp(raw_val)

        if not meta.chat_updated_at:
            m_update = re.search(r'["\'](?:update_time|updated_at|updateTime)["\']\s*:\s*([0-9]{10,13}(?:\.[0-9]+)?|"[^"]+")', text, re.IGNORECASE)
            if m_update:
                raw_val = m_update.group(1).strip('"')
                meta.chat_updated_at = self._convert_timestamp(raw_val)

        # AI Model identifier (e.g., gpt-4o, o1, claude-3-5-sonnet)
        if not meta.model_name:
            m_model = re.search(
                r'["\'](?:default_model_slug|model_name|model|modelSlug)["\']\s*:\s*["\']([a-zA-Z0-9\-_.]+)["\']',
                text,
                re.IGNORECASE,
            )
            if m_model:
                val = m_model.group(1).strip()
                if len(val) > 1 and not val.lower() in ["true", "false", "null", "undefined", "default"]:
                    meta.model_name = val

    def enrich_link(self, link: SharedLink) -> SharedLink:
        """
        Enriches a single SharedLink with fetched metadata if not already present.
        """
        try:
            meta = self.fetch_metadata(link.canonical_url, link.ai_platform)
            if meta.chat_title and not link.chat_title:
                link.chat_title = meta.chat_title
            if meta.model_name and not link.model_name:
                link.model_name = meta.model_name
            if meta.chat_created_at and not link.chat_created_at:
                link.chat_created_at = meta.chat_created_at
            if meta.chat_updated_at and not link.chat_updated_at:
                link.chat_updated_at = meta.chat_updated_at
        except Exception as e:
            logger.debug(f"Enrichment error for {link.canonical_url}: {e}")
        return link

    def enrich_links(self, links: List[SharedLink]) -> List[SharedLink]:
        """
        Concurrently enriches a list of SharedLink objects using a thread pool.
        """
        if not links:
            return links

        logger.info(f"Enriching metadata for {len(links)} discovered links...")
        with ThreadPoolExecutor(max_workers=self.max_workers) as executor:
            futures = {executor.submit(self.enrich_link, link): link for link in links}
            for future in as_completed(futures):
                try:
                    future.result()
                except Exception as e:
                    logger.debug(f"Concurrent enrichment task failed: {e}")

        return links
