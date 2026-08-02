from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from core.deps import get_current_user, get_db
from schemas.medicine import MedicinePlanCreate, MedicinePlanUpdate
from services.medicine_service import MedicineService
from utils.response import success


router = APIRouter(prefix="/medicine", tags=["用药计划"])
service = MedicineService()


@router.post("/", summary="新增用药计划")
def add_plan(
    data: MedicinePlanCreate,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    return success(service.add_plan(db, data, user), "用药计划创建成功")


@router.get("/", summary="查询用药计划列表")
def get_plans(
    elder_id: int | None = None,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    return success(service.get_plans(db, user, elder_id))


@router.put("/{plan_id}", summary="修改用药计划")
def update_plan(
    plan_id: int,
    data: MedicinePlanUpdate,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    return success(service.update_plan(db, plan_id, data, user), "修改成功")


@router.delete("/{plan_id}", summary="停用用药计划（软删除）")
def delete_plan(
    plan_id: int,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    service.delete_plan(db, plan_id, user)
    return success(msg="删除成功")
