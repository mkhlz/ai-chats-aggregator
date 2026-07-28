"""
Module: tests/test_monitors.py
Description: Unit tests for BaseMonitor circuit breaker resilience and plugin discovery.
"""

import time
from typing import List
import pytest
from core.base_monitor import BaseMonitor
from core.orchestrator import MonitorOrchestrator
from db.manager import DatabaseManager
from db.schema import SharedLink


class DummyMonitor(BaseMonitor):
    @property
    def name(self) -> str:
        return "dummy_monitor"

    def fetch_batch(self) -> List[SharedLink]:
        return []


def test_circuit_breaker_state_transitions():
    monitor = DummyMonitor()
    assert monitor.state == "CLOSED"
    assert monitor.can_execute() is True

    # Simulate failures below max limit (default max=3)
    monitor.record_failure(Exception("Error 1"))
    monitor.record_failure(Exception("Error 2"))
    assert monitor.state == "CLOSED"
    assert monitor.can_execute() is True

    # Third failure opens circuit breaker
    monitor.record_failure(Exception("Error 3"))
    assert monitor.state == "OPEN"
    assert monitor.can_execute() is False

    # Simulate success resetting breaker
    monitor.record_success()
    assert monitor.state == "CLOSED"
    assert monitor.consecutive_failures == 0
    assert monitor.can_execute() is True


def test_discover_monitors(tmp_path):
    db_file = str(tmp_path / "test_disc.db")
    db_mgr = DatabaseManager(db_path=db_file)
    orchestrator = MonitorOrchestrator(db_manager=db_mgr)
    monitors = orchestrator.discover_monitors()

    # Verify that our initial 6 monitors are discovered automatically
    names = {m.name for m in monitors}
    expected = {
        "hacker_news",
        "hugging_face",
        "stack_exchange",
        "pastebin_rentry",
        "github",
        "reddit",
    }
    assert expected.issubset(names)
    orchestrator.shutdown_all()
