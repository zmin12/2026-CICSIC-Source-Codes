from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

import models  # noqa: F401 - registers all ORM models
from core.config import settings
from core.exception import global_exception_handler
from core.redis_client import redis_client
from database import Base, SessionLocal, engine
from routers import (
    drug,
    family,
    medicine,
    ocr,
    profile,
    relationship,
    reminder,
    task,
    user,
)


OPENAPI_TAGS = [
    {
        "name": "健康检查",
        "description": "检查 API 服务及其数据库、Redis 依赖是否可用。",
    },
    {
        "name": "用户认证",
        "description": "用户注册、登录、身份查询和密码修改。",
    },
    {
        "name": "用户资料",
        "description": "维护当前登录用户的基础资料。",
    },
    {
        "name": "家庭组",
        "description": "创建家庭、申请加入、审批成员、转让所有者和解散家庭。",
    },
    {
        "name": "家庭关系",
        "description": "维护老人和家属之间的授权关系及关系称谓。",
    },
    {
        "name": "药品管理",
        "description": "维护当前用户创建的药品基础信息。",
    },
    {
        "name": "用药计划",
        "description": "为老人新增、查询、修改和删除用药计划。",
    },
    {
        "name": "OCR用药草稿",
        "description": "识别处方或药品图片并生成待人工校对的草稿；确认后才能创建用药计划。",
    },
    {
        "name": "任务系统",
        "description": "查询服药任务、确认服药、登记补服并查看用药记录。",
    },
    {
        "name": "提醒记录",
        "description": "查询系统自动产生的服药提醒记录。",
    },
]


@asynccontextmanager
async def lifespan(app: FastAPI):
    if settings.auto_create_tables:
        Base.metadata.create_all(bind=engine)
    yield


def create_app() -> FastAPI:
    settings.validate_security()
    app = FastAPI(
        title="智能用药计划管理系统",
        version="0.2.0",
        openapi_tags=OPENAPI_TAGS,
        lifespan=lifespan,
    )
    for router in (
        user.router,
        family.router,
        profile.router,
        medicine.router,
        ocr.router,
        reminder.router,
        relationship.router,
        drug.router,
        task.router,
    ):
        app.include_router(router)

    app.add_exception_handler(Exception, global_exception_handler)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.get("/", tags=["健康检查"], summary="查看 API 服务状态")
    def health():
        return {"status": "ok"}

    @app.get(
        "/health",
        tags=["健康检查"],
        summary="检查数据库与 Redis 健康状态",
    )
    def dependency_health():
        db_status = "ok"
        redis_status = "ok"
        db = SessionLocal()
        try:
            db.execute(text("SELECT 1"))
        except Exception:
            db_status = "error"
        finally:
            db.close()
        try:
            redis_client.ping()
        except Exception:
            redis_status = "degraded"
        payload = {
            "status": "ok" if db_status == "ok" else "error",
            "database": db_status,
            "redis": redis_status,
        }
        if db_status != "ok":
            return JSONResponse(status_code=503, content=payload)
        return payload

    return app


app = create_app()
