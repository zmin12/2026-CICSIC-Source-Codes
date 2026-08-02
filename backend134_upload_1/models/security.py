from datetime import datetime

from sqlalchemy import Column, DateTime, ForeignKey, Integer, String

from database import Base


class PasswordResetToken(Base):
    __tablename__ = "password_reset_tokens"

    id = Column(Integer, primary_key=True)
    user_id = Column(
        Integer,
        ForeignKey("user.id"),
        nullable=False,
        index=True,
    )
    token_hash = Column(String(64), nullable=False, unique=True)
    expires_at = Column(DateTime, nullable=False, index=True)
    used_at = Column(DateTime, nullable=True)
    requested_ip = Column(String(45), nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.now)


class SecurityAuditLog(Base):
    __tablename__ = "security_audit_logs"

    id = Column(Integer, primary_key=True)
    actor_user_id = Column(
        Integer,
        ForeignKey("user.id"),
        nullable=True,
        index=True,
    )
    target_user_id = Column(
        Integer,
        ForeignKey("user.id"),
        nullable=True,
        index=True,
    )
    event = Column(String(50), nullable=False, index=True)
    outcome = Column(String(20), nullable=False, index=True)
    ip_address = Column(String(45), nullable=True)
    detail = Column(String(500), nullable=True)
    created_at = Column(DateTime, nullable=False, default=datetime.now, index=True)
