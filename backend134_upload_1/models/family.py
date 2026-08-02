from datetime import datetime

from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, UniqueConstraint

from database import Base


class Household(Base):
    __tablename__ = "households"

    id = Column(Integer, primary_key=True)
    name = Column(String(80), nullable=False)
    owner_id = Column(Integer, ForeignKey("user.id"), nullable=False, index=True)
    invite_code_hash = Column(String(64), nullable=False, unique=True)
    created_at = Column(DateTime, nullable=False, default=datetime.now)


class HouseholdMember(Base):
    __tablename__ = "household_members"
    __table_args__ = (
        UniqueConstraint(
            "household_id", "user_id", name="uq_household_member"
        ),
    )

    id = Column(Integer, primary_key=True)
    household_id = Column(
        Integer, ForeignKey("households.id"), nullable=False, index=True
    )
    user_id = Column(Integer, ForeignKey("user.id"), nullable=False, index=True)
    status = Column(String(20), nullable=False, default="pending", index=True)
    joined_at = Column(DateTime, nullable=False, default=datetime.now)
