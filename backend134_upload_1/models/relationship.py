from sqlalchemy import Boolean, Column, ForeignKey, Integer, String, UniqueConstraint

from database import Base


class Relationship(Base):
    __tablename__ = "relationships"
    __table_args__ = (
        UniqueConstraint("elder_id", "family_id", name="uq_relationship_pair"),
    )

    id = Column(Integer, primary_key=True)
    elder_id = Column(Integer, ForeignKey("user.id"), nullable=False, index=True)
    family_id = Column(Integer, ForeignKey("user.id"), nullable=False, index=True)
    relation = Column(String(50), nullable=False, default="family")
    can_view_medication = Column(Boolean, nullable=False, default=True)
    can_manage_plan = Column(Boolean, nullable=False, default=True)
    can_confirm_take = Column(Boolean, nullable=False, default=False)
    can_manage_device = Column(Boolean, nullable=False, default=False)
    can_view_ocr = Column(Boolean, nullable=False, default=False)
