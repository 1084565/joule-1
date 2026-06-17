"""
Persistent JSON-based schedule store for the developer on-duty rotation.
All mutations are written atomically (write to temp file, then rename).
"""

import json
import logging
import os
import tempfile
import uuid
from datetime import date, datetime, timedelta
from typing import Any, Optional

logger = logging.getLogger(__name__)

DEFAULT_STORE_PATH = "schedule.json"


def _today() -> str:
    return date.today().isoformat()


def _empty_store() -> dict:
    return {
        "developers": [],
        "cadence_days": 5,  # Mon–Fri working week
        "shifts": [],
        "swap_requests": [],
        "notified": [],
        "history": [],
    }


class ScheduleStore:
    def __init__(self, store_path: Optional[str] = None):
        self.store_path = store_path or os.environ.get(
            "SCHEDULE_STORE_PATH", DEFAULT_STORE_PATH
        )

    # ------------------------------------------------------------------ #
    # Core persistence                                                     #
    # ------------------------------------------------------------------ #

    def load(self) -> dict:
        if not os.path.exists(self.store_path):
            return _empty_store()
        try:
            with open(self.store_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            # Back-fill missing keys from empty store template
            template = _empty_store()
            for key, default in template.items():
                data.setdefault(key, default)
            return data
        except (json.JSONDecodeError, OSError) as exc:
            logger.error("Failed to load schedule store: %s", exc)
            return _empty_store()

    def save(self, data: dict) -> None:
        dir_path = os.path.dirname(os.path.abspath(self.store_path)) or "."
        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=dir_path,
                delete=False,
                suffix=".tmp",
            ) as tmp:
                json.dump(data, tmp, indent=2, default=str)
                tmp_path = tmp.name
            os.replace(tmp_path, self.store_path)
        except OSError as exc:
            logger.error("Failed to save schedule store: %s", exc)
            raise

    # ------------------------------------------------------------------ #
    # Schedule generation                                                  #
    # ------------------------------------------------------------------ #

    @staticmethod
    def _next_monday(from_date: date) -> date:
        """Return from_date itself if it is already a Monday, else the next Monday."""
        days_ahead = (7 - from_date.weekday()) % 7  # weekday(): Mon=0 … Sun=6
        return from_date + timedelta(days=days_ahead)

    def initialize(self, developers: list[str], cadence_days: int = 7) -> dict:
        """Generate a weekly Mo-Fr rotation starting on the coming Monday.

        Each shift spans exactly one working week: Monday → Friday.
        ``cadence_days`` is ignored for date arithmetic (always 7-day calendar
        cadence / 5-day coverage) but stored for informational purposes.
        """
        data = _empty_store()
        data["developers"] = developers
        data["cadence_days"] = 5  # always 5 working days; stored for UI display

        # Always start on a Monday so every shift is a clean Mon-Fri week
        first_monday = self._next_monday(date.today())

        shifts = []
        for i, dev in enumerate(developers):
            monday = first_monday + timedelta(weeks=i)
            friday = monday + timedelta(days=4)  # Mon+4 = Fri
            shifts.append(
                {
                    "developer": dev,
                    "start": monday.isoformat(),
                    "end": friday.isoformat(),
                }
            )
        data["shifts"] = shifts
        self.save(data)
        return data

    # ------------------------------------------------------------------ #
    # Queries                                                              #
    # ------------------------------------------------------------------ #

    def get_current_shift(self, query_date: Optional[str] = None) -> Optional[dict]:
        """Return the shift covering *query_date*, or None.

        Returns None on weekends (Saturday / Sunday) because shifts only run
        Monday through Friday.
        """
        target_str = query_date or _today()
        target = date.fromisoformat(target_str)

        # Weekday 5 = Saturday, 6 = Sunday — no one is on duty
        if target.weekday() >= 5:
            return None

        data = self.load()
        for shift in data["shifts"]:
            if shift["start"] <= target_str <= shift["end"]:
                return shift
        return None

    def get_shifts_for_range(self, start_date: str, end_date: str) -> list[dict]:
        data = self.load()
        result = []
        for shift in data["shifts"]:
            # Include shifts that overlap with the requested range
            if shift["start"] <= end_date and shift["end"] >= start_date:
                result.append(shift)
        return sorted(result, key=lambda s: s["start"])

    def get_history(self) -> list[dict]:
        return self.load().get("history", [])

    # ------------------------------------------------------------------ #
    # Swap requests                                                        #
    # ------------------------------------------------------------------ #

    def add_swap_request(
        self,
        requester: str,
        target: str,
        requester_shift_date: str,
        target_shift_date: str,
    ) -> dict:
        data = self.load()

        # Validate shifts
        requester_shift = self._find_shift(data, requester, requester_shift_date)
        if not requester_shift:
            raise ValueError(
                f"No shift found for {requester} covering {requester_shift_date}"
            )
        target_shift = self._find_shift(data, target, target_shift_date)
        if not target_shift:
            raise ValueError(
                f"No shift found for {target} covering {target_shift_date}"
            )

        swap_id = str(uuid.uuid4())[:8]
        swap_request: dict[str, Any] = {
            "swap_id": swap_id,
            "requester": requester,
            "target": target,
            "requester_shift": requester_shift,
            "target_shift": target_shift,
            "status": "pending",
            "created_at": datetime.utcnow().isoformat(),
        }
        data["swap_requests"].append(swap_request)
        self.save(data)
        return swap_request

    def confirm_swap(self, swap_id: str, confirmer: str) -> dict:
        data = self.load()

        # Find pending request
        request = next(
            (r for r in data["swap_requests"] if r["swap_id"] == swap_id and r["status"] == "pending"),
            None,
        )
        if not request:
            raise ValueError(f"No pending swap request found with id {swap_id}")
        if request["target"] != confirmer:
            raise ValueError(
                f"{confirmer} is not the target of swap {swap_id}. Expected {request['target']}"
            )

        # Swap the developers on their shifts
        req_shift = request["requester_shift"]
        tgt_shift = request["target_shift"]

        for shift in data["shifts"]:
            if shift["start"] == req_shift["start"] and shift["developer"] == request["requester"]:
                shift["developer"] = request["target"]
            elif shift["start"] == tgt_shift["start"] and shift["developer"] == request["target"]:
                shift["developer"] = request["requester"]

        # Update swap request status
        request["status"] = "confirmed"
        request["confirmed_at"] = datetime.utcnow().isoformat()

        # Move to history
        data["history"].append(request)
        data["swap_requests"] = [r for r in data["swap_requests"] if r["swap_id"] != swap_id]

        self.save(data)
        return request

    def mark_notified(self, shift_start: str, developer: str) -> None:
        data = self.load()
        key = f"{developer}:{shift_start}"
        if key not in data["notified"]:
            data["notified"].append(key)
            self.save(data)

    def is_notified(self, shift_start: str, developer: str) -> bool:
        data = self.load()
        key = f"{developer}:{shift_start}"
        return key in data.get("notified", [])

    # ------------------------------------------------------------------ #
    # Internal helpers                                                     #
    # ------------------------------------------------------------------ #

    def _find_shift(self, data: dict, developer: str, shift_date: str) -> Optional[dict]:
        for shift in data["shifts"]:
            if shift["developer"] == developer and shift["start"] <= shift_date <= shift["end"]:
                return shift
        return None


# Module-level singleton
_store: Optional[ScheduleStore] = None


def get_store() -> ScheduleStore:
    global _store
    if _store is None:
        _store = ScheduleStore()
    return _store
