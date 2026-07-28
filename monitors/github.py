"""
Module: monitors/github.py
Description: GitHub Search API monitor for Issues, PRs, and Gists containing AI share links.
"""

import logging
import time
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

    def setup(self) -> None:
        pass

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

    def fetch_historical(self, since_year: int = 2022, max_pages: int = 5) -> List[SharedLink]:
        """
        Retrospectively harvest GitHub issues & PRs containing AI share links from since_year (2022) to date.
        Paces requests to respect GitHub API rate limits (10 req/min unauthenticated, 30 req/min with GITHUB_TOKEN).
        """
        headers = {"Accept": "application/vnd.github.v3+json"}
        has_token = bool(self.config.github_token)
        if has_token:
            headers["Authorization"] = f"token {self.config.github_token}"

        discovered: List[SharedLink] = []
        delay = 2.0 if has_token else 6.5

        for query in self.QUERIES:
            for page in range(1, max_pages + 1):
                params = {
                    "q": f"{query} created:>={since_year}-11-01",
                    "sort": "created",
                    "order": "desc",
                    "per_page": 100,
                    "page": page,
                }
                res = self.make_request(
                    self.SEARCH_API, params=params, headers=headers, timeout=15
                )
                if not res:
                    logger.info(f"[{self.name}] Stopping search pagination due to rate limit/error on query '{query}' page {page}.")
                    break
                if res.status_code != 200:
                    break

                try:
                    data = res.json()
                except Exception as e:
                    logger.debug(f"[{self.name}] Failed to parse JSON on page {page}: {e}")
                    break

                items = data.get("items", [])
                if not items:
                    break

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

                time.sleep(delay)

        return discovered
