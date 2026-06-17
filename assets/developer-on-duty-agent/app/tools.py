"""
Agent tools for the Developer On-Duty rotation agent.
Each tool is decorated with @lc_tool for LangChain integration.
All tools include milestone instrumentation and OpenTelemetry spans.
"""

import json
import logging
import os
from datetime import date
from typing import Optional

from langchain_core.tools import tool as lc_tool
from opentelemetry import trace

try:
    from slack_sdk import WebClient
    from slack_sdk.errors import SlackApiError
except ImportError:
    WebClient = None  # type: ignore[assignment,misc]
    SlackApiError = Exception  # type: ignore[assignment,misc]

from store import get_store

logger = logging.getLogger(__name__)
tracer = trace.get_tracer(__name__)


# ------------------------------------------------------------------ #
# Tool: initialize_schedule                                           #
# ------------------------------------------------------------------ #

@lc_tool
def initialize_schedule(developers: list, cadence_days: int = 5) -> str:
    """Initialize the developer on-duty rotation schedule.

    Shifts run Monday to Friday only (weekdays). Each developer is assigned
    one full working week in round-robin order, starting from the next Monday.

    Args:
        developers: List of developer names to include in the rotation.
        cadence_days: Ignored — kept for API compatibility. Shifts are always
            Mon–Fri (5 working days), rotating weekly.

    Returns:
        Confirmation message with the number of developers and first shift date.
    """
    with tracer.start_as_current_span("developer-on-duty.schedule.initialize"):
        try:
            store = get_store()
            data = store.initialize(developers=developers, cadence_days=cadence_days)
            first_shift = data["shifts"][0] if data["shifts"] else None
            first_date = first_shift["start"] if first_shift else "N/A"
            msg = (
                f"Rotation schedule initialized with {len(developers)} developers "
                f"(Mon–Fri shifts, weekly rotation). First shift starts {first_date}."
            )
            logger.info(
                "M1.achieved: rotation schedule initialized with %d developers",
                len(developers),
            )
            return msg
        except Exception as exc:
            logger.error("M1.missed: schedule initialization failed or was not completed: %s", exc)
            return f"Failed to initialize schedule: {exc}"


# ------------------------------------------------------------------ #
# Tool: get_on_duty                                                   #
# ------------------------------------------------------------------ #

@lc_tool
def get_on_duty(date: Optional[str] = None) -> str:
    """Get the developer currently on duty.

    Args:
        date: ISO date string (YYYY-MM-DD). Defaults to today if not provided.

    Returns:
        Developer name and shift period.
    """
    with tracer.start_as_current_span("developer-on-duty.onduty.query"):
        try:
            store = get_store()
            import datetime as _dt
            query_date = date or _dt.date.today().isoformat()
            shift = store.get_current_shift(query_date)
            if not shift:
                logger.warning(
                    "M2.missed: could not determine on-duty developer — schedule may be missing or query malformed"
                )
                import datetime as _dt2
                weekday = _dt2.date.fromisoformat(query_date).weekday()
                if weekday >= 5:
                    return f"No developer is on duty on {query_date} (weekend — shifts run Mon–Fri only)."
                return f"No on-duty shift found for {query_date}. Please initialize the schedule first."
            logger.info(
                "M2.achieved: on-duty developer identified as %s for period %s–%s",
                shift["developer"],
                shift["start"],
                shift["end"],
            )
            return (
                f"On duty: **{shift['developer']}** "
                f"(shift: {shift['start']} to {shift['end']})"
            )
        except Exception as exc:
            logger.error("M2.missed: could not determine on-duty developer — %s", exc)
            return f"Error looking up on-duty developer: {exc}"


# ------------------------------------------------------------------ #
# Tool: get_schedule                                                  #
# ------------------------------------------------------------------ #

@lc_tool
def get_schedule(start_date: str, end_date: str) -> str:
    """Get the on-duty schedule for a date range.

    Args:
        start_date: Start of range in ISO format (YYYY-MM-DD).
        end_date: End of range in ISO format (YYYY-MM-DD).

    Returns:
        List of shifts in the given date range.
    """
    with tracer.start_as_current_span("developer-on-duty.schedule.query"):
        try:
            store = get_store()
            shifts = store.get_shifts_for_range(start_date, end_date)
            if not shifts:
                logger.warning(
                    "M5.missed: schedule query failed for period %s–%s — no shifts found",
                    start_date,
                    end_date,
                )
                return f"No shifts found between {start_date} and {end_date}."
            lines = [f"Schedule from {start_date} to {end_date}:"]
            for s in shifts:
                lines.append(f"  • {s['developer']}: {s['start']} → {s['end']}")
            logger.info(
                "M5.achieved: schedule query resolved for period %s–%s, %d shifts returned",
                start_date,
                end_date,
                len(shifts),
            )
            return "\n".join(lines)
        except Exception as exc:
            logger.error(
                "M5.missed: schedule query failed for period %s–%s — reason: %s",
                start_date,
                end_date,
                exc,
            )
            return f"Error fetching schedule: {exc}"


# ------------------------------------------------------------------ #
# Tool: request_swap                                                  #
# ------------------------------------------------------------------ #

@lc_tool
def request_swap(
    requester: str,
    target: str,
    requester_shift_date: str,
    target_shift_date: str,
) -> str:
    """Request a shift swap between two developers.

    Args:
        requester: Name of the developer requesting the swap.
        target: Name of the developer to swap with.
        requester_shift_date: A date (YYYY-MM-DD) within the requester's shift.
        target_shift_date: A date (YYYY-MM-DD) within the target's shift.

    Returns:
        Swap request ID and instructions for the target to confirm.
    """
    with tracer.start_as_current_span("developer-on-duty.swap.process"):
        try:
            store = get_store()
            swap = store.add_swap_request(
                requester=requester,
                target=target,
                requester_shift_date=requester_shift_date,
                target_shift_date=target_shift_date,
            )
            swap_id = swap["swap_id"]
            logger.info(
                "swap_request.created: %s requested swap with %s, swap_id=%s",
                requester,
                target,
                swap_id,
            )
            return (
                f"Swap request created (ID: **{swap_id}**).\n"
                f"{target} must confirm by saying: "
                f"\"Confirm swap {swap_id}\" or use the confirm_swap tool with swap_id={swap_id}."
            )
        except ValueError as exc:
            return f"Could not create swap request: {exc}"
        except Exception as exc:
            logger.error("swap_request.failed: %s", exc)
            return f"Error creating swap request: {exc}"


# ------------------------------------------------------------------ #
# Tool: confirm_swap                                                  #
# ------------------------------------------------------------------ #

@lc_tool
def confirm_swap(swap_id: str, confirmer: str) -> str:
    """Confirm a pending shift swap request.

    Args:
        swap_id: The swap request ID returned by request_swap.
        confirmer: Name of the developer confirming the swap (must be the target).

    Returns:
        Confirmation message with updated shift details.
    """
    with tracer.start_as_current_span("developer-on-duty.swap.process"):
        try:
            store = get_store()
            swap = store.confirm_swap(swap_id=swap_id, confirmer=confirmer)
            dev_a = swap["requester"]
            dev_b = swap["target"]
            date_a = swap["requester_shift"]["start"]
            date_b = swap["target_shift"]["start"]
            logger.info(
                "M4.achieved: swap confirmed between %s and %s for shifts %s and %s",
                dev_a,
                dev_b,
                date_a,
                date_b,
            )
            return (
                f"Swap confirmed! "
                f"{dev_a} will now cover the shift starting {date_b}, "
                f"and {dev_b} will cover the shift starting {date_a}."
            )
        except ValueError as exc:
            logger.warning("M4.missed: swap not completed — reason: %s", exc)
            return f"Could not confirm swap: {exc}"
        except Exception as exc:
            logger.error("M4.missed: swap not completed — reason: %s", exc)
            return f"Error confirming swap: {exc}"


# ------------------------------------------------------------------ #
# Tool: send_slack_notification                                       #
# ------------------------------------------------------------------ #

@lc_tool
def send_slack_notification(
    developer: str,
    message: str,
    channel: Optional[str] = None,
    shift_date: Optional[str] = None,
) -> str:
    """Send a Slack notification to a developer.

    Args:
        developer: Developer name (looked up in SLACK_DEVELOPER_MAP).
        message: The message text to send.
        channel: Optional Slack channel ID. If not provided, sends a DM to the developer.
        shift_date: Optional shift start date for milestone logging.

    Returns:
        Confirmation that the message was sent, or an error message.
    """
    with tracer.start_as_current_span("developer-on-duty.notification.send"):
        token = os.environ.get("SLACK_BOT_TOKEN")
        if not token:
            logger.warning(
                "M3.missed: notification not sent for %s shift %s — reason: SLACK_BOT_TOKEN not configured",
                developer,
                shift_date or "unknown",
            )
            return "Slack notifications are not configured (SLACK_BOT_TOKEN missing)."

        dev_map_raw = os.environ.get("SLACK_DEVELOPER_MAP", "{}")
        try:
            dev_map: dict = json.loads(dev_map_raw)
        except json.JSONDecodeError:
            logger.error("SLACK_DEVELOPER_MAP is not valid JSON")
            dev_map = {}

        target = channel or dev_map.get(developer)
        if not target:
            logger.warning(
                "M3.missed: notification not sent for %s — no Slack user ID or channel found",
                developer,
            )
            return (
                f"Could not send notification: no Slack user ID found for '{developer}'. "
                "Please update SLACK_DEVELOPER_MAP."
            )

        try:
            if WebClient is None:
                raise RuntimeError("slack-sdk is not installed")

            client = WebClient(token=token)
            client.chat_postMessage(channel=target, text=message)
            logger.info(
                "M3.achieved: shift notification sent to %s for shift starting %s",
                developer,
                shift_date or "now",
            )
            return f"Notification sent to {developer} via Slack."
        except Exception as exc:
            logger.error(
                "M3.missed: notification not sent for %s shift %s — reason: %s",
                developer,
                shift_date or "unknown",
                exc,
            )
            raise


# ------------------------------------------------------------------ #
# All tools registry                                                  #
# ------------------------------------------------------------------ #

ALL_TOOLS = [
    initialize_schedule,
    get_on_duty,
    get_schedule,
    request_swap,
    confirm_swap,
    send_slack_notification,
]
