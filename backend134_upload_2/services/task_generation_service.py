from datetime import date, datetime

from sqlalchemy.exc import IntegrityError

from models.medicine import MedicinePlan
from models.task import MedicineTask
from services.task_cache_service import TaskCacheService


class TaskGenerationService:
    @staticmethod
    def _generate_plan(
        db,
        plan,
        target_date: date,
        not_before: datetime | None = None,
    ) -> int:
        created = 0
        if not plan.enabled or target_date < plan.start_date:
            return 0
        if plan.end_date and target_date > plan.end_date:
            return 0
        weekdays = {int(day) for day in plan.weekdays.split(",")}
        if target_date.weekday() not in weekdays:
            return 0

        schedule_times = [item.time for item in plan.schedule_times]
        if not schedule_times and plan.time:
            schedule_times = [plan.time]

        for plan_time in schedule_times:
            scheduled_time = datetime.combine(target_date, plan_time)
            if not_before is not None and scheduled_time < not_before:
                continue
            exists = (
                db.query(MedicineTask.id)
                .filter(
                    MedicineTask.plan_id == plan.id,
                    MedicineTask.scheduled_time == scheduled_time,
                )
                .first()
            )
            if exists:
                continue

            try:
                with db.begin_nested():
                    db.add(
                        MedicineTask(
                            plan_id=plan.id,
                            user_id=plan.user_id,
                            medicine_name=plan.medicine_name,
                            dosage=plan.dosage,
                            unit=plan.unit,
                            instructions=plan.instructions,
                            reminder_window_minutes=(
                                plan.reminder_window_minutes
                            ),
                            allow_late_take=plan.allow_late_take,
                            late_take_window_minutes=(
                                plan.late_take_window_minutes
                            ),
                            scheduled_time=scheduled_time,
                            status="waiting",
                        )
                    )
                    db.flush()
                created += 1
            except IntegrityError:
                continue
        return created

    @classmethod
    def generate_for_plan_date(
        cls,
        db,
        plan,
        target_date: date,
        *,
        not_before: datetime | None = None,
        commit: bool = True,
    ) -> int:
        created = cls._generate_plan(db, plan, target_date, not_before)
        if commit:
            db.commit()
            TaskCacheService.invalidate(plan.user_id, target_date)
        return created

    @classmethod
    def generate_for_date(cls, db, target_date: date) -> int:
        created = 0
        plans = db.query(MedicinePlan).filter(MedicinePlan.enabled.is_(True)).all()

        for plan in plans:
            created += cls._generate_plan(db, plan, target_date)

        db.commit()
        for user_id in {plan.user_id for plan in plans}:
            TaskCacheService.invalidate(user_id, target_date)
        return created
