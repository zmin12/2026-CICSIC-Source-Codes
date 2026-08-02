from datetime import timedelta

from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError

from core.clock import local_now
from models.medicine_log import MedicineLog
from models.task import MedicineTask
from services.relationship_service import RelationshipService
from services.task_cache_service import TaskCacheService
from services.task_state_machine import TaskStateMachine


class TaskActionService:
    @staticmethod
    def _get_locked(db, task_id):
        task = (
            db.query(MedicineTask)
            .filter(MedicineTask.id == task_id)
            .with_for_update()
            .first()
        )
        if not task:
            raise HTTPException(status_code=404, detail="任务不存在")
        return task

    @staticmethod
    def _check_access(db, task, current_user):
        if not RelationshipService.has_permission(
            db,
            current_user,
            task.user_id,
            "confirm_take",
        ):
            raise HTTPException(status_code=403, detail="无权操作该任务")

    @classmethod
    def take(cls, db, task_id: int, current_user: dict, now=None):
        task = cls._get_locked(db, task_id)
        cls._check_access(db, task, current_user)
        if task.status == TaskStateMachine.TAKEN:
            return task
        if not TaskStateMachine.can_take(task.status):
            raise HTTPException(status_code=409, detail="当前任务状态不能确认按时服药")

        actual_time = now or local_now()
        effective_status = TaskStateMachine.next_state(
            task.scheduled_time,
            actual_time,
            task.status,
            task.actual_time,
            task.reminder_window_minutes,
        )
        if effective_status == TaskStateMachine.WAITING:
            raise HTTPException(status_code=409, detail="尚未到服药时间")
        if effective_status == TaskStateMachine.MISSED:
            task.status = TaskStateMachine.MISSED
            task.updated_at = actual_time
            db.add(
                MedicineLog(
                    plan_id=task.plan_id,
                    task_id=task.id,
                    user_id=task.user_id,
                    actor_id=current_user["id"],
                    actor_role=current_user["role"],
                    source="api",
                    medicine_name=task.medicine_name,
                    action=TaskStateMachine.MISSED,
                )
            )
            db.commit()
            TaskCacheService.invalidate(
                task.user_id, task.scheduled_time.date()
            )
            raise HTTPException(
                status_code=409,
                detail="已超过按时服药窗口，任务已标记为漏服",
            )

        task.status = TaskStateMachine.TAKEN
        task.actual_time = actual_time
        task.updated_at = actual_time
        db.add(
            MedicineLog(
                plan_id=task.plan_id,
                task_id=task.id,
                user_id=task.user_id,
                actor_id=current_user["id"],
                actor_role=current_user["role"],
                source="api",
                medicine_name=task.medicine_name,
                action=TaskStateMachine.TAKEN,
            )
        )
        db.commit()
        db.refresh(task)
        TaskCacheService.invalidate(task.user_id, task.scheduled_time.date())
        return task

    @classmethod
    def update_waiting(cls, db, task_id: int, data, current_user: dict):
        task = cls._get_locked(db, task_id)
        cls._check_access(db, task, current_user)
        now = local_now()
        if task.status != TaskStateMachine.WAITING or task.scheduled_time <= now:
            raise HTTPException(status_code=409, detail="只能修改尚未到执行时间的任务")

        old_date = task.scheduled_time.date()
        changes = data.model_dump(exclude_unset=True)
        new_time = changes.get("scheduled_time")
        if new_time is not None and new_time <= now:
            raise HTTPException(status_code=422, detail="任务时间必须晚于当前时间")
        for field, value in changes.items():
            setattr(task, field, value)
        try:
            db.commit()
            db.refresh(task)
        except IntegrityError:
            db.rollback()
            raise HTTPException(status_code=409, detail="该计划在目标时间已有任务")
        TaskCacheService.invalidate(task.user_id, old_date)
        TaskCacheService.invalidate(task.user_id, task.scheduled_time.date())
        return task

    @classmethod
    def take_late(cls, db, task_id: int, current_user: dict, now=None):
        task = cls._get_locked(db, task_id)
        cls._check_access(db, task, current_user)
        if task.status == TaskStateMachine.TAKEN_LATE:
            return task
        if task.status != TaskStateMachine.MISSED:
            raise HTTPException(status_code=409, detail="只有漏服任务可以登记迟服")
        if not task.allow_late_take or not task.late_take_window_minutes:
            raise HTTPException(status_code=409, detail="该计划未允许迟服")

        actual_time = now or local_now()
        deadline = task.scheduled_time + timedelta(
            minutes=task.late_take_window_minutes
        )
        if actual_time > deadline:
            raise HTTPException(status_code=409, detail="已超过允许的迟服时间窗口")

        task.status = TaskStateMachine.TAKEN_LATE
        task.actual_time = actual_time
        task.updated_at = actual_time
        db.add(
            MedicineLog(
                plan_id=task.plan_id,
                task_id=task.id,
                user_id=task.user_id,
                actor_id=current_user["id"],
                actor_role=current_user["role"],
                source="api",
                medicine_name=task.medicine_name,
                action=TaskStateMachine.TAKEN_LATE,
            )
        )
        db.commit()
        db.refresh(task)
        TaskCacheService.invalidate(task.user_id, task.scheduled_time.date())
        return task
