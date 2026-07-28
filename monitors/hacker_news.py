"""
Module: monitors/hacker_news.py
Description: Hacker News real-time monitor using official free Firebase API (/v0/maxitem.json).
"""

import logging
from datetime import datetime, timezone
from typing import List, Optional, Dict, Any
from core.base_monitor import BaseMonitor
from core.extractor import extract_links_from_text
from db.schema import SharedLink

logger = logging.getLogger(__name__)


class HackerNewsMonitor(BaseMonitor):
    """
    Monitors Hacker News stories and comments via official free Algolia Search API.
    Zero rate limits, zero Cloudflare blocks, no API keys required.
    """

    ALGOLIA_URL = "https://hn.algolia.com/api/v1/search_by_date"
    QUERIES = [
        "chatgpt.com/share/",
        "claude.ai/share/",
        "chat.openai.com/share/",
    ]

    def setup(self) -> None:
        pass

    @property
    def name(self) -> str:
        return "hacker_news"

    def fetch_batch(self) -> List[SharedLink]:
        discovered: List[SharedLink] = []

        for query in self.QUERIES:
            params = {
                "query": query,
                "tags": "(story,comment)",
                "hitsPerPage": 25,
            }
            res = self.make_request(self.ALGOLIA_URL, params=params, timeout=12)
            if not res or res.status_code != 200:
                continue

            try:
                data = res.json()
            except Exception as e:
                logger.debug(f"[{self.name}] Failed to parse JSON: {e}")
                continue

            for hit in data.get("hits", []):
                author = hit.get("author", "anonymous")
                title = hit.get("title") or hit.get("story_title") or ""
                comment_text = hit.get("comment_text", "")
                url = hit.get("url", "")
                story_url = hit.get("story_url", "")
                object_id = hit.get("objectID", "")
                source_url = f"https://news.ycombinator.com/item?id={object_id}"

                created_at = hit.get("created_at")
                post_time = None
                if isinstance(created_at, str):
                    post_time = created_at

                combined = f"{title} {comment_text} {url} {story_url}"
                extracted = extract_links_from_text(combined)

                for link in extracted:
                    discovered.append(
                        SharedLink(
                            ai_platform=link.platform,
                            chat_uuid=link.chat_uuid,
                            canonical_url=link.canonical_url,
                            source_aggregator=self.name,
                            source_url=source_url,
                            raw_url=link.raw_url,
                            author=str(author),
                            post_created_at=post_time,
                        )
                    )

        return discovered
