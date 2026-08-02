from datetime import datetime, timedelta, timezone

from jose import JWTError, jwt

from core.config import settings


def create_access_token(data: dict, expire_minutes: int | None = None):
    payload = data.copy()
    minutes = expire_minutes or settings.access_token_minutes
    payload["exp"] = datetime.now(timezone.utc) + timedelta(minutes=minutes)
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def verify_token(token: str):
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
        )
        return {
            "id": int(payload["sub"]),
            "role": payload["role"],
            "token_version": int(payload.get("ver", 0)),
        }
    except (JWTError, KeyError, TypeError, ValueError):
        return None
