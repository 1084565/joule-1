"""Integration test: end-to-end agent flow with a pre-seeded schedule.

These tests require SAP AI Core credentials in the environment.
They are automatically skipped when credentials are not available.
"""

import os
import sys
from pathlib import Path

import pytest

APP_DIR = Path(__file__).parent.parent / "app"
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))

# Skip all integration tests when LLM credentials are not available
_has_llm_credentials = bool(
    os.environ.get("AICORE_AUTH_URL") or os.environ.get("AICORE_CLIENT_ID")
)
pytestmark = pytest.mark.skipif(
    not _has_llm_credentials,
    reason="SAP AI Core credentials (AICORE_AUTH_URL / AICORE_CLIENT_ID) not set — skipping integration tests",
)


@pytest.mark.asyncio
async def test_agent_who_is_on_duty(tmp_path, monkeypatch):
    """End-to-end: agent correctly answers 'who is on duty today?' with a seeded schedule."""
    # Seed a schedule so Alice is on duty today
    from store import ScheduleStore

    store = ScheduleStore(store_path=str(tmp_path / "schedule.json"))
    store.initialize(developers=["Alice", "Bob", "Charlie"], cadence_days=7)
    monkeypatch.setattr("store._store", store)

    # Import and invoke the agent
    from agent import DeveloperOnDutyAgent

    agent = DeveloperOnDutyAgent()
    # Use ainvoke directly since we're already in an async context (pytest-asyncio)
    response = await agent.ainvoke("Who is on duty today?", context_id="test-ctx-1")

    assert response.status == "completed", f"Agent returned error: {response.message}"
    # Alice should be on duty for the first week
    assert "Alice" in response.message, (
        f"Expected 'Alice' in response but got: {response.message}"
    )
