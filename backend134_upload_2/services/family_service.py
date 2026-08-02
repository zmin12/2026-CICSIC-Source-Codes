import hashlib
import secrets

from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError

from models.family import Household, HouseholdMember
from models.user import User


def hash_invite_code(code: str) -> str:
    return hashlib.sha256(code.encode("utf-8")).hexdigest()


class FamilyService:
    @staticmethod
    def create(db, name: str, current_user: dict):
        invite_code = secrets.token_urlsafe(9)
        household = Household(
            name=name,
            owner_id=current_user["id"],
            invite_code_hash=hash_invite_code(invite_code),
        )
        db.add(household)
        db.flush()
        db.add(
            HouseholdMember(
                household_id=household.id,
                user_id=current_user["id"],
                status="active",
            )
        )
        db.commit()
        db.refresh(household)
        return household, invite_code

    @staticmethod
    def join(db, invite_code: str, current_user: dict):
        household = (
            db.query(Household)
            .filter(
                Household.invite_code_hash == hash_invite_code(invite_code)
            )
            .first()
        )
        if not household:
            raise HTTPException(status_code=404, detail="家庭邀请码无效")
        existing = (
            db.query(HouseholdMember)
            .filter(
                HouseholdMember.household_id == household.id,
                HouseholdMember.user_id == current_user["id"],
            )
            .first()
        )
        if existing:
            if existing.status == "active":
                raise HTTPException(status_code=409, detail="已经是家庭成员")
            return existing
        member = HouseholdMember(
            household_id=household.id,
            user_id=current_user["id"],
            status="pending",
        )
        try:
            db.add(member)
            db.commit()
            db.refresh(member)
        except IntegrityError:
            db.rollback()
            raise HTTPException(status_code=409, detail="加入申请已存在")
        return member

    @staticmethod
    def list_for_user(db, current_user: dict):
        return (
            db.query(Household, HouseholdMember)
            .join(
                HouseholdMember,
                HouseholdMember.household_id == Household.id,
            )
            .filter(HouseholdMember.user_id == current_user["id"])
            .order_by(Household.created_at)
            .all()
        )

    @staticmethod
    def _active_membership(db, household_id: int, user_id: int):
        return (
            db.query(HouseholdMember)
            .filter(
                HouseholdMember.household_id == household_id,
                HouseholdMember.user_id == user_id,
                HouseholdMember.status == "active",
            )
            .first()
        )

    @classmethod
    def list_members(cls, db, household_id: int, current_user: dict):
        household = db.get(Household, household_id)
        if not household:
            raise HTTPException(status_code=404, detail="家庭不存在")
        if not cls._active_membership(db, household_id, current_user["id"]):
            raise HTTPException(status_code=403, detail="无权查看该家庭")
        rows = (
            db.query(HouseholdMember, User)
            .join(User, User.id == HouseholdMember.user_id)
            .filter(HouseholdMember.household_id == household_id)
            .order_by(HouseholdMember.joined_at)
            .all()
        )
        return household, rows

    @staticmethod
    def approve(db, household_id: int, member_id: int, current_user: dict):
        household = db.get(Household, household_id)
        if not household:
            raise HTTPException(status_code=404, detail="家庭不存在")
        if household.owner_id != current_user["id"]:
            raise HTTPException(status_code=403, detail="只有家庭创建者可以审批")
        member = (
            db.query(HouseholdMember)
            .filter(
                HouseholdMember.id == member_id,
                HouseholdMember.household_id == household_id,
            )
            .first()
        )
        if not member:
            raise HTTPException(status_code=404, detail="成员申请不存在")
        member.status = "active"
        db.commit()
        db.refresh(member)
        return member

    @staticmethod
    def reject(db, household_id: int, member_id: int, current_user: dict):
        household = db.get(Household, household_id)
        if not household:
            raise HTTPException(status_code=404, detail="家庭不存在")
        if household.owner_id != current_user["id"]:
            raise HTTPException(status_code=403, detail="只有家庭创建者可以拒绝申请")
        member = (
            db.query(HouseholdMember)
            .filter(
                HouseholdMember.id == member_id,
                HouseholdMember.household_id == household_id,
            )
            .first()
        )
        if not member:
            raise HTTPException(status_code=404, detail="成员申请不存在")
        if member.status != "pending":
            raise HTTPException(status_code=409, detail="只能拒绝待审批申请")
        db.delete(member)
        db.commit()

    @staticmethod
    def remove(db, household_id: int, member_id: int, current_user: dict):
        household = db.get(Household, household_id)
        if not household:
            raise HTTPException(status_code=404, detail="家庭不存在")
        member = (
            db.query(HouseholdMember)
            .filter(
                HouseholdMember.id == member_id,
                HouseholdMember.household_id == household_id,
            )
            .first()
        )
        if not member:
            raise HTTPException(status_code=404, detail="家庭成员不存在")
        is_self = member.user_id == current_user["id"]
        is_owner = household.owner_id == current_user["id"]
        if not is_self and not is_owner:
            raise HTTPException(status_code=403, detail="无权移除该成员")
        if member.user_id == household.owner_id:
            raise HTTPException(status_code=409, detail="家庭创建者不能退出")
        db.delete(member)
        db.commit()

    @staticmethod
    def rotate_invite(db, household_id: int, current_user: dict):
        household = db.get(Household, household_id)
        if not household:
            raise HTTPException(status_code=404, detail="家庭不存在")
        if household.owner_id != current_user["id"]:
            raise HTTPException(status_code=403, detail="只有家庭创建者可以更新邀请码")
        invite_code = secrets.token_urlsafe(9)
        household.invite_code_hash = hash_invite_code(invite_code)
        db.commit()
        return invite_code

    @staticmethod
    def transfer(db, household_id: int, member_id: int, current_user: dict):
        household = db.get(Household, household_id)
        if not household:
            raise HTTPException(status_code=404, detail="家庭不存在")
        if household.owner_id != current_user["id"]:
            raise HTTPException(status_code=403, detail="只有家庭创建者可以转让")
        member = (
            db.query(HouseholdMember)
            .filter(
                HouseholdMember.id == member_id,
                HouseholdMember.household_id == household_id,
                HouseholdMember.status == "active",
            )
            .first()
        )
        if not member:
            raise HTTPException(status_code=404, detail="目标成员不存在或未审批")
        if member.user_id == household.owner_id:
            raise HTTPException(status_code=409, detail="目标已经是家庭创建者")
        household.owner_id = member.user_id
        db.commit()
        return household

    @staticmethod
    def dissolve(db, household_id: int, current_user: dict):
        household = db.get(Household, household_id)
        if not household:
            raise HTTPException(status_code=404, detail="家庭不存在")
        if household.owner_id != current_user["id"]:
            raise HTTPException(status_code=403, detail="只有家庭创建者可以解散")
        db.query(HouseholdMember).filter(
            HouseholdMember.household_id == household_id
        ).delete(synchronize_session=False)
        db.delete(household)
        db.commit()
