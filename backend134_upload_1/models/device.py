from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
)

from database import Base


class Device(Base):
    __tablename__ = "device"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("user.id"), nullable=False, index=True)
    device_name = Column(String(50), nullable=False, default="智能药盒")
    sn_code = Column(String(64), nullable=False, unique=True)
    status = Column(String(20), nullable=False, default="offline")
    last_active = Column(DateTime, nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.now)


class MedicineBox(Base):
    __tablename__ = "medicine_box"
    __table_args__ = (
        UniqueConstraint("device_id", "slot_name", name="uq_device_slot"),
        CheckConstraint("capacity > 0", name="ck_box_capacity_positive"),
        CheckConstraint("current_amount >= 0", name="ck_box_amount_nonnegative"),
        CheckConstraint(
            "current_amount <= capacity", name="ck_box_amount_within_capacity"
        ),
    )

    id = Column(Integer, primary_key=True)
    device_id = Column(Integer, ForeignKey("device.id"), nullable=False, index=True)
    slot_name = Column(String(20), nullable=False)
    medicine_id = Column(
        Integer, ForeignKey("medicines.id"), nullable=True, index=True
    )
    capacity = Column(Integer, nullable=False, default=10)
    current_amount = Column(Integer, nullable=False, default=0)
    updated_at = Column(
        DateTime, nullable=False, default=datetime.now, onupdate=datetime.now
    )


class DeviceLog(Base):
    __tablename__ = "device_logs"

    id = Column(Integer, primary_key=True)
    device_id = Column(Integer, ForeignKey("device.id"), nullable=False, index=True)
    event = Column(String(30), nullable=False, index=True)
    detail = Column(String(255), nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.now, index=True)
