import hashlib

from core.config import settings
from core.redis_client import redis_client


class LoginProtectionService:
    KEY_PREFIX = "rate:login"

    @classmethod
    def _key(cls, username: str, ip_address: str | None) -> str:
        identity = f"{username.strip().lower()}|{ip_address or 'unknown'}"
        digest = hashlib.sha256(identity.encode("utf-8")).hexdigest()
        return f"{cls.KEY_PREFIX}:{digest}"

    @classmethod
    def is_rate_limited(cls, username: str, ip_address: str | None) -> bool:
        try:
            value = redis_client.get(cls._key(username, ip_address))
            return (
                value is not None
                and int(value) >= settings.login_rate_limit_attempts
            )
        except Exception:
            # Known accounts still have database-backed failed-attempt locking.
            return False

    @classmethod
    def record_failure(cls, username: str, ip_address: str | None) -> int | None:
        try:
            key = cls._key(username, ip_address)
            pipe = redis_client.pipeline()
            pipe.incr(key)
            pipe.expire(key, settings.login_rate_limit_window_seconds)
            count, _ = pipe.execute()
            return int(count)
        except Exception:
            return None

    @classmethod
    def clear(cls, username: str, ip_address: str | None) -> None:
        try:
            redis_client.delete(cls._key(username, ip_address))
        except Exception:
            return None
