from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from core.deps import get_current_user, get_db
from schemas.relationship import RelationCreate, RelationUpdate
from services.relationship_service import RelationshipService
from utils.response import success


router = APIRouter(prefix="/relationship", tags=["家庭关系"])


@router.post("/", summary="绑定老人和家属关系")
def create_relation(
    data: RelationCreate,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    if user["role"] != "elder":
        raise HTTPException(status_code=403, detail="只有老人账户可以发起绑定")
    obj = RelationshipService.bind_family(
        db,
        user["id"],
        data.family_id,
        data.relation,
        data.scopes,
    )
    return success(
        {
            "id": obj.id,
            "elder_id": obj.elder_id,
            "family_id": obj.family_id,
            "relation": obj.relation,
            "scopes": RelationshipService.scopes(obj),
        }
    )


@router.get(
    "/family-list/{elder_id}",
    summary="查询老人的家属关系",
)
def family_list(
    elder_id: int,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    data = RelationshipService.list_family(db, elder_id, user)
    return success(
        [
            {
                "id": item.id,
                "elder_id": item.elder_id,
                "family_id": item.family_id,
                "relation": item.relation,
                "scopes": RelationshipService.scopes(item),
            }
            for item in data
        ]
    )


@router.put("/{relation_id}", summary="修改家属称谓和授权范围")
def update_relation(
    relation_id: int,
    data: RelationUpdate,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    obj = RelationshipService.update(db, relation_id, data, user)
    return success(
        {
            "id": obj.id,
            "relation": obj.relation,
            "scopes": RelationshipService.scopes(obj),
        },
        "修改成功",
    )


@router.delete("/{relation_id}", summary="解除老人和家属关系")
def delete_relation(
    relation_id: int,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    RelationshipService.delete(db, relation_id, user)
    return success(msg="删除成功")
