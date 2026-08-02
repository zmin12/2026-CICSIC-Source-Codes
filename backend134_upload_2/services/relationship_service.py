from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError

from models.relationship import Relationship
from models.user import User
from services.security_audit_service import SecurityAuditService


class RelationshipService:
    SCOPE_COLUMNS = {
        "view_medication": "can_view_medication",
        "manage_plan": "can_manage_plan",
        "confirm_take": "can_confirm_take",
        "view_ocr": "can_view_ocr",
    }

    @staticmethod
    def _relation(db, elder_id: int, family_id: int):
        return (
            db.query(Relationship)
            .filter(
                Relationship.elder_id == elder_id,
                Relationship.family_id == family_id,
            )
            .first()
        )

    @classmethod
    def scopes(cls, relation: Relationship) -> list[str]:
        return [
            scope
            for scope, column in cls.SCOPE_COLUMNS.items()
            if getattr(relation, column)
        ]

    @classmethod
    def has_permission(
        cls,
        db,
        user: dict,
        elder_id: int,
        scope: str,
    ) -> bool:
        column = cls.SCOPE_COLUMNS.get(scope)
        if not column:
            raise ValueError(f"unknown family permission scope: {scope}")
        elder = db.get(User, elder_id)
        if not elder or elder.role != "elder":
            return False
        if user["role"] == "elder":
            return user["id"] == elder_id
        if user["role"] == "family":
            relation = cls._relation(db, elder_id, user["id"])
            return bool(relation and getattr(relation, column))
        return False

    @classmethod
    def can_access_elder(cls, db, user: dict, elder_id: int) -> bool:
        return cls.has_permission(
            db,
            user,
            elder_id,
            "view_medication",
        )

    @classmethod
    def bind_family(
        cls,
        db,
        elder_id: int,
        family_id: int,
        relation: str,
        scopes: list[str],
    ):
        family = db.get(User, family_id)
        if not family or family.role != "family":
            raise HTTPException(status_code=400, detail="家属用户不存在")
        if elder_id == family_id:
            raise HTTPException(status_code=400, detail="不能绑定自己")

        values = {
            column: scope in scopes
            for scope, column in cls.SCOPE_COLUMNS.items()
        }
        obj = Relationship(
            elder_id=elder_id,
            family_id=family_id,
            relation=relation,
            **values,
        )
        try:
            db.add(obj)
            db.flush()
            SecurityAuditService.record(
                db,
                event="family_permission_granted",
                outcome="success",
                actor_user_id=elder_id,
                target_user_id=family_id,
                detail={"scopes": sorted(scopes)},
            )
            db.commit()
            db.refresh(obj)
        except IntegrityError:
            db.rollback()
            raise HTTPException(status_code=409, detail="关系已存在")
        return obj

    @classmethod
    def list_family(cls, db, elder_id, current_user):
        if not cls.can_access_elder(db, current_user, elder_id):
            raise HTTPException(status_code=403, detail="无权访问该老人")
        query = db.query(Relationship).filter(
            Relationship.elder_id == elder_id
        )
        if current_user["role"] == "family":
            query = query.filter(
                Relationship.family_id == current_user["id"]
            )
        return query.all()

    @classmethod
    def update(cls, db, relation_id, data, current_user):
        obj = db.get(Relationship, relation_id)
        if not obj:
            raise HTTPException(status_code=404, detail="关系不存在")
        if current_user["role"] != "elder" or obj.elder_id != current_user["id"]:
            raise HTTPException(status_code=403, detail="无权修改该关系")
        if data.relation is not None:
            obj.relation = data.relation
        if data.scopes is not None:
            for scope, column in cls.SCOPE_COLUMNS.items():
                setattr(obj, column, scope in data.scopes)
        SecurityAuditService.record(
            db,
            event="family_permission_updated",
            outcome="success",
            actor_user_id=current_user["id"],
            target_user_id=obj.family_id,
            detail={"scopes": cls.scopes(obj)},
        )
        db.commit()
        return obj

    @classmethod
    def delete(cls, db, relation_id, current_user):
        obj = db.get(Relationship, relation_id)
        if not obj:
            raise HTTPException(status_code=404, detail="关系不存在")
        if current_user["role"] != "elder" or obj.elder_id != current_user["id"]:
            raise HTTPException(status_code=403, detail="无权删除该关系")
        family_id = obj.family_id
        previous_scopes = cls.scopes(obj)
        db.delete(obj)
        SecurityAuditService.record(
            db,
            event="family_permission_revoked",
            outcome="success",
            actor_user_id=current_user["id"],
            target_user_id=family_id,
            detail={"scopes": previous_scopes},
        )
        db.commit()
