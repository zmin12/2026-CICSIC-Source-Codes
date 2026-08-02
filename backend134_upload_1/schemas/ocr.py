from datetime import time as time_type

from pydantic import BaseModel, Field

from schemas.medicine import WeekdayCode


class OCRDraftCorrection(BaseModel):
    medicine_name: str | None = Field(default=None, max_length=100)
    dosage: str | None = Field(default=None, max_length=30)
    unit: str | None = Field(default=None, max_length=20)
    instructions: str | None = Field(default=None, max_length=255)
    frequency_per_day: int | None = Field(default=None, ge=1, le=24)
    times: list[time_type] | None = None
    weekday_codes: list[WeekdayCode] | None = None


class OCRDraftConfirm(BaseModel):
    acknowledge_source_checked: bool
    acknowledge_not_medical_advice: bool
