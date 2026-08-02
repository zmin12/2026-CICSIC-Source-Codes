from datetime import datetime, time, timedelta

from fastapi import HTTPException

from core.clock import local_today
from models.remind_log import RemindLog
from services.relationship_service import RelationshipService


class ReminderService:
    @staticmethod
    def today(db, current_user, elder_id=None):
        target_user_id = elder_id or current_user["id"]
        if not RelationshipService.has_permission(
            db,
            current_user,
            target_user_id,
            "view_medication",
        ):
            raise HTTPException(status_code=403, detail="无权访问该老人提醒")
        start = datetime.combine(local_today(), time.min)
        end = start + timedelta(days=1)
        return (
            db.query(RemindLog)
            .filter(
                RemindLog.user_id == target_user_id,
                RemindLog.created_at >= start,
                RemindLog.created_at < end,
            )
            .order_by(RemindLog.created_at.desc())
            .all()
        )
