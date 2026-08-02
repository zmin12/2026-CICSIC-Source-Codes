from core.clock import local_today
from database import SessionLocal
from services.task_generation_service import TaskGenerationService
from services.task_scan_service import TaskScanService


class TaskEngine:
    @staticmethod
    def generate_today():
        db = SessionLocal()
        try:
            return TaskGenerationService.generate_for_date(db, local_today())
        finally:
            db.close()

    @staticmethod
    def scan():
        return TaskScanService.scan()
