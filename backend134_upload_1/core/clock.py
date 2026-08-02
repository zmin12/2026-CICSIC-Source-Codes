from datetime import datetime
from zoneinfo import ZoneInfo

from core.config import settings


def local_now() -> datetime:
    """Return application-local time as a naive datetime for MySQL DATETIME."""
    return datetime.now(ZoneInfo(settings.timezone)).replace(tzinfo=None)


def local_today():
    return local_now().date()
