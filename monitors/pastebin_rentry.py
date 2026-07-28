"""
Module: monitors/pastebin_rentry.py
Description: Public markdown & paste scanner (Rentry/paste feeds) for AI conversation links.
"""

import logging
from typing import List
from core.base_monitor import BaseMonitor
from core.extractor import extract_links_from_text
from db.schema import SharedLink

logger = logging.getLogger(__name__)


class PastebinRentryMonitor(BaseMonitor):
    """
    Scans public markdown and paste feeds (Rentry and text share dumps) for AI links.
    """

    PUBLIC_FEEDS = [
        ("rentry", "https://rentry.co"),
        ("paste_debian", "https://paste.debian.net/"),
    ]

    @property
    def name(self) -> str:
        return "pastebin_rentry"

    def fetch_batch(self) -> List[SharedLink]:
        discovered: List[SharedLink] = []

        # Example check of public paste landing / community pages
        for service_name, url in self.PUBLIC_FEEDS:
            res = self.make_request(url, timeout=10)
            if not res or res.status_code != 200:
                continue

            extracted = extract_links_from_text(res.text)
            for ext in extracted:
                discovered.append(
                    SharedLink(
                        ai_platform=ext.platform,
                        chat_uuid=ext.chat_uuid,
                        canonical_url=ext.canonical_url,
                        source_aggregator=self.name,
                        source_url=url,
                        raw_url=ext.raw_url,
                        author="anonymous_paste",
                    )
                )

        return discovered
