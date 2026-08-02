from datetime import date

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from core.deps import get_current_user, get_db
from schemas.task import TaskUpdate
from services.task_action_service import TaskActionService
from services.task_query_service import TaskQueryService
from utils.response import success


router = APIRouter(prefix="/task", tags=["任务系统"])


@router.get("/today", summary="查询今日服药任务")
def today(
    elder_id: int | None = None,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    return success(TaskQueryService.today(db, user, elder_id))


@router.get("/list", summary="按日期查询服药任务")
def list_tasks(
    elder_id: int | None = None,
    target_date: date | None = None,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    tasks = TaskQueryService.list(db, user, elder_id, target_date)
    return success([TaskQueryService.serialize_task(task) for task in tasks])


@router.post("/take/{task_id}", summary="确认按时服药")
def take(
    task_id: int,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    task = TaskActionService.take(db, task_id, user)
    return success(TaskQueryService.serialize_task(task), "服药状态已确认")


@router.post("/late-take/{task_id}", summary="登记补服")
def take_late(
    task_id: int,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    task = TaskActionService.take_late(db, task_id, user)
    return success(TaskQueryService.serialize_task(task), "迟服状态已记录")


@router.put("/{task_id}", summary="修改待执行任务")
def update_waiting_task(
    task_id: int,
    data: TaskUpdate,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    task = TaskActionService.update_waiting(db, task_id, data, user)
    return success(TaskQueryService.serialize_task(task), "待执行任务已修改")


@router.get("/logs", summary="查询用药记录")
def logs(
    elder_id: int | None = None,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    return success(TaskQueryService.logs(db, user, elder_id))
