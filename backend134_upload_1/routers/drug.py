from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from core.deps import get_current_user, get_db
from schemas.drug import DrugCreate, DrugUpdate
from services.drug_service import DrugService
from utils.response import success


router = APIRouter(prefix="/drug", tags=["药品管理"])


@router.post("/add", summary="新增药品")
def add_drug(
    data: DrugCreate,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    medicine = DrugService.create(db, data, user)
    return success(DrugService.serialize(medicine))


@router.get("/list", summary="查询药品列表")
def list_drugs(
    db: Session = Depends(get_db), user=Depends(get_current_user)
):
    data = DrugService.list(db, user)
    return success([DrugService.serialize(item) for item in data])


@router.put("/{medicine_id}", summary="修改自建药品")
def update_drug(
    medicine_id: int,
    data: DrugUpdate,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    medicine = DrugService.update(db, medicine_id, data, user)
    return success(DrugService.serialize(medicine), "药品修改成功")


@router.delete("/{medicine_id}", summary="删除自建药品")
def delete_drug(
    medicine_id: int,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    DrugService.delete(db, medicine_id, user)
    return success(msg="药品已删除")
