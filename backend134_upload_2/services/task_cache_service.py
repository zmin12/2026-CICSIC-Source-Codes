import json
from datetime import date

from core.config import settings
from core.redis_client import redis_client


class TaskCacheService:
    @staticmethod
    def _key(user_id: int, target_date: date) -> str:
        return f"tasks:today:{user_id}:{target_date.isoformat()}"

    @classmethod
    def get(cls, user_id: int, target_date: date):
        try:
            value = redis_client.get(cls._key(user_id, target_date))
            return json.loads(value) if value else None
        except Exception:
            return None

    @classmethod
    def set(cls, user_id: int, target_date: date, value) -> None:
        try:
            redis_client.setex(
                cls._key(user_id, target_date),
                settings.today_tasks_cache_seconds,
                json.dumps(value, ensure_ascii=False),
            )
        except Exception:
            return

    @classmethod
    def invalidate(cls, user_id: int, target_date: date | None = None) -> None:
        try:
            if target_date:
                redis_client.delete(cls._key(user_id, target_date))
                return
            keys = redis_client.scan_iter(match=f"tasks:today:{user_id}:*")
            batch = list(keys)
            if batch:
                redis_client.delete(*batch)
        except Exception:
            return
