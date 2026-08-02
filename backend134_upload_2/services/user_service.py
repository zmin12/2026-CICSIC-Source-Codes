import secrets
from datetime import timedelta

from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError

from core.clock import local_now
from core.config import settings
from models.user import User
from models.family import Household, HouseholdMember
from models.medicine import Medicine, MedicinePlan
from models.medicine_log import MedicineLog
from models.ocr import OCRDraft
from models.profile import UserProfile
from models.relationship import Relationship
from models.security import PasswordResetToken
from models.task import MedicineTask
from services.login_protection_service import LoginProtectionService
from services.security_audit_service import SecurityAuditService
from utils.jwt_handler import create_access_token
from utils.password import hash_password, verify_password


class UserService:
    @staticmethod
    def register(db, data):
        if db.query(User).filter(User.username == data.username).first():
            raise HTTPException(status_code=409, detail="用户已存在")
        user = User(
            username=data.username,
            password_hash=hash_password(data.password),
            role=data.role,
        )
        try:
            db.add(user)
            db.flush()
            SecurityAuditService.record(
                db,
                event="account_registered",
                outcome="success",
                actor_user_id=user.id,
                target_user_id=user.id,
            )
            db.commit()
            db.refresh(user)
        except IntegrityError:
            db.rollback()
            raise HTTPException(status_code=409, detail="用户已存在")
        return user

    @staticmethod
    def login(db, data, ip_address: str | None = None):
        rate_limited = LoginProtectionService.is_rate_limited(
            data.username, ip_address
        )
        user = (
            db.query(User)
            .filter(User.username == data.username)
            .with_for_update()
            .first()
        )
        if rate_limited:
            if user:
                SecurityAuditService.record(
                    db,
                    event="login_rate_limited",
                    outcome="blocked",
                    target_user_id=user.id,
                    ip_address=ip_address,
                )
                db.commit()
            raise HTTPException(status_code=429, detail="登录尝试过于频繁，请稍后再试")

        now = local_now()
        if user and user.is_deleted:
            raise HTTPException(status_code=401, detail="用户名或密码错误")

        if user and user.is_frozen:
            SecurityAuditService.record(
                db,
                event="login",
                outcome="blocked",
                target_user_id=user.id,
                ip_address=ip_address,
                detail={"reason": "account_frozen"},
            )
            db.commit()
            raise HTTPException(status_code=423, detail="账户已冻结，请通过密码重置解冻")

        if user and user.locked_until and user.locked_until > now:
            SecurityAuditService.record(
                db,
                event="login",
                outcome="blocked",
                target_user_id=user.id,
                ip_address=ip_address,
                detail={"reason": "temporary_lock"},
            )
            db.commit()
            raise HTTPException(status_code=423, detail="账户暂时锁定，请稍后再试")

        if user and user.locked_until and user.locked_until <= now:
            user.locked_until = None
            user.failed_login_attempts = 0

        if not user or not verify_password(data.password, user.password_hash):
            LoginProtectionService.record_failure(data.username, ip_address)
            if user:
                user.failed_login_attempts += 1
                locked = user.failed_login_attempts >= settings.account_lock_attempts
                if locked:
                    user.locked_until = now + timedelta(
                        minutes=settings.account_lock_minutes
                    )
                SecurityAuditService.record(
                    db,
                    event="login",
                    outcome="failed",
                    target_user_id=user.id,
                    ip_address=ip_address,
                    detail={
                        "failed_attempts": user.failed_login_attempts,
                        "temporarily_locked": locked,
                    },
                )
                db.commit()
                if locked:
                    raise HTTPException(
                        status_code=423,
                        detail="登录失败次数过多，账户已暂时锁定",
                    )
            else:
                db.rollback()
            raise HTTPException(status_code=401, detail="用户名或密码错误")

        user.failed_login_attempts = 0
        user.locked_until = None
        user.last_login_at = now
        SecurityAuditService.record(
            db,
            event="login",
            outcome="success",
            actor_user_id=user.id,
            target_user_id=user.id,
            ip_address=ip_address,
        )
        db.commit()
        LoginProtectionService.clear(data.username, ip_address)
        return create_access_token(
            {
                "sub": str(user.id),
                "role": user.role,
                "ver": user.token_version,
            }
        )

    @staticmethod
    def change_password(db, user_id: int, data, ip_address: str | None = None):
        user = db.get(User, user_id)
        if not user:
            raise HTTPException(status_code=404, detail="用户不存在")
        if not verify_password(data.current_password, user.password_hash):
            raise HTTPException(status_code=400, detail="当前密码错误")
        if verify_password(data.new_password, user.password_hash):
            raise HTTPException(status_code=400, detail="新密码不能与当前密码相同")
        user.password_hash = hash_password(data.new_password)
        user.token_version += 1
        SecurityAuditService.record(
            db,
            event="password_changed",
            outcome="success",
            actor_user_id=user.id,
            target_user_id=user.id,
            ip_address=ip_address,
        )
        db.commit()

    @staticmethod
    def freeze_account(db, user_id: int, data, ip_address: str | None = None):
        user = (
            db.query(User)
            .filter(User.id == user_id)
            .with_for_update()
            .first()
        )
        if not user:
            raise HTTPException(status_code=404, detail="用户不存在")
        if not verify_password(data.current_password, user.password_hash):
            SecurityAuditService.record(
                db,
                event="account_frozen",
                outcome="failed",
                actor_user_id=user.id,
                target_user_id=user.id,
                ip_address=ip_address,
                detail={"reason": "invalid_password"},
            )
            db.commit()
            raise HTTPException(status_code=400, detail="当前密码错误")
        if user.is_frozen:
            return
        user.is_frozen = True
        user.frozen_at = local_now()
        user.freeze_reason = data.reason or "self_service"
        user.token_version += 1
        SecurityAuditService.record(
            db,
            event="account_frozen",
            outcome="success",
            actor_user_id=user.id,
            target_user_id=user.id,
            ip_address=ip_address,
            detail={"reason": user.freeze_reason},
        )
        db.commit()

    @staticmethod
    def delete_account(db, user_id: int, data, ip_address: str | None = None):
        user = (
            db.query(User)
            .filter(User.id == user_id)
            .with_for_update()
            .first()
        )
        if not user or user.is_deleted:
            raise HTTPException(status_code=404, detail="用户不存在")
        if not verify_password(data.current_password, user.password_hash):
            raise HTTPException(status_code=400, detail="当前密码错误")

        owned_household = (
            db.query(Household.id)
            .filter(Household.owner_id == user.id)
            .first()
        )
        if owned_household:
            raise HTTPException(
                status_code=409,
                detail="请先转让或解散自己创建的家庭组",
            )
        related_ocr = (
            db.query(OCRDraft.id)
            .filter(
                (OCRDraft.created_by == user.id)
                | (OCRDraft.elder_id == user.id)
            )
            .first()
        )
        if related_ocr:
            raise HTTPException(
                status_code=409,
                detail="请先删除与当前账户相关的 OCR 草稿",
            )

        now = local_now()
        plans = (
            db.query(MedicinePlan)
            .filter(MedicinePlan.user_id == user.id)
            .all()
        )
        for plan in plans:
            plan.enabled = False

        open_tasks = (
            db.query(MedicineTask)
            .filter(
                MedicineTask.user_id == user.id,
                MedicineTask.status.in_(["waiting", "reminding"]),
            )
            .with_for_update()
            .all()
        )
        for task in open_tasks:
            task.status = "cancelled"
            task.updated_at = now
            db.add(
                MedicineLog(
                    plan_id=task.plan_id,
                    task_id=task.id,
                    user_id=task.user_id,
                    actor_id=user.id,
                    actor_role=user.role,
                    source="account_delete",
                    medicine_name=task.medicine_name,
                    action="cancelled",
                )
            )

        db.query(UserProfile).filter(
            UserProfile.user_id == user.id
        ).delete(synchronize_session=False)
        db.query(Relationship).filter(
            (Relationship.elder_id == user.id)
            | (Relationship.family_id == user.id)
        ).delete(synchronize_session=False)
        db.query(HouseholdMember).filter(
            HouseholdMember.user_id == user.id
        ).delete(synchronize_session=False)
        db.query(PasswordResetToken).filter(
            PasswordResetToken.user_id == user.id,
            PasswordResetToken.used_at.is_(None),
        ).update({"used_at": now}, synchronize_session=False)
        db.query(Medicine).filter(
            Medicine.created_by == user.id
        ).update({"is_active": False}, synchronize_session=False)

        SecurityAuditService.record(
            db,
            event="account_deleted",
            outcome="success",
            actor_user_id=user.id,
            target_user_id=user.id,
            ip_address=ip_address,
        )
        user.username = f"deleted_{user.id}_{secrets.token_hex(8)}"
        user.password_hash = hash_password(secrets.token_urlsafe(48))
        user.token_version += 1
        user.is_deleted = True
        user.deleted_at = now
        user.is_frozen = True
        user.frozen_at = now
        user.freeze_reason = "account_deleted"
        user.failed_login_attempts = 0
        user.locked_until = None
        db.commit()
