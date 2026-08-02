from typing import Literal

from pydantic import BaseModel, Field


class Register(BaseModel):
    username: str = Field(min_length=3, max_length=50)
    password: str = Field(min_length=8, max_length=128)
    role: Literal["elder", "family"]


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=50)
    password: str = Field(min_length=1, max_length=128)


class PasswordChange(BaseModel):
    current_password: str
    new_password: str = Field(min_length=8, max_length=128)


class ForgotPasswordRequest(BaseModel):
    username: str = Field(min_length=1, max_length=50)


class PasswordResetConfirm(BaseModel):
    token: str = Field(min_length=32, max_length=256)
    new_password: str = Field(min_length=8, max_length=128)


class AccountFreezeRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    reason: str | None = Field(default=None, max_length=255)


class AccountDeleteRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    confirmation: Literal["注销账号"]
