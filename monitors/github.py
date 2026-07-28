"""
Module: monitors/github.py
Description: GitHub Search API monitor for Issues, PRs, and Gists containing AI share links.
"""

import logging
from typing import List, Dict, Any
from core.base_monitor import BaseMonitor
from core.extractor import extract_links_from_text
from db.schema import SharedLink

logger = logging.getLogger(__name__)


class GitHubMonitor(BaseMonitor):
    """
    Monitors GitHub public Issues and PRs for shared AI chat debugging links.
    Supports optional GITHUB_TOKEN in config for higher rate limits.
    """

    SEARCH_API = "https://api.github.com/search/issues"
    QUERIES = [
        '"claude.ai/share"',
        '"chatgpt.com/share"',
    ]

    @property
    def name(self) -> str:
        return "github"

    def fetch_batch(self) -> List[SharedLink]:
        headers = {"Accept": "application/vnd.github.v3+json"}
        if self.config.github_token:
            headers["Authorization"] = f"token {self.config.github_token}"

        discovered: List[SharedLink] = []

        for query in self.QUERIES:
            params = {
                "q": query,
                "sort": "updated",
                "order": "desc",
                "per_page": 20,
            }
            res = self.make_request(
                self.SEARCH_API, params=params, headers=headers, timeout=15
            )
            if not res or res.status_code != 200:
                continue

            try:
                data = res.json()
            except Exception as e:
                logger.debug(f"[{self.name}] Failed to parse JSON: {e}")
                continue

            items = data.get("items", [])
            for item in items:
                title = item.get("title", "")
                body = item.get("body", "")
                html_url = item.get("html_url", "https://github.com")
                user = item.get("user", {})
                author = user.get("login", "anonymous") if isinstance(user, dict) else "anonymous"

                combined_text = f"{title} {body}"
                extracted = extract_links_from_text(combined_text)

                for ext in extracted:
                    discovered.append(
                        SharedLink(
                            ai_platform=ext.platform,
                            chat_uuid=ext.chat_uuid,
                            canonical_url=ext.canonical_url,
                            source_aggregator=self.name,
                            source_url=html_url,
                            raw_url=ext.raw_url,
                            author=str(author),
                            post_created_at=item.get("created_at"),
                        )
                    )

        return discovered
