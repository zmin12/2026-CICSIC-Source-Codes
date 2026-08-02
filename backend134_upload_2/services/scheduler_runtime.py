import logging
import signal
import threading

from apscheduler.schedulers.background import BackgroundScheduler

from core.config import settings
from services.scheduler_lease import SchedulerLease
from services.task_engine import TaskEngine


logger = logging.getLogger(__name__)


def build_scheduler() -> BackgroundScheduler:
    scheduler = BackgroundScheduler(daemon=False, timezone=settings.timezone)
    scheduler.add_job(
        TaskEngine.generate_today,
        "cron",
        hour=0,
        minute=0,
        id="generate_daily_tasks",
        replace_existing=True,
        coalesce=True,
        max_instances=1,
    )
    scheduler.add_job(
        TaskEngine.scan,
        "interval",
        minutes=1,
        id="scan_medicine_tasks",
        replace_existing=True,
        coalesce=True,
        max_instances=1,
    )
    return scheduler


def run_scheduler(stop_event: threading.Event | None = None) -> None:
    stop_event = stop_event or threading.Event()
    lease = SchedulerLease()
    if not lease.acquire():
        raise RuntimeError("已有调度器实例持有租约，本实例退出")

    scheduler = build_scheduler()

    def request_stop(*_args):
        stop_event.set()

    for signal_name in ("SIGINT", "SIGTERM"):
        signal_value = getattr(signal, signal_name, None)
        if signal_value is not None:
            signal.signal(signal_value, request_stop)

    try:
        TaskEngine.generate_today()
        scheduler.start()
        logger.info("medicine scheduler started")
        while not stop_event.wait(settings.scheduler_lease_renew_seconds):
            if not lease.renew():
                raise RuntimeError("调度器租约已丢失，本实例停止")
    finally:
        if scheduler.running:
            scheduler.shutdown(wait=False)
        lease.release()
        logger.info("medicine scheduler stopped")
