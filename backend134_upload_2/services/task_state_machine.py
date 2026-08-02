from datetime import datetime, timedelta

from core.config import settings


class TaskStateMachine:
    WAITING = "waiting"
    REMINDING = "reminding"
    TAKEN = "taken"
    TAKEN_LATE = "taken_late"
    MISSED = "missed"
    CANCELLED = "cancelled"

    TERMINAL = {TAKEN, TAKEN_LATE, MISSED, CANCELLED}

    @classmethod
    def next_state(
        cls,
        scheduled_time: datetime,
        now: datetime,
        current_status: str,
        actual_time: datetime | None = None,
        reminder_window_minutes: int | None = None,
    ) -> str:
        if current_status in cls.TERMINAL:
            return current_status
        if actual_time is not None:
            return cls.TAKEN
        if now < scheduled_time:
            return cls.WAITING
        window = reminder_window_minutes or settings.reminder_window_minutes
        deadline = scheduled_time + timedelta(minutes=window)
        if now <= deadline:
            return cls.REMINDING
        return cls.MISSED

    @classmethod
    def can_take(cls, status: str) -> bool:
        return status in {cls.WAITING, cls.REMINDING}
