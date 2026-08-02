from core.config import settings
from core.redis_client import redis_client


class RedisLock:
    @staticmethod
    def can_remind(task_id: int) -> bool:
        try:
            return bool(
                redis_client.set(
                    f"lock:reminder:{task_id}",
                    "1",
                    nx=True,
                    ex=settings.reminder_lock_seconds,
                )
            )
        except Exception:
            # Redis outage must not stop the database-backed task workflow.
            return True
