from datetime import date, datetime, time, timedelta

from fastapi import HTTPException

from core.clock import local_today
from models.medicine_log import MedicineLog
from models.task import MedicineTask
from services.relationship_service import RelationshipService
from services.task_cache_service import TaskCacheService


class TaskQueryService:
    @staticmethod
    def _target_user(db, current_user: dict, elder_id: int | None) -> int:
        target = elder_id or current_user["id"]
        if not RelationshipService.has_permission(
            db,
            current_user,
            target,
            "view_medication",
        ):
            raise HTTPException(status_code=403, detail="无权访问该老人任务")
        return target

    @classmethod
    def list(cls, db, current_user, elder_id=None, target_date: date | None = None):
        user_id = cls._target_user(db, current_user, elder_id)
        query = db.query(MedicineTask).filter(MedicineTask.user_id == user_id)
        if target_date:
            start = datetime.combine(target_date, time.min)
            end = start + timedelta(days=1)
            query = query.filter(
                MedicineTask.scheduled_time >= start,
                MedicineTask.scheduled_time < end,
            )
        return query.order_by(MedicineTask.scheduled_time).all()

    @classmethod
    def today(cls, db, current_user, elder_id=None):
        target_date = local_today()
        user_id = cls._target_user(db, current_user, elder_id)
        cached = TaskCacheService.get(user_id, target_date)
        if cached is not None:
            return cached
        tasks = cls.list(db, current_user, user_id, target_date)
        counts = {"waiting": 0, "reminding": 0, "taken": 0, "missed": 0}
        counts["taken_late"] = 0
        counts["cancelled"] = 0
        for task in tasks:
            if task.status in counts:
                counts[task.status] += 1
        counts["tasks"] = [cls.serialize_task(task) for task in tasks]
        TaskCacheService.set(user_id, target_date, counts)
        return counts

    @classmethod
    def logs(cls, db, current_user, elder_id=None):
        user_id = cls._target_user(db, current_user, elder_id)
        logs = (
            db.query(MedicineLog)
            .filter(MedicineLog.user_id == user_id)
            .order_by(MedicineLog.created_at.desc())
            .all()
        )
        return [
            {
                "id": log.id,
                "task_id": log.task_id,
                "action": log.action,
                "actor_id": log.actor_id,
                "actor_role": log.actor_role,
                "source": log.source,
                "created_at": log.created_at.isoformat(),
            }
            for log in logs
        ]

    @staticmethod
    def serialize_task(task):
        return {
            "id": task.id,
            "plan_id": task.plan_id,
            "user_id": task.user_id,
            "medicine_name": task.medicine_name,
            "dosage": task.dosage,
            "unit": task.unit,
            "instructions": task.instructions,
            "reminder_window_minutes": task.reminder_window_minutes,
            "allow_late_take": task.allow_late_take,
            "late_take_window_minutes": task.late_take_window_minutes,
            "scheduled_time": task.scheduled_time.isoformat(),
            "actual_time": task.actual_time.isoformat() if task.actual_time else None,
            "status": task.status,
        }
