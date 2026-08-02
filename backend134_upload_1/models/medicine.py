from datetime import datetime

from sqlalchemy import (
    Boolean,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Time,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship

from core.clock import local_today
from database import Base


class Medicine(Base):
    __tablename__ = "medicines"

    id = Column(Integer, primary_key=True)
    created_by = Column(
        Integer,
        ForeignKey("user.id"),
        nullable=True,
        index=True,
    )
    name = Column(String(100), nullable=False)
    description = Column(String(255), nullable=True)
    is_active = Column(Boolean, nullable=False, default=True, index=True)


class MedicinePlan(Base):
    __tablename__ = "medicine_plan"
    __table_args__ = (
        UniqueConstraint(
            "source_ocr_draft_id",
            name="uq_medicine_plan_source_ocr_draft",
        ),
    )

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("user.id"), nullable=False, index=True)
    source_ocr_draft_id = Column(Integer, nullable=True, index=True)
    medicine_name = Column(String(100), nullable=False)
    time = Column(Time, nullable=True)
    dosage = Column(String(30), nullable=True)
    unit = Column(String(20), nullable=True)
    instructions = Column(String(255), nullable=True)
    start_date = Column(Date, nullable=False, default=local_today)
    end_date = Column(Date, nullable=True)
    weekdays = Column(String(20), nullable=False, default="0,1,2,3,4,5,6")
    reminder_window_minutes = Column(Integer, nullable=False, default=30)
    allow_late_take = Column(Boolean, nullable=False, default=False)
    late_take_window_minutes = Column(Integer, nullable=True)
    enabled = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime, nullable=False, default=datetime.now)
    updated_at = Column(
        DateTime, nullable=False, default=datetime.now, onupdate=datetime.now
    )
    schedule_times = relationship(
        "MedicinePlanTime",
        cascade="all, delete-orphan",
        order_by="MedicinePlanTime.time",
    )


class MedicinePlanTime(Base):
    __tablename__ = "medicine_plan_times"
    __table_args__ = (
        UniqueConstraint("plan_id", "time", name="uq_plan_schedule_time"),
    )

    id = Column(Integer, primary_key=True)
    plan_id = Column(
        Integer, ForeignKey("medicine_plan.id"), nullable=False, index=True
    )
    time = Column(Time, nullable=False)
