"""
Background notification scheduler for the developer on-duty agent.
Runs every hour and sends Slack notifications to upcoming on-duty developers.
"""

import logging
import os
import threading
import time
from datetime import date, datetime, timedelta

logger = logging.getLogger(__name__)


class NotificationScheduler:
    """Background thread that checks for upcoming shifts and sends Slack notifications."""

    def __init__(self, check_interval_seconds: int = 3600):
        self.check_interval = check_interval_seconds
        self._thread: threading.Thread | None = None
        self._stop_event = threading.Event()

    def start(self) -> None:
        """Start the scheduler thread if SLACK_BOT_TOKEN is configured."""
        if not os.environ.get("SLACK_BOT_TOKEN"):
            logger.info(
                "SLACK_BOT_TOKEN not set — notification scheduler will not start."
            )
            return
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._run, name="notification-scheduler", daemon=True
        )
        self._thread.start()
        logger.info("Notification scheduler started (interval: %ds)", self.check_interval)

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread:
            self._thread.join(timeout=5)

    def _run(self) -> None:
        while not self._stop_event.is_set():
            try:
                self._check_and_notify()
            except Exception as exc:
                logger.error("Notification scheduler error: %s", exc)
            self._stop_event.wait(timeout=self.check_interval)

    def _check_and_notify(self) -> None:
        from store import get_store
        from tools import send_slack_notification

        store = get_store()
        hours_before = int(os.environ.get("NOTIFICATION_HOURS_BEFORE", "24"))
        now = datetime.utcnow()
        notify_cutoff = now + timedelta(hours=hours_before)
        notify_cutoff_date = notify_cutoff.date().isoformat()
        today = date.today().isoformat()

        shifts = store.get_shifts_for_range(today, notify_cutoff_date)
        for shift in shifts:
            developer = shift["developer"]
            shift_start = shift["start"]

            if store.is_notified(shift_start, developer):
                continue

            message = (
                f":rotating_light: Reminder: You are on duty starting *{shift_start}* "
                f"until *{shift['end']}*. Make sure you are available!"
            )
            try:
                send_slack_notification.invoke(
                    {
                        "developer": developer,
                        "message": message,
                        "shift_date": shift_start,
                    }
                )
                store.mark_notified(shift_start, developer)
                logger.info(
                    "Advance notification sent to %s for shift %s", developer, shift_start
                )
            except Exception as exc:
                logger.error(
                    "Failed to send advance notification to %s for shift %s: %s",
                    developer,
                    shift_start,
                    exc,
                )


# Module-level singleton
_scheduler = NotificationScheduler()


def start_scheduler() -> None:
    _scheduler.start()


def stop_scheduler() -> None:
    _scheduler.stop()
