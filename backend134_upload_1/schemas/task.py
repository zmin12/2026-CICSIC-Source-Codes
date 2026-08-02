from datetime import datetime

from pydantic import BaseModel, Field, field_validator


class TaskUpdate(BaseModel):
    scheduled_time: datetime | None = None
    dosage: str | None = Field(default=None, max_length=30)
    unit: str | None = Field(default=None, max_length=20)
    instructions: str | None = Field(default=None, max_length=255)
    reminder_window_minutes: int | None = Field(default=None, ge=1, le=1440)

    @field_validator("scheduled_time")
    @classmethod
    def require_local_naive_datetime(cls, value):
        if value is not None and value.utcoffset() is not None:
            raise ValueError("scheduled_time 必须使用不带时区的中国本地时间")
        return value
