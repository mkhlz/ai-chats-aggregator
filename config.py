"""
Module: config.py
Description: Centralized application configuration using environment variables and python-dotenv.
"""

import os
from dataclasses import dataclass, field
from typing import Set
from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class AppConfig:
    """Immutable application configuration loaded from environment variables."""

    database_path: str = os.getenv("DATABASE_PATH", "ai_links.db")
    log_level: str = os.getenv("LOG_LEVEL", "INFO").upper()
    poll_interval_seconds: int = int(os.getenv("POLL_INTERVAL_SECONDS", "60"))

    enabled_monitors: Set[str] = field(default_factory=lambda: {
        m.strip().lower()
        for m in os.getenv("ENABLED_MONITORS", "all").split(",")
        if m.strip()
    })

    circuit_breaker_max_failures: int = int(
        os.getenv("CIRCUIT_BREAKER_MAX_FAILURES", "3")
    )
    circuit_breaker_reset_seconds: int = int(
        os.getenv("CIRCUIT_BREAKER_RESET_SECONDS", "300")
    )
    request_timeout_seconds: int = int(
        os.getenv("REQUEST_TIMEOUT_SECONDS", "15")
    )

    # Optional API Tokens
    github_token: str = os.getenv("GITHUB_TOKEN", "").strip()
    stackexchange_key: str = os.getenv("STACKEXCHANGE_KEY", "").strip()
    reddit_client_id: str = os.getenv("REDDIT_CLIENT_ID", "").strip()
    reddit_client_secret: str = os.getenv("REDDIT_CLIENT_SECRET", "").strip()
    reddit_user_agent: str = os.getenv(
        "REDDIT_USER_AGENT", "python:ai-chats-aggregator:v1.0"
    ).strip()

    def is_monitor_enabled(self, monitor_name: str) -> bool:
        """Check if a specific monitor is enabled in configuration."""
        name_lower = monitor_name.lower().strip()
        return "all" in self.enabled_monitors or name_lower in self.enabled_monitors


_CONFIG_INSTANCE = None


def get_config() -> AppConfig:
    """Retrieve the singleton AppConfig instance."""
    global _CONFIG_INSTANCE
    if _CONFIG_INSTANCE is None:
        _CONFIG_INSTANCE = AppConfig()
    return _CONFIG_INSTANCE
