from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from core.deps import get_current_user, get_db
from schemas.family import HouseholdCreate, HouseholdJoin
from services.family_service import FamilyService
from utils.response import success


router = APIRouter(prefix="/family", tags=["家庭组"])


@router.post("/", summary="创建家庭组")
def create_household(
    data: HouseholdCreate,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    household, invite_code = FamilyService.create(db, data.name, user)
    return success(
        {
            "id": household.id,
            "name": household.name,
            "owner_id": household.owner_id,
            "invite_code": invite_code,
        },
        "家庭创建成功；邀请码只在创建或重置时返回",
    )


@router.post("/join", summary="申请加入家庭组")
def join_household(
    data: HouseholdJoin,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    member = FamilyService.join(db, data.invite_code, user)
    return success(
        {
            "member_id": member.id,
            "household_id": member.household_id,
            "status": member.status,
        },
        "加入申请已提交，等待家庭创建者审批",
    )


@router.get("/", summary="查询我的家庭组")
def list_households(
    db: Session = Depends(get_db), user=Depends(get_current_user)
):
    rows = FamilyService.list_for_user(db, user)
    return success(
        [
            {
                "id": household.id,
                "name": household.name,
                "owner_id": household.owner_id,
                "membership_status": member.status,
            }
            for household, member in rows
        ]
    )


@router.get("/{household_id}/members", summary="查询家庭成员")
def list_members(
    household_id: int,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    household, rows = FamilyService.list_members(db, household_id, user)
    return success(
        {
            "household": {"id": household.id, "name": household.name},
            "members": [
                {
                    "member_id": member.id,
                    "user_id": account.id,
                    "username": account.username,
                    "role": account.role,
                    "status": member.status,
                }
                for member, account in rows
            ],
        }
    )


@router.post(
    "/{household_id}/members/{member_id}/approve",
    summary="审批成员加入申请",
)
def approve_member(
    household_id: int,
    member_id: int,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    member = FamilyService.approve(db, household_id, member_id, user)
    return success({"member_id": member.id, "status": member.status}, "审批成功")


@router.delete(
    "/{household_id}/members/{member_id}/application",
    summary="拒绝成员加入申请",
)
def reject_member(
    household_id: int,
    member_id: int,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    FamilyService.reject(db, household_id, member_id, user)
    return success(msg="申请已拒绝")


@router.delete(
    "/{household_id}/members/{member_id}",
    summary="移除家庭成员",
)
def remove_member(
    household_id: int,
    member_id: int,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    FamilyService.remove(db, household_id, member_id, user)
    return success(msg="成员已移除")


@router.post(
    "/{household_id}/invite-code",
    summary="重置家庭邀请码",
)
def rotate_invite_code(
    household_id: int,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    invite_code = FamilyService.rotate_invite(db, household_id, user)
    return success(
        {"invite_code": invite_code},
        "旧邀请码已失效；新邀请码只返回本次",
    )


@router.post(
    "/{household_id}/owner/{member_id}",
    summary="转让家庭所有者",
)
def transfer_owner(
    household_id: int,
    member_id: int,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    household = FamilyService.transfer(db, household_id, member_id, user)
    return success({"owner_id": household.owner_id}, "家庭创建者已转让")


@router.delete("/{household_id}", summary="解散家庭组")
def dissolve_household(
    household_id: int,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    FamilyService.dissolve(db, household_id, user)
    return success(msg="家庭已解散")
