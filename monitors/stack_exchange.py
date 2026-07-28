"""
Module: monitors/stack_exchange.py
Description: StackExchange JSON API monitor (StackOverflow AI/LLM questions & answers).
"""

import logging
from datetime import datetime, timezone
from typing import List
from core.base_monitor import BaseMonitor
from core.extractor import extract_links_from_text
from db.schema import SharedLink

logger = logging.getLogger(__name__)


class StackExchangeMonitor(BaseMonitor):
    """
    Monitors StackOverflow questions via StackExchange Advanced Search API for shared AI chat links.
    """

    API_URL = "https://api.stackexchange.com/2.3/search/advanced"
    QUERIES = [
        "chatgpt.com/share",
        "claude.ai/share",
    ]

    @property
    def name(self) -> str:
        return "stack_exchange"

    def fetch_batch(self) -> List[SharedLink]:
        discovered: List[SharedLink] = []

        for query in self.QUERIES:
            params = {
                "order": "desc",
                "sort": "creation",
                "q": query,
                "site": "stackoverflow",
                "pagesize": 25,
                "filter": "withbody",  # include question body text
            }
            if self.config.stackexchange_key:
                params["key"] = self.config.stackexchange_key

            res = self.make_request(self.API_URL, params=params, timeout=12)
            if not res or res.status_code != 200:
                continue

            try:
                data = res.json()
            except Exception as e:
                logger.debug(f"[{self.name}] Failed to parse JSON response: {e}")
                continue

            items = data.get("items", [])

            for item in items:
                title = item.get("title", "")
                body = item.get("body", "")
                owner = item.get("owner", {})
                author = owner.get("display_name", "anonymous") if isinstance(owner, dict) else "anonymous"
                link_url = item.get("link", "https://stackoverflow.com")

                time_val = item.get("creation_date")
                post_time = None
                if isinstance(time_val, (int, float)):
                    try:
                        post_time = datetime.fromtimestamp(
                            time_val, tz=timezone.utc
                        ).isoformat()
                    except Exception:
                        pass

                combined_text = f"{title} {body}"
                extracted = extract_links_from_text(combined_text)

                for ext in extracted:
                    discovered.append(
                        SharedLink(
                            ai_platform=ext.platform,
                            chat_uuid=ext.chat_uuid,
                            canonical_url=ext.canonical_url,
                            source_aggregator=self.name,
                            source_url=link_url,
                            raw_url=ext.raw_url,
                            author=str(author),
                            post_created_at=post_time,
                        )
                    )

        return discovered

    def fetch_historical(self, since_year: int = 2022, max_pages: int = 15) -> List[SharedLink]:
        """
        Retrospectively harvest StackOverflow questions & answers containing AI share links
        from since_year (2022) to date.
        """
        discovered: List[SharedLink] = []
        fromdate = int(datetime(since_year, 1, 1, tzinfo=timezone.utc).timestamp())

        for query in self.QUERIES:
            for page in range(1, max_pages + 1):
                params = {
                    "order": "desc",
                    "sort": "creation",
                    "q": query,
                    "site": "stackoverflow",
                    "pagesize": 100,
                    "page": page,
                    "fromdate": fromdate,
                    "filter": "withbody",
                }
                if self.config.stackexchange_key:
                    params["key"] = self.config.stackexchange_key

                res = self.make_request(self.API_URL, params=params, timeout=15)
                if not res or res.status_code != 200:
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
                    owner = item.get("owner", {})
                    author = owner.get("display_name", "anonymous") if isinstance(owner, dict) else "anonymous"
                    link_url = item.get("link", "https://stackoverflow.com")

                    time_val = item.get("creation_date")
                    post_time = None
                    if isinstance(time_val, (int, float)):
                        try:
                            post_time = datetime.fromtimestamp(
                                time_val, tz=timezone.utc
                            ).isoformat()
                        except Exception:
                            pass

                    combined_text = f"{title} {body}"
                    extracted = extract_links_from_text(combined_text)

                    for ext in extracted:
                        discovered.append(
                            SharedLink(
                                ai_platform=ext.platform,
                                chat_uuid=ext.chat_uuid,
                                canonical_url=ext.canonical_url,
                                source_aggregator=self.name,
                                source_url=link_url,
                                raw_url=ext.raw_url,
                                author=str(author),
                                post_created_at=post_time,
                            )
                        )

                if not data.get("has_more", False):
                    break

        return discovered
