from datetime import datetime

from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, UniqueConstraint

from database import Base


class MedicineLog(Base):
    __tablename__ = "medicine_log"
    __table_args__ = (
        UniqueConstraint("task_id", "action", name="uq_task_action_log"),
    )

    id = Column(Integer, primary_key=True)
    plan_id = Column(Integer, nullable=False, index=True)
    task_id = Column(Integer, nullable=False, index=True)
    user_id = Column(Integer, nullable=False, index=True)
    actor_id = Column(Integer, ForeignKey("user.id"), nullable=True, index=True)
    actor_role = Column(String(20), nullable=True)
    source = Column(String(20), nullable=False, default="system")
    medicine_name = Column(String(100), nullable=False)
    action = Column(String(20), nullable=False)
    created_at = Column(DateTime, nullable=False, default=datetime.now)
