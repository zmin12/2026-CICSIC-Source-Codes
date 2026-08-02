import secrets

from core.config import settings
from core.redis_client import redis_client


class SchedulerLease:
    RENEW_SCRIPT = """
    if redis.call('get', KEYS[1]) == ARGV[1] then
        return redis.call('expire', KEYS[1], ARGV[2])
    end
    return 0
    """
    RELEASE_SCRIPT = """
    if redis.call('get', KEYS[1]) == ARGV[1] then
        return redis.call('del', KEYS[1])
    end
    return 0
    """

    def __init__(self, client=None):
        self.client = client or redis_client
        self.key = settings.scheduler_lease_key
        self.owner = secrets.token_urlsafe(24)
        self.ttl = settings.scheduler_lease_seconds

    def acquire(self) -> bool:
        try:
            return bool(
                self.client.set(
                    self.key,
                    self.owner,
                    nx=True,
                    ex=self.ttl,
                )
            )
        except Exception as exc:
            raise RuntimeError("Redis不可用，调度器拒绝启动") from exc

    def renew(self) -> bool:
        try:
            return bool(
                self.client.eval(
                    self.RENEW_SCRIPT,
                    1,
                    self.key,
                    self.owner,
                    self.ttl,
                )
            )
        except Exception as exc:
            raise RuntimeError("调度器Redis租约续期失败") from exc

    def release(self) -> None:
        try:
            self.client.eval(
                self.RELEASE_SCRIPT,
                1,
                self.key,
                self.owner,
            )
        except Exception:
            return None
