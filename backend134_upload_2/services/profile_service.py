from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError

from models.profile import UserProfile


class ProfileService:
    @staticmethod
    def get(db, user_id):
        profile = (
            db.query(UserProfile).filter(UserProfile.user_id == user_id).first()
        )
        if not profile:
            raise HTTPException(status_code=404, detail="资料不存在")
        return profile

    @staticmethod
    def create(db, user_id, data):
        profile = UserProfile(user_id=user_id, **data.model_dump())
        try:
            db.add(profile)
            db.commit()
            db.refresh(profile)
        except IntegrityError:
            db.rollback()
            raise HTTPException(status_code=409, detail="资料已存在")
        return profile

    @classmethod
    def update(cls, db, user_id, data):
        profile = cls.get(db, user_id)
        for field, value in data.model_dump(exclude_unset=True).items():
            setattr(profile, field, value)
        db.commit()
        db.refresh(profile)
        return profile
