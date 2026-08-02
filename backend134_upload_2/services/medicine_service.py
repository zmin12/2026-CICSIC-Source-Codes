from fastapi import HTTPException

from core.clock import local_now, local_today
from models.medicine import MedicinePlan, MedicinePlanTime
from models.medicine_log import MedicineLog
from models.task import MedicineTask
from schemas.medicine import INDEX_TO_WEEKDAY
from services.relationship_service import RelationshipService
from services.task_cache_service import TaskCacheService


class MedicineService:
    @staticmethod
    def resolve_target_user(
        db,
        current_user: dict,
        elder_id: int | None,
        scope: str,
    ) -> int:
        if current_user["role"] == "elder":
            if elder_id is not None and elder_id != current_user["id"]:
                raise HTTPException(status_code=403, detail="无权配置其他老人")
            return current_user["id"]
        if current_user["role"] == "family" and elder_id:
            if RelationshipService.has_permission(
                db,
                current_user,
                elder_id,
                scope,
            ):
                return elder_id
        raise HTTPException(status_code=403, detail="未绑定该老人")

    @staticmethod
    def _normalize_times(primary_time, times):
        values = list(times or [])
        if primary_time is not None:
            values.append(primary_time)
        return sorted(set(values))

    def add_plan(
        self,
        db,
        plan_data,
        current_user,
        *,
        commit: bool = True,
        source_ocr_draft_id: int | None = None,
    ):
        target_user_id = self.resolve_target_user(
            db,
            current_user,
            plan_data.elder_id,
            "manage_plan",
        )
        schedule_times = self._normalize_times(plan_data.time, plan_data.times)
        plan = MedicinePlan(
            user_id=target_user_id,
            source_ocr_draft_id=source_ocr_draft_id,
            medicine_name=plan_data.medicine_name,
            time=schedule_times[0],
            dosage=plan_data.dosage,
            unit=plan_data.unit,
            instructions=plan_data.instructions,
            start_date=plan_data.start_date or local_today(),
            end_date=plan_data.end_date,
            weekdays=",".join(str(day) for day in plan_data.weekdays),
            reminder_window_minutes=plan_data.reminder_window_minutes,
            allow_late_take=plan_data.allow_late_take,
            late_take_window_minutes=plan_data.late_take_window_minutes,
            enabled=True,
        )
        plan.schedule_times = [
            MedicinePlanTime(time=value) for value in schedule_times
        ]
        db.add(plan)
        db.flush()
        db.refresh(plan)
        from services.task_generation_service import TaskGenerationService

        TaskGenerationService.generate_for_plan_date(
            db,
            plan,
            local_today(),
            not_before=local_now(),
            commit=False,
        )
        if commit:
            db.commit()
        db.refresh(plan)
        if commit:
            TaskCacheService.invalidate(target_user_id)
        return self._serialize(plan)

    def get_plans(self, db, current_user, elder_id=None):
        target_user_id = self.resolve_target_user(
            db,
            current_user,
            elder_id,
            "view_medication",
        )
        plans = (
            db.query(MedicinePlan)
            .filter(
                MedicinePlan.user_id == target_user_id,
                MedicinePlan.enabled.is_(True),
            )
            .order_by(MedicinePlan.time)
            .all()
        )
        return [self._serialize(plan) for plan in plans]

    def update_plan(self, db, plan_id, plan_data, current_user):
        plan = db.get(MedicinePlan, plan_id)
        if not plan:
            raise HTTPException(status_code=404, detail="计划不存在")
        self.resolve_target_user(
            db,
            current_user,
            plan.user_id,
            "manage_plan",
        )
        changes = plan_data.model_dump(exclude_unset=True)
        task_affecting_fields = {
            "medicine_name",
            "time",
            "times",
            "dosage",
            "unit",
            "instructions",
            "start_date",
            "end_date",
            "weekdays",
            "weekday_codes",
            "reminder_window_minutes",
            "allow_late_take",
            "late_take_window_minutes",
            "enabled",
        }
        rebuild_future_tasks = bool(task_affecting_fields.intersection(changes))
        changes.pop("weekday_codes", None)
        for required_field in (
            "medicine_name",
            "start_date",
            "weekdays",
            "reminder_window_minutes",
            "allow_late_take",
            "enabled",
        ):
            if required_field in changes and changes[required_field] is None:
                raise HTTPException(
                    status_code=422,
                    detail=f"{required_field} 不能为 null",
                )

        has_schedule_change = "time" in changes or "times" in changes
        if has_schedule_change:
            schedule_times = self._normalize_times(
                changes.pop("time", None), changes.pop("times", None)
            )
            if not schedule_times:
                raise HTTPException(status_code=422, detail="服药时间不能为空")
            plan.time = schedule_times[0]
            plan.schedule_times = [
                MedicinePlanTime(time=value) for value in schedule_times
            ]

        if "weekdays" in changes:
            changes["weekdays"] = ",".join(
                str(day) for day in changes["weekdays"]
            )
        for field, value in changes.items():
            setattr(plan, field, value)

        if plan.end_date and plan.end_date < plan.start_date:
            raise HTTPException(status_code=422, detail="结束日期不能早于开始日期")
        if plan.allow_late_take and not plan.late_take_window_minutes:
            raise HTTPException(
                status_code=422,
                detail="允许迟服时必须设置迟服时间窗口",
            )
        if (
            plan.allow_late_take
            and plan.late_take_window_minutes
            <= plan.reminder_window_minutes
        ):
            raise HTTPException(status_code=422, detail="迟服窗口必须晚于漏服判定窗口")
        if not plan.allow_late_take:
            plan.late_take_window_minutes = None

        now = local_now()
        if rebuild_future_tasks:
            future_tasks = (
                db.query(MedicineTask)
                .filter(
                    MedicineTask.plan_id == plan.id,
                    MedicineTask.scheduled_time > now,
                    MedicineTask.status.in_(["waiting", "cancelled"]),
                )
                .all()
            )
            for task in future_tasks:
                db.delete(task)
            db.flush()
            if plan.enabled:
                from services.task_generation_service import TaskGenerationService

                TaskGenerationService.generate_for_plan_date(
                    db,
                    plan,
                    local_today(),
                    not_before=now,
                    commit=False,
                )
        if not plan.enabled:
            self._cancel_open_tasks(db, plan.id, now, current_user)

        db.commit()
        db.refresh(plan)
        TaskCacheService.invalidate(plan.user_id)
        return self._serialize(plan)

    def delete_plan(self, db, plan_id, current_user):
        plan = db.get(MedicinePlan, plan_id)
        if not plan:
            raise HTTPException(status_code=404, detail="计划不存在")
        self.resolve_target_user(
            db,
            current_user,
            plan.user_id,
            "manage_plan",
        )
        user_id = plan.user_id
        # Plans are always soft-deleted to preserve OCR provenance and audit history.
        plan.enabled = False
        self._cancel_open_tasks(db, plan.id, local_now(), current_user)
        db.commit()
        TaskCacheService.invalidate(user_id)

    @staticmethod
    def _cancel_open_tasks(db, plan_id: int, now, actor: dict):
        tasks = (
            db.query(MedicineTask)
            .filter(
                MedicineTask.plan_id == plan_id,
                MedicineTask.status.in_(["waiting", "reminding"]),
            )
            .with_for_update()
            .all()
        )
        for task in tasks:
            task.status = "cancelled"
            task.updated_at = now
            db.add(
                MedicineLog(
                    plan_id=task.plan_id,
                    task_id=task.id,
                    user_id=task.user_id,
                    actor_id=actor["id"],
                    actor_role=actor["role"],
                    source="api",
                    medicine_name=task.medicine_name,
                    action="cancelled",
                )
            )

    @staticmethod
    def _serialize(plan):
        times = [item.time.strftime("%H:%M") for item in plan.schedule_times]
        if not times and plan.time:
            times = [plan.time.strftime("%H:%M")]
        return {
            "id": plan.id,
            "user_id": plan.user_id,
            "medicine_name": plan.medicine_name,
            "time": times[0] if times else None,
            "times": times,
            "dosage": plan.dosage,
            "unit": plan.unit,
            "instructions": plan.instructions,
            "start_date": plan.start_date.isoformat(),
            "end_date": plan.end_date.isoformat() if plan.end_date else None,
            "weekdays": [int(day) for day in plan.weekdays.split(",")],
            "weekday_codes": [
                INDEX_TO_WEEKDAY[int(day)] for day in plan.weekdays.split(",")
            ],
            "reminder_window_minutes": plan.reminder_window_minutes,
            "allow_late_take": plan.allow_late_take,
            "late_take_window_minutes": plan.late_take_window_minutes,
            "enabled": plan.enabled,
        }
