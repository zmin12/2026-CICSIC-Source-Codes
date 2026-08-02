from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from core.deps import get_current_user, get_db
from services.reminder_service import ReminderService
from utils.response import success


router = APIRouter(prefix="/reminder", tags=["提醒记录"])


@router.get("/today", summary="查询今日提醒记录")
def today(
    elder_id: int | None = None,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    logs = ReminderService.today(db, user, elder_id)
    return success(
        [
            {
                "id": item.id,
                "task_id": item.task_id,
                "medicine_name": item.medicine_name,
                "channel": item.channel,
                "status": item.status,
                "created_at": item.created_at.isoformat(),
            }
            for item in logs
        ]
    )
