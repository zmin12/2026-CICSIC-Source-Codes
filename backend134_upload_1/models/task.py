from datetime import datetime

from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String, UniqueConstraint

from database import Base


class MedicineTask(Base):
    __tablename__ = "medicine_task"
    __table_args__ = (
        UniqueConstraint(
            "plan_id", "scheduled_time", name="uq_task_plan_scheduled_time"
        ),
    )

    id = Column(Integer, primary_key=True)
    plan_id = Column(
        Integer, ForeignKey("medicine_plan.id"), nullable=False, index=True
    )
    user_id = Column(Integer, ForeignKey("user.id"), nullable=False, index=True)
    device_id = Column(Integer, nullable=True)
    medicine_name = Column(String(100), nullable=False)
    dosage = Column(String(30), nullable=True)
    unit = Column(String(20), nullable=True)
    instructions = Column(String(255), nullable=True)
    reminder_window_minutes = Column(Integer, nullable=False, default=30)
    allow_late_take = Column(Boolean, nullable=False, default=False)
    late_take_window_minutes = Column(Integer, nullable=True)
    scheduled_time = Column(DateTime, nullable=False, index=True)
    actual_time = Column(DateTime, nullable=True)
    status = Column(String(20), nullable=False, default="waiting", index=True)
    created_at = Column(DateTime, nullable=False, default=datetime.now)
    updated_at = Column(
        DateTime, nullable=False, default=datetime.now, onupdate=datetime.now
    )
