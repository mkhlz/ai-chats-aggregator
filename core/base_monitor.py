"""
Module: core/base_monitor.py
Description: Abstract Base Class for all domain monitors with integrated circuit breakers and resilience.
"""

import logging
import time
from abc import ABC, abstractmethod
from typing import List, Optional, Dict, Any
import requests
from db.schema import SharedLink
from core.resilience import get_headers, calculate_backoff_delay, sleep_with_jitter
from core.extractor import extract_links_from_text
from config import get_config

logger = logging.getLogger(__name__)


class CircuitBreakerOpenException(Exception):
    """Raised when a monitor attempt is blocked by an open circuit breaker."""
    pass


class BaseMonitor(ABC):
    """
    Abstract base class for all content aggregators.
    
    Provides built-in circuit breaker protection, HTTP request wrappers with anti-bot
    headers, and standardized lifecycle hooks.
    """

    def __init__(self):
        self.config = get_config()
        self.state = "CLOSED"  # CLOSED, OPEN, HALF_OPEN
        self.consecutive_failures = 0
        self.last_failure_time = 0.0
        self.session = requests.Session()
        self.setup()

    @property
    @abstractmethod
    def name(self) -> str:
        """Unique short name of the monitor (e.g. 'hacker_news', 'github')."""
        pass

    def setup(self) -> None:
        """Optional hook for initializing monitor resources."""
        pass

    def shutdown(self) -> None:
        """Optional hook for cleaning up monitor resources."""
        self.session.close()

    @abstractmethod
    def fetch_batch(self) -> List[SharedLink]:
        """
        Fetch the latest items from the target domain and extract AI share links.
        
        Returns:
            List of discovered SharedLink objects.
        """
        pass

    def fetch_historical(self, since_year: int = 2022) -> List[SharedLink]:
        """
        Retrospectively harvest historical AI chat links from since_year (default 2022) to date.
        Monitors should override this method if they support historical range queries.
        """
        return self.fetch_batch()

    def can_execute(self) -> bool:
        """Check if circuit breaker allows execution."""
        if self.state == "CLOSED":
            return True
        if self.state == "OPEN":
            elapsed = time.time() - self.last_failure_time
            if elapsed >= self.config.circuit_breaker_reset_seconds:
                logger.info(
                    f"[{self.name}] Circuit breaker reset interval elapsed."
                    " Transitioning to HALF_OPEN."
                )
                self.state = "HALF_OPEN"
                return True
            return False
        # HALF_OPEN allows one trial execution
        return True

    def record_success(self) -> None:
        """Record a successful execution and reset circuit breaker state."""
        if self.consecutive_failures > 0 or self.state != "CLOSED":
            logger.info(f"[{self.name}] Monitor recovered. Circuit breaker CLOSED.")
        self.consecutive_failures = 0
        self.state = "CLOSED"

    def record_failure(self, error: Exception) -> None:
        """Record a failure and update circuit breaker state."""
        self.consecutive_failures += 1
        self.last_failure_time = time.time()
        logger.warning(
            f"[{self.name}] Failure #{self.consecutive_failures}: {str(error)}"
        )
        if self.consecutive_failures >= self.config.circuit_breaker_max_failures:
            if self.state != "OPEN":
                logger.error(
                    f"[{self.name}] Circuit breaker OPENED after"
                    f" {self.consecutive_failures} consecutive failures. Pausing for"
                    f" {self.config.circuit_breaker_reset_seconds}s."
                )
            self.state = "OPEN"

    def execute_step(self) -> List[SharedLink]:
        """
        Execute one iteration of the monitor, enforcing circuit breaker rules.
        """
        if not self.can_execute():
            logger.debug(f"[{self.name}] Skipped execution (Circuit breaker is OPEN).")
            return []

        try:
            links = self.fetch_batch()
            self.record_success()
            return links
        except Exception as e:
            self.record_failure(e)
            return []

    def make_request(
        self,
        url: str,
        method: str = "GET",
        params: Optional[Dict[str, Any]] = None,
        headers: Optional[Dict[str, str]] = None,
        timeout: Optional[int] = None,
        json: Optional[Any] = None,
    ) -> Optional[requests.Response]:
        """
        Perform an HTTP request with rotating anti-bot headers and error handling.
        
        Returns:
            requests.Response object if successful, None on rate-limit/block/error.
        """
        req_timeout = timeout or self.config.request_timeout_seconds
        req_headers = get_headers(headers)

        try:
            response = self.session.request(
                method=method,
                url=url,
                params=params,
                headers=req_headers,
                timeout=req_timeout,
                json=json,
            )
            if response.status_code in (429, 403) or (
                response.status_code == 400 and "throttle_violation" in response.text
            ):
                logger.warning(
                    f"[{self.name}] HTTP {response.status_code} received from {url}."
                    " Possible rate limit or bot detection."
                )
                raise requests.HTTPError(
                    f"HTTP {response.status_code} Rate limit / Bot detection",
                    response=response,
                )
            response.raise_for_status()
            return response
        except requests.RequestException as e:
            logger.debug(f"[{self.name}] HTTP request error: {str(e)}")
            raise e
