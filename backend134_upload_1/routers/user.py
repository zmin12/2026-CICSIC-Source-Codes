import ipaddress

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy.orm import Session

from core.config import settings
from core.deps import get_current_user, get_db
from schemas.user import (
    AccountDeleteRequest,
    AccountFreezeRequest,
    ForgotPasswordRequest,
    LoginRequest,
    PasswordChange,
    PasswordResetConfirm,
    Register,
)
from services.password_reset_service import PasswordResetService
from services.security_audit_service import SecurityAuditService
from services.user_service import UserService
from utils.response import success


router = APIRouter(prefix="/user", tags=["用户认证"])


def client_ip(request: Request) -> str | None:
    peer = request.client.host if request.client else None
    if not peer or peer not in settings.trusted_proxy_ips:
        return peer

    forwarded = request.headers.get("x-forwarded-for", "")
    addresses = []
    for raw_address in forwarded.split(","):
        address = raw_address.strip()
        try:
            ipaddress.ip_address(address)
        except ValueError:
            continue
        addresses.append(address)

    for address in reversed(addresses):
        if address not in settings.trusted_proxy_ips:
            return address
    return addresses[0] if addresses else peer


@router.post(
    "/register",
    status_code=status.HTTP_201_CREATED,
    summary="注册用户",
)
def register(data: Register, db: Session = Depends(get_db)):
    user = UserService.register(db, data)
    return {"id": user.id, "username": user.username, "role": user.role}


@router.post("/login", summary="用户登录")
def login(
    data: LoginRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    token = UserService.login(db, data, client_ip(request))
    return {"access_token": token, "token_type": "bearer"}


@router.get("/me", summary="获取当前登录用户")
def me(user=Depends(get_current_user)):
    return user


@router.put("/password", summary="修改登录密码")
def change_password(
    data: PasswordChange,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    UserService.change_password(db, user["id"], data, client_ip(request))
    return {"code": 200, "msg": "密码修改成功", "data": None}


@router.post("/password/forgot", summary="申请重置密码")
def forgot_password(
    data: ForgotPasswordRequest,
    request: Request,
    db: Session = Depends(get_db),
):
    token = PasswordResetService.request(db, data.username, client_ip(request))
    payload = None
    if settings.password_reset_expose_token and token:
        payload = {"reset_token": token}
    return success(
        payload,
        "如果账户存在，密码重置指引将发送到已验证的恢复渠道",
    )


@router.post("/password/reset", summary="使用令牌重置密码")
def reset_password(
    data: PasswordResetConfirm,
    request: Request,
    db: Session = Depends(get_db),
):
    PasswordResetService.confirm(
        db,
        data.token,
        data.new_password,
        client_ip(request),
    )
    return success(msg="密码已重置，账户锁定状态已清除")


@router.post("/freeze", summary="冻结当前账户")
def freeze_account(
    data: AccountFreezeRequest,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    UserService.freeze_account(
        db,
        user["id"],
        data,
        client_ip(request),
    )
    return success(msg="账户已冻结，现有登录凭证已失效")


@router.delete("/me", summary="注销当前账户")
def delete_account(
    data: AccountDeleteRequest,
    request: Request,
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    UserService.delete_account(
        db,
        user["id"],
        data,
        client_ip(request),
    )
    return success(msg="账户已注销，个人资料和授权关系已清除")


@router.get("/security-audit", summary="查询当前账户安全审计")
def security_audit(
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
    user=Depends(get_current_user),
):
    rows = SecurityAuditService.list_for_user(db, user["id"], limit)
    return success([SecurityAuditService.serialize(row) for row in rows])
