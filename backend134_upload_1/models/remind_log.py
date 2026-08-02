from datetime import datetime

from sqlalchemy import Column, DateTime, Integer, String

from database import Base


class RemindLog(Base):
    __tablename__ = "remind_logs"

    id = Column(Integer, primary_key=True)
    task_id = Column(Integer, nullable=False, unique=True)
    plan_id = Column(Integer, nullable=False, index=True)
    user_id = Column(Integer, nullable=False, index=True)
    medicine_name = Column(String(100), nullable=False)
    channel = Column(String(20), nullable=False, default="internal")
    status = Column(String(20), nullable=False, default="created")
    created_at = Column(DateTime, nullable=False, default=datetime.now)
