"""Unit tests for developer-on-duty agent tools — one test per tool."""

import json
import sys
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest

# Ensure app/ is on sys.path
APP_DIR = Path(__file__).parent.parent / "app"
if str(APP_DIR) not in sys.path:
    sys.path.insert(0, str(APP_DIR))


def _make_store(tmp_path: Path):
    """Return a ScheduleStore backed by a temp file."""
    from store import ScheduleStore
    return ScheduleStore(store_path=str(tmp_path / "schedule.json"))


def _next_monday() -> date:
    """Return the coming Monday (today itself if today is already Monday)."""
    today = date.today()
    days_ahead = (7 - today.weekday()) % 7
    return today + timedelta(days=days_ahead)


# ------------------------------------------------------------------ #
# Test: initialize_schedule                                            #
# ------------------------------------------------------------------ #

def test_initialize_schedule(tmp_path, monkeypatch):
    """initialize_schedule generates Mo-Fr shifts for all developers."""
    store = _make_store(tmp_path)
    monkeypatch.setattr("store._store", store)

    from tools import initialize_schedule

    result = initialize_schedule.invoke({"developers": ["Alice", "Bob", "Charlie"]})

    assert "3 developers" in result
    data = store.load()
    assert data["developers"] == ["Alice", "Bob", "Charlie"]
    assert len(data["shifts"]) == 3

    # Each shift must be Mon → Fri (5 calendar days apart)
    from datetime import date as _date
    for shift in data["shifts"]:
        start = _date.fromisoformat(shift["start"])
        end = _date.fromisoformat(shift["end"])
        assert start.weekday() == 0, f"Shift start {shift['start']} is not a Monday"
        assert end.weekday() == 4, f"Shift end {shift['end']} is not a Friday"
        assert (end - start).days == 4


# ------------------------------------------------------------------ #
# Test: get_on_duty                                                    #
# ------------------------------------------------------------------ #

def test_get_on_duty(tmp_path, monkeypatch):
    """get_on_duty returns Alice for the first Monday of the generated schedule."""
    store = _make_store(tmp_path)
    store.initialize(developers=["Alice", "Bob"])
    monkeypatch.setattr("store._store", store)

    # Query on the Monday that Alice's shift starts
    alice_monday = _next_monday().isoformat()

    from tools import get_on_duty

    result = get_on_duty.invoke({"date": alice_monday})

    assert "Alice" in result


def test_get_on_duty_weekend(tmp_path, monkeypatch):
    """get_on_duty returns a weekend message on Saturday/Sunday."""
    store = _make_store(tmp_path)
    store.initialize(developers=["Alice", "Bob"])
    monkeypatch.setattr("store._store", store)

    # Saturday = Monday + 5 days
    saturday = (_next_monday() + timedelta(days=5)).isoformat()

    from tools import get_on_duty

    result = get_on_duty.invoke({"date": saturday})

    assert "weekend" in result.lower() or "Mon" in result


# ------------------------------------------------------------------ #
# Test: get_schedule                                                   #
# ------------------------------------------------------------------ #

def test_get_schedule(tmp_path, monkeypatch):
    """get_schedule returns shifts within the requested date range."""
    store = _make_store(tmp_path)
    store.initialize(developers=["Alice", "Bob", "Charlie"])
    monkeypatch.setattr("store._store", store)

    monday = _next_monday()
    start = monday.isoformat()
    end = (monday + timedelta(weeks=3)).isoformat()

    from tools import get_schedule

    result = get_schedule.invoke({"start_date": start, "end_date": end})

    assert "Alice" in result


# ------------------------------------------------------------------ #
# Test: request_swap                                                   #
# ------------------------------------------------------------------ #

def test_request_swap(tmp_path, monkeypatch):
    """request_swap creates a pending swap request between two developers."""
    store = _make_store(tmp_path)
    store.initialize(developers=["Alice", "Bob"])
    monkeypatch.setattr("store._store", store)

    alice_monday = _next_monday()
    bob_monday = alice_monday + timedelta(weeks=1)

    from tools import request_swap

    result = request_swap.invoke({
        "requester": "Alice",
        "target": "Bob",
        "requester_shift_date": alice_monday.isoformat(),
        "target_shift_date": bob_monday.isoformat(),
    })

    assert "swap" in result.lower()
    data = store.load()
    assert len(data["swap_requests"]) == 1
    assert data["swap_requests"][0]["requester"] == "Alice"
    assert data["swap_requests"][0]["target"] == "Bob"


# ------------------------------------------------------------------ #
# Test: confirm_swap                                                   #
# ------------------------------------------------------------------ #

def test_confirm_swap(tmp_path, monkeypatch):
    """confirm_swap updates the schedule after the target confirms."""
    store = _make_store(tmp_path)
    store.initialize(developers=["Alice", "Bob"])
    monkeypatch.setattr("store._store", store)

    alice_monday = _next_monday()
    bob_monday = alice_monday + timedelta(weeks=1)

    swap = store.add_swap_request(
        "Alice", "Bob",
        alice_monday.isoformat(),
        bob_monday.isoformat(),
    )
    swap_id = swap["swap_id"]

    from tools import confirm_swap

    result = confirm_swap.invoke({"swap_id": swap_id, "confirmer": "Bob"})

    assert "confirmed" in result.lower()
    # After swap: Alice covers Bob's original week
    confirmed_shift = store.get_current_shift(bob_monday.isoformat())
    assert confirmed_shift is not None
    assert confirmed_shift["developer"] == "Alice"


# ------------------------------------------------------------------ #
# Test: send_slack_notification                                        #
# ------------------------------------------------------------------ #

def test_send_slack_notification(monkeypatch):
    """send_slack_notification calls the Slack API when token is configured."""
    dev_map = json.dumps({"Alice": "U123456"})
    monkeypatch.setenv("SLACK_BOT_TOKEN", "xoxb-test-token")
    monkeypatch.setenv("SLACK_DEVELOPER_MAP", dev_map)

    mock_client_instance = MagicMock()
    mock_client_instance.chat_postMessage.return_value = {"ok": True}
    mock_webclient_cls = MagicMock(return_value=mock_client_instance)

    # Patch WebClient at the module level where it is used in tools.py
    with patch("tools.WebClient", mock_webclient_cls):
        from tools import send_slack_notification
        result = send_slack_notification.invoke({
            "developer": "Alice",
            "message": "You are on duty this week!",
            "shift_date": "2026-05-05",  # a Monday
        })

    assert "Alice" in result
    mock_client_instance.chat_postMessage.assert_called_once_with(
        channel="U123456", text="You are on duty this week!"
    )
