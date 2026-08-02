from datetime import datetime

from core.clock import local_now
from core.config import settings
from database import SessionLocal
from models.medicine_log import MedicineLog
from models.remind_log import RemindLog
from models.task import MedicineTask
from services.task_state_machine import TaskStateMachine
from services.redis_lock import RedisLock
from services.task_cache_service import TaskCacheService


class TaskScanService:
    @staticmethod
    def scan(db=None, now: datetime | None = None) -> dict:
        owns_session = db is None
        session = db or SessionLocal()
        changed = 0
        reminders = 0
        missed = 0

        try:
            current_time = now or local_now()
            tasks = (
                session.query(MedicineTask)
                .filter(
                    MedicineTask.status.in_(["waiting", "reminding"]),
                    MedicineTask.scheduled_time <= current_time,
                )
                .order_by(MedicineTask.scheduled_time, MedicineTask.id)
                .limit(settings.task_scan_batch_size)
                .with_for_update(skip_locked=True)
                .all()
            )

            for task in tasks:
                new_status = TaskStateMachine.next_state(
                    task.scheduled_time,
                    current_time,
                    task.status,
                    task.actual_time,
                    task.reminder_window_minutes,
                )
                if new_status == task.status:
                    continue
                if new_status == "reminding" and not RedisLock.can_remind(task.id):
                    continue

                task.status = new_status
                task.updated_at = current_time
                session.add(
                    MedicineLog(
                        plan_id=task.plan_id,
                        task_id=task.id,
                        user_id=task.user_id,
                        actor_id=None,
                        actor_role="system",
                        source="scheduler",
                        medicine_name=task.medicine_name,
                        action=new_status,
                    )
                )
                if new_status == "reminding":
                    session.add(
                        RemindLog(
                            task_id=task.id,
                            plan_id=task.plan_id,
                            user_id=task.user_id,
                            medicine_name=task.medicine_name,
                            channel="internal",
                            status="created",
                        )
                    )
                changed += 1
                reminders += int(new_status == "reminding")
                missed += int(new_status == "missed")
                TaskCacheService.invalidate(task.user_id, current_time.date())

            session.commit()
            return {
                "changed": changed,
                "reminders": reminders,
                "missed": missed,
            }
        except Exception:
            session.rollback()
            raise
        finally:
            if owns_session:
                session.close()
