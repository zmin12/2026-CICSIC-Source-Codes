from sqlalchemy import Column, Date, DateTime, ForeignKey, Integer, String, UniqueConstraint
from database import Base

class MedicineCabinet(Base):
    __tablename__ = "medicine_cabinets"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("user.id"), nullable=False, index=True)
    name = Column(String(50), nullable=False)
    location = Column(String(100))
    status = Column(String(20), default="active")


class CabinetMedicine(Base):
    __tablename__ = "cabinet_medicines"
    __table_args__ = (
        UniqueConstraint("cabinet_id", "medicine_id", name="uq_cabinet_medicine"),
    )

    id = Column(Integer, primary_key=True)
    cabinet_id = Column(Integer, ForeignKey("medicine_cabinets.id"), nullable=False)
    medicine_id = Column(Integer, ForeignKey("medicines.id"), nullable=False)


class CabinetInventory(Base):
    __tablename__ = "cabinet_inventory"

    id = Column(Integer, primary_key=True)
    cabinet_id = Column(Integer, ForeignKey("medicine_cabinets.id"), nullable=False)
    medicine_id = Column(Integer, ForeignKey("medicines.id"), nullable=False)
    quantity = Column(Integer, default=1)
    expire_date = Column(Date)
    created_at = Column(DateTime)
