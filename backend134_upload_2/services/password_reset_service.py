import hashlib
import secrets
from datetime import timedelta

from fastapi import HTTPException

from core.clock import local_now
from core.config import settings
from models.security import PasswordResetToken
from models.user import User
from services.security_audit_service import SecurityAuditService
from utils.password import hash_password, verify_password


class PasswordResetService:
    @staticmethod
    def _hash(token: str) -> str:
        return hashlib.sha256(token.encode("utf-8")).hexdigest()

    @classmethod
    def request(cls, db, username: str, ip_address: str | None) -> str | None:
        user = db.query(User).filter(User.username == username).first()
        if not user:
            return None

        now = local_now()
        recent = (
            db.query(PasswordResetToken.id)
            .filter(
                PasswordResetToken.user_id == user.id,
                PasswordResetToken.created_at
                >= now
                - timedelta(
                    seconds=settings.password_reset_request_cooldown_seconds
                ),
            )
            .first()
        )
        if recent:
            return None
        db.query(PasswordResetToken).filter(
            PasswordResetToken.user_id == user.id,
            PasswordResetToken.used_at.is_(None),
        ).update({"used_at": now}, synchronize_session=False)

        raw_token = secrets.token_urlsafe(32)
        db.add(
            PasswordResetToken(
                user_id=user.id,
                token_hash=cls._hash(raw_token),
                expires_at=now
                + timedelta(minutes=settings.password_reset_token_minutes),
                requested_ip=ip_address,
            )
        )
        SecurityAuditService.record(
            db,
            event="password_reset_requested",
            outcome="accepted",
            target_user_id=user.id,
            ip_address=ip_address,
        )
        db.commit()
        return raw_token

    @classmethod
    def confirm(
        cls,
        db,
        token: str,
        new_password: str,
        ip_address: str | None,
    ) -> User:
        now = local_now()
        reset = (
            db.query(PasswordResetToken)
            .filter(PasswordResetToken.token_hash == cls._hash(token))
            .with_for_update()
            .first()
        )
        if not reset or reset.used_at is not None or reset.expires_at < now:
            SecurityAuditService.record(
                db,
                event="password_reset_completed",
                outcome="failed",
                ip_address=ip_address,
                detail={"reason": "invalid_or_expired_token"},
            )
            db.commit()
            raise HTTPException(status_code=400, detail="重置令牌无效或已过期")

        user = (
            db.query(User)
            .filter(User.id == reset.user_id)
            .with_for_update()
            .first()
        )
        if not user:
            raise HTTPException(status_code=400, detail="重置令牌无效或已过期")
        if verify_password(new_password, user.password_hash):
            raise HTTPException(status_code=400, detail="新密码不能与当前密码相同")

        was_frozen = user.is_frozen
        user.password_hash = hash_password(new_password)
        user.token_version += 1
        user.failed_login_attempts = 0
        user.locked_until = None
        user.is_frozen = False
        user.frozen_at = None
        user.freeze_reason = None
        reset.used_at = now
        db.query(PasswordResetToken).filter(
            PasswordResetToken.user_id == user.id,
            PasswordResetToken.used_at.is_(None),
        ).update({"used_at": now}, synchronize_session=False)
        SecurityAuditService.record(
            db,
            event="password_reset_completed",
            outcome="success",
            target_user_id=user.id,
            ip_address=ip_address,
            detail={"account_unfrozen": was_frozen},
        )
        db.commit()
        return user
