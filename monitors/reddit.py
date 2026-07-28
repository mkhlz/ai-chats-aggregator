"""
Module: monitors/reddit.py
Description: Reddit monitor supporting both PRAW API credentials and public old.reddit.com JSON fallback.
"""

import logging
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from typing import List
from core.base_monitor import BaseMonitor
from core.extractor import extract_links_from_text
from db.schema import SharedLink

logger = logging.getLogger(__name__)

try:
    import praw
    PRAW_AVAILABLE = True
except ImportError:
    PRAW_AVAILABLE = False


class RedditMonitor(BaseMonitor):
    """
    Monitors AI subreddits using PRAW (if configured) or public old.reddit.com JSON fallback.
    """

    SUBREDDITS = [
        "ChatGPT",
        "ClaudeAI",
        "MachineLearning",
        "OpenAI",
        "learnpython",
    ]

    def setup(self) -> None:
        self.praw_client = None
        if (
            PRAW_AVAILABLE
            and self.config.reddit_client_id
            and self.config.reddit_client_secret
        ):
            try:
                self.praw_client = praw.Reddit(
                    client_id=self.config.reddit_client_id,
                    client_secret=self.config.reddit_client_secret,
                    user_agent=self.config.reddit_user_agent,
                )
                logger.info("[reddit] Initialized PRAW OAuth client.")
            except Exception as e:
                logger.warning(f"[reddit] Failed to initialize PRAW: {e}")

    @property
    def name(self) -> str:
        return "reddit"

    def _fetch_with_praw(self) -> List[SharedLink]:
        discovered: List[SharedLink] = []
        for sub_name in self.SUBREDDITS:
            try:
                subreddit = self.praw_client.subreddit(sub_name)
                for submission in subreddit.new(limit=25):
                    title = getattr(submission, "title", "")
                    selftext = getattr(submission, "selftext", "")
                    url = getattr(submission, "url", "")
                    author = str(getattr(submission, "author", "anonymous"))
                    permalink = getattr(submission, "permalink", "")
                    source_url = f"https://www.reddit.com{permalink}"

                    created_val = getattr(submission, "created_utc", None)
                    post_time = None
                    if isinstance(created_val, (int, float)):
                        try:
                            post_time = datetime.fromtimestamp(
                                created_val, tz=timezone.utc
                            ).isoformat()
                        except Exception:
                            pass

                    combined_text = f"{title} {selftext} {url}"
                    extracted = extract_links_from_text(combined_text)

                    for ext in extracted:
                        discovered.append(
                            SharedLink(
                                ai_platform=ext.platform,
                                chat_uuid=ext.chat_uuid,
                                canonical_url=ext.canonical_url,
                                source_aggregator=self.name,
                                source_url=source_url,
                                raw_url=ext.raw_url,
                                author=author,
                                post_created_at=post_time,
                            )
                        )
            except Exception as e:
                logger.debug(f"[reddit] PRAW fetch error for r/{sub_name}: {e}")
        return discovered

    def _fetch_with_rss_fallback(self) -> List[SharedLink]:
        discovered: List[SharedLink] = []
        headers = {
            "User-Agent": (
                "FeedFetcher-Google; (+http://www.google.com/feedfetcher.html)"
            ),
            "Accept": (
                "application/atom+xml,application/rss+xml,application/xml;q=0.9,*/*;q=0.8"
            ),
        }
        atom = "{http://www.w3.org/2005/Atom}"

        feed_urls = [
            "https://www.reddit.com/r/ChatGPT+ClaudeAI+OpenAI+LocalLLaMA+artificial/search.rss?q=chatgpt.com%2Fshare+OR+claude.ai%2Fshare&sort=new&restrict_sr=on",
            "https://www.reddit.com/r/LLMDevs+PromptEngineering+singularity/search.rss?q=chatgpt.com%2Fshare+OR+claude.ai%2Fshare&sort=new&restrict_sr=on",
        ]

        for idx, url in enumerate(feed_urls):
            if idx > 0:
                time.sleep(2.0)
            res = self.make_request(url, headers=headers, timeout=12)
            if not res or getattr(res, "status_code", None) == 429:
                time.sleep(3.0)
                res = self.make_request(url, headers=headers, timeout=12)
            if not res or getattr(res, "status_code", None) != 200:
                logger.debug(
                    f"[reddit] RSS fetch failed: status {getattr(res, 'status_code', None)}"
                )
                continue

            try:
                root = ET.fromstring(res.content)
            except Exception as e:
                logger.debug(f"[reddit] Failed to parse RSS XML: {e}")
                continue

            entries = root.findall(f"{atom}entry")
            for entry in entries:
                title_elem = entry.find(f"{atom}title")
                title = (
                    title_elem.text
                    if title_elem is not None and title_elem.text
                    else ""
                )

                content_elem = entry.find(f"{atom}content")
                content = (
                    content_elem.text
                    if content_elem is not None and content_elem.text
                    else ""
                )

                author_elem = entry.find(f"{atom}author")
                author = "anonymous"
                if author_elem is not None:
                    name_elem = author_elem.find(f"{atom}name")
                    if name_elem is not None and name_elem.text:
                        author = name_elem.text
                        if author.startswith("/u/"):
                            author = author[3:]

                link_elem = entry.find(f"{atom}link")
                source_url = "https://www.reddit.com"
                if link_elem is not None and "href" in link_elem.attrib:
                    source_url = link_elem.attrib["href"]

                pub_elem = entry.find(f"{atom}published")
                post_time = (
                    pub_elem.text
                    if pub_elem is not None and pub_elem.text
                    else None
                )

                combined_text = f"{title} {content}"
                extracted = extract_links_from_text(combined_text)
                for ext in extracted:
                    discovered.append(
                        SharedLink(
                            ai_platform=ext.platform,
                            chat_uuid=ext.chat_uuid,
                            canonical_url=ext.canonical_url,
                            source_aggregator=self.name,
                            source_url=source_url,
                            raw_url=ext.raw_url,
                            author=str(author),
                            post_created_at=post_time,
                        )
                    )

        return discovered

    def fetch_batch(self) -> List[SharedLink]:
        if self.praw_client:
            return self._fetch_with_praw()
        return self._fetch_with_rss_fallback()
