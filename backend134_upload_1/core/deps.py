from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from database import SessionLocal
from models.user import User
from utils.jwt_handler import verify_token


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


security = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(security),
    db=Depends(get_db),
):
    if credentials is None:
        raise HTTPException(status_code=401, detail="未登录")
    user = verify_token(credentials.credentials)
    if not user:
        raise HTTPException(status_code=401, detail="登录已失效")
    account = db.get(User, user["id"])
    if not account or account.token_version != user["token_version"]:
        raise HTTPException(status_code=401, detail="登录已失效")
    if account.is_deleted:
        raise HTTPException(status_code=401, detail="账户已注销")
    if account.is_frozen:
        raise HTTPException(status_code=423, detail="账户已冻结")
    return {"id": account.id, "role": account.role}
