from fastapi import HTTPException
from sqlalchemy import func

from models.medicine import Medicine


class DrugService:
    @staticmethod
    def _duplicate(db, user_id: int, name: str, exclude_id: int | None = None):
        query = db.query(Medicine.id).filter(
            Medicine.created_by == user_id,
            Medicine.is_active.is_(True),
            func.lower(Medicine.name) == name.strip().lower(),
        )
        if exclude_id is not None:
            query = query.filter(Medicine.id != exclude_id)
        return query.first() is not None

    @classmethod
    def create(cls, db, data, current_user):
        name = data.name.strip()
        if cls._duplicate(db, current_user["id"], name):
            raise HTTPException(status_code=409, detail="药品已存在")
        medicine = Medicine(
            created_by=current_user["id"],
            name=name,
            description=data.description,
        )
        db.add(medicine)
        db.commit()
        db.refresh(medicine)
        return medicine

    @staticmethod
    def list(db, current_user):
        return (
            db.query(Medicine)
            .filter(
                Medicine.is_active.is_(True),
                (
                    (Medicine.created_by == current_user["id"])
                    | (Medicine.created_by.is_(None))
                ),
            )
            .order_by(Medicine.name)
            .all()
        )

    @staticmethod
    def _owned(db, medicine_id: int, current_user):
        medicine = db.get(Medicine, medicine_id)
        if not medicine or not medicine.is_active:
            raise HTTPException(status_code=404, detail="药品不存在")
        if medicine.created_by != current_user["id"]:
            raise HTTPException(status_code=403, detail="只能管理自己创建的药品")
        return medicine

    @classmethod
    def update(cls, db, medicine_id, data, current_user):
        medicine = cls._owned(db, medicine_id, current_user)
        changes = data.model_dump(exclude_unset=True)
        if not changes:
            raise HTTPException(status_code=422, detail="至少提供一个修改字段")
        if "name" in changes:
            name = changes["name"].strip()
            if cls._duplicate(
                db,
                current_user["id"],
                name,
                exclude_id=medicine.id,
            ):
                raise HTTPException(status_code=409, detail="药品已存在")
            medicine.name = name
        if "description" in changes:
            medicine.description = changes["description"]
        db.commit()
        db.refresh(medicine)
        return medicine

    @classmethod
    def delete(cls, db, medicine_id, current_user):
        medicine = cls._owned(db, medicine_id, current_user)
        medicine.is_active = False
        db.commit()

    @staticmethod
    def serialize(medicine):
        return {
            "id": medicine.id,
            "name": medicine.name,
            "description": medicine.description,
            "editable": medicine.created_by is not None,
        }
