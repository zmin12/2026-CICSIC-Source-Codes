from pydantic import BaseModel, Field


class HouseholdCreate(BaseModel):
    name: str = Field(min_length=1, max_length=80)


class HouseholdJoin(BaseModel):
    invite_code: str = Field(min_length=8, max_length=64)
