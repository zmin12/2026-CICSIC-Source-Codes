from typing import Literal

from pydantic import BaseModel, Field, model_validator


PermissionScope = Literal[
    "view_medication",
    "manage_plan",
    "confirm_take",
    "view_ocr",
]

DEFAULT_FAMILY_SCOPES = ["view_medication", "manage_plan"]


class RelationCreate(BaseModel):
    family_id: int = Field(gt=0)
    relation: str = Field(default="family", min_length=1, max_length=50)
    scopes: list[PermissionScope] = Field(
        default_factory=lambda: list(DEFAULT_FAMILY_SCOPES)
    )


class RelationUpdate(BaseModel):
    relation: str | None = Field(default=None, min_length=1, max_length=50)
    scopes: list[PermissionScope] | None = None

    @model_validator(mode="after")
    def require_change(self):
        if self.relation is None and self.scopes is None:
            raise ValueError("relation 或 scopes 至少提供一项")
        return self
