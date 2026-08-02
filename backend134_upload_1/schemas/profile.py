from pydantic import BaseModel, Field


class ProfileCreate(BaseModel):
    real_name: str | None = Field(default=None, max_length=50)
    age: int | None = Field(default=None, ge=0, le=130)
    gender: str | None = Field(default=None, max_length=10)
    phone: str | None = Field(default=None, max_length=20)
    address: str | None = Field(default=None, max_length=255)


class ProfileUpdate(ProfileCreate):
    pass
