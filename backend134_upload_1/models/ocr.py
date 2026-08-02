from datetime import datetime

from sqlalchemy import Column, DateTime, ForeignKey, Integer, JSON, String, Text

from database import Base


class OCRDraft(Base):
    __tablename__ = "ocr_drafts"

    id = Column(Integer, primary_key=True)
    created_by = Column(Integer, ForeignKey("user.id"), nullable=False, index=True)
    elder_id = Column(Integer, ForeignKey("user.id"), nullable=False, index=True)
    original_filename = Column(String(255), nullable=False)
    content_type = Column(String(50), nullable=False)
    file_key = Column(String(255), nullable=False, unique=True)
    file_sha256 = Column(String(64), nullable=False, index=True)
    file_size = Column(Integer, nullable=False)
    provider = Column(String(30), nullable=False)
    status = Column(String(30), nullable=False, index=True)
    raw_text = Column(Text, nullable=True)
    lines_json = Column(JSON, nullable=True)
    extracted_json = Column(JSON, nullable=True)
    confidence_json = Column(JSON, nullable=True)
    warnings_json = Column(JSON, nullable=True)
    error_message = Column(Text, nullable=True)
    plan_id = Column(Integer, ForeignKey("medicine_plan.id"), nullable=True)
    consent_at = Column(DateTime, nullable=False)
    confirmed_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.now)
    updated_at = Column(
        DateTime, nullable=False, default=datetime.now, onupdate=datetime.now
    )
