"""
Module: core/resilience.py
Description: Resilience utilities including exponential backoff with jitter and User-Agent rotation.
"""

import random
import time
from typing import List


# Pool of realistic browser User-Agent strings for anti-bot detection mitigation
_USER_AGENTS: List[str] = [
    (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML,"
        " like Gecko) Chrome/123.0.0.0 Safari/537.36"
    ),
    (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36"
        " (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36"
    ),
    (
        "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like"
        " Gecko) Chrome/122.0.0.0 Safari/537.36"
    ),
    (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:124.0) Gecko/20100101"
        " Firefox/124.0"
    ),
    (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10.15; rv:124.0)"
        " Gecko/20100101 Firefox/124.0"
    ),
    (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15"
        " (KHTML, like Gecko) Version/17.4 Safari/605.1.15"
    ),
]


def get_random_user_agent() -> str:
    """Return a random realistic browser User-Agent string."""
    return random.choice(_USER_AGENTS)


def get_headers(custom_headers: dict = None) -> dict:
    """Return HTTP headers with a randomized User-Agent and common browser accept headers."""
    headers = {
        "User-Agent": get_random_user_agent(),
        "Accept": (
            "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8"
        ),
        "Accept-Language": "en-US,en;q=0.5",
    }
    if custom_headers:
        headers.update(custom_headers)
    return headers


def calculate_backoff_delay(
    attempt: int,
    base_delay: float = 2.0,
    max_delay: float = 300.0,
    jitter: bool = True,
) -> float:
    """
    Calculate exponential backoff delay with full jitter.
    
    Args:
        attempt: Number of consecutive failures (1-indexed).
        base_delay: Initial delay in seconds.
        max_delay: Maximum allowed delay in seconds.
        jitter: Whether to apply full jitter to prevent thundering herd.
    """
    attempt_capped = min(attempt, 10)
    delay = min(max_delay, base_delay * (2 ** (attempt_capped - 1)))
    if jitter:
        delay = random.uniform(base_delay, delay)
    return round(delay, 2)


def sleep_with_jitter(
    seconds: float, min_jitter_pct: float = 0.9, max_jitter_pct: float = 1.1
) -> None:
    """Sleep for the specified seconds multiplied by a random jitter factor."""
    actual_sleep = seconds * random.uniform(min_jitter_pct, max_jitter_pct)
    time.sleep(actual_sleep)
