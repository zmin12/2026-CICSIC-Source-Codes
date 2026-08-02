from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from core.deps import get_current_user, get_db
from schemas.profile import ProfileCreate, ProfileUpdate
from services.profile_service import ProfileService
from utils.response import success


router = APIRouter(prefix="/profile", tags=["用户资料"])


def serialize(profile):
    return {
        "id": profile.id,
        "user_id": profile.user_id,
        "real_name": profile.real_name,
        "age": profile.age,
        "gender": profile.gender,
        "phone": profile.phone,
        "address": profile.address,
    }


@router.get("/me", summary="获取当前用户资料")
def me(db: Session = Depends(get_db), user=Depends(get_current_user)):
    profile = ProfileService.get(db, user["id"])
    return success(serialize(profile))


@router.post("/", summary="创建当前用户资料")
def create_profile(
    data: ProfileCreate,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    profile = ProfileService.create(db, user["id"], data)
    return success(serialize(profile), "创建成功")


@router.put("/", summary="更新当前用户资料")
def update_profile(
    data: ProfileUpdate,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    profile = ProfileService.update(db, user["id"], data)
    return success(serialize(profile), "更新成功")
