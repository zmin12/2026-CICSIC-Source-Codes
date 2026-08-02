from datetime import date, time as time_type
from enum import Enum

from pydantic import BaseModel, ConfigDict, Field, model_validator


class WeekdayCode(str, Enum):
    MON = "MON"
    TUE = "TUE"
    WED = "WED"
    THU = "THU"
    FRI = "FRI"
    SAT = "SAT"
    SUN = "SUN"


WEEKDAY_TO_INDEX = {code: index for index, code in enumerate(WeekdayCode)}
INDEX_TO_WEEKDAY = {index: code.value for code, index in WEEKDAY_TO_INDEX.items()}


class MedicinePlanCreate(BaseModel):
    medicine_name: str = Field(min_length=1, max_length=100)
    time: time_type | None = None
    times: list[time_type] | None = None
    elder_id: int | None = Field(default=None, gt=0)
    dosage: str | None = Field(default=None, max_length=30)
    unit: str | None = Field(default=None, max_length=20)
    instructions: str | None = Field(default=None, max_length=255)
    start_date: date | None = None
    end_date: date | None = None
    weekdays: list[int] | None = None
    weekday_codes: list[WeekdayCode] | None = None
    reminder_window_minutes: int = Field(default=30, ge=1, le=1440)
    allow_late_take: bool = False
    late_take_window_minutes: int | None = Field(default=None, ge=1, le=1440)

    @model_validator(mode="after")
    def validate_schedule(self):
        if self.time is None and not self.times:
            raise ValueError("time 或 times 至少提供一个")
        if any(
            value.utcoffset() is not None
            for value in ([self.time] if self.time else []) + list(self.times or [])
        ):
            raise ValueError("服药时间必须使用不带时区的本地时间")
        if self.weekday_codes is not None:
            self.weekdays = sorted(
                {WEEKDAY_TO_INDEX[code] for code in self.weekday_codes}
            )
        elif self.weekdays is None:
            self.weekdays = list(range(7))
        if any(day < 0 or day > 6 for day in self.weekdays):
            raise ValueError("weekdays 必须为 0 到 6，0 表示星期一")
        self.weekdays = sorted(set(self.weekdays))
        if not self.weekdays:
            raise ValueError("weekdays 不能为空")
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValueError("end_date 不能早于 start_date")
        if self.allow_late_take and self.late_take_window_minutes is None:
            raise ValueError("允许迟服时必须设置 late_take_window_minutes")
        if (
            self.allow_late_take
            and self.late_take_window_minutes <= self.reminder_window_minutes
        ):
            raise ValueError("迟服窗口必须晚于漏服判定窗口")
        if not self.allow_late_take and self.late_take_window_minutes is not None:
            raise ValueError("禁止迟服时不能设置 late_take_window_minutes")
        return self


class MedicinePlanUpdate(BaseModel):
    medicine_name: str | None = Field(default=None, min_length=1, max_length=100)
    time: time_type | None = None
    times: list[time_type] | None = None
    dosage: str | None = Field(default=None, max_length=30)
    unit: str | None = Field(default=None, max_length=20)
    instructions: str | None = Field(default=None, max_length=255)
    start_date: date | None = None
    end_date: date | None = None
    weekdays: list[int] | None = None
    weekday_codes: list[WeekdayCode] | None = None
    reminder_window_minutes: int | None = Field(default=None, ge=1, le=1440)
    allow_late_take: bool | None = None
    late_take_window_minutes: int | None = Field(default=None, ge=1, le=1440)
    enabled: bool | None = None

    @model_validator(mode="after")
    def validate_partial_schedule(self):
        if self.times is not None and not self.times:
            raise ValueError("times 不能为空")
        if any(
            value.utcoffset() is not None
            for value in ([self.time] if self.time else []) + list(self.times or [])
        ):
            raise ValueError("服药时间必须使用不带时区的本地时间")
        if self.weekday_codes is not None:
            self.weekdays = sorted(
                {WEEKDAY_TO_INDEX[code] for code in self.weekday_codes}
            )
        if self.weekdays is not None:
            if not self.weekdays or any(day < 0 or day > 6 for day in self.weekdays):
                raise ValueError("weekdays 必须是非空的 0 到 6 列表")
            self.weekdays = sorted(set(self.weekdays))
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValueError("end_date 不能早于 start_date")
        return self


class MedicinePlanOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    medicine_name: str
    time: time_type | None
    enabled: bool
