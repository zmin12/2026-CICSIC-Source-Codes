from sqlalchemy import Column, Integer, String, ForeignKey
from database import Base


class UserProfile(Base):
    __tablename__ = "user_profiles"

    id = Column(Integer, primary_key=True)

    user_id = Column(
        Integer, ForeignKey("user.id"), nullable=False, unique=True
    )

    real_name = Column(String(50), nullable=True)
    age = Column(Integer, nullable=True)
    gender = Column(String(10), nullable=True)
    phone = Column(String(20), nullable=True)
    address = Column(String(255), nullable=True)
