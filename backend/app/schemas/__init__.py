from typing import Literal

from pydantic import BaseModel, Field, field_validator
import re

Role = Literal["admin", "analyst", "reader"]
_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class _Email(BaseModel):
    email: str

    @field_validator("email")
    @classmethod
    def _check(cls, v: str) -> str:
        v = v.strip().lower()
        if not _EMAIL.match(v) or len(v) > 190:
            raise ValueError("invalid_email")
        return v


class LoginIn(_Email):
    password: str = Field(max_length=200)


class RegisterIn(_Email):
    display_name: str = Field(min_length=2, max_length=120)
    password: str = Field(max_length=200)


class PasswordChangeIn(BaseModel):
    current_password: str = Field(max_length=200)
    new_password: str = Field(max_length=200)


class UserCreateIn(_Email):
    display_name: str = Field(min_length=2, max_length=120)
    password: str = Field(max_length=200)
    role: Role = "analyst"


class UserUpdateIn(BaseModel):
    display_name: str | None = Field(None, min_length=2, max_length=120)
    role: Role | None = None
    active: bool | None = None
    password: str | None = Field(None, max_length=200)


class ShareIn(BaseModel):
    user_id: int


class ReviewIn(BaseModel):
    decision: Literal["confirm", "reject", "reopen", "recategorize"]
    category: str | None = None
    comment: str = Field("", max_length=300)


class ManualDetectionIn(BaseModel):
    page: int = Field(1, ge=1)
    value: str = Field(min_length=1, max_length=300)
    category: str


class ExportIn(BaseModel):
    type: Literal["report_pdf", "report_csv", "redacted"]
    lang: Literal["fr", "en"] = "fr"


class CategoryUpdateIn(BaseModel):
    active: bool | None = None
    threshold: float | None = Field(None, ge=0.05, le=1.0)


class RuleIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    pattern: str = Field(min_length=2, max_length=300)
    category: str
    score: float = Field(0.8, ge=0.1, le=1.0)
    active: bool = True


class SettingsIn(BaseModel):
    max_upload_mb: int | None = Field(None, ge=1, le=200)
    retention_days: int | None = Field(None, ge=0, le=3650)
    ocr_langs: str | None = Field(None, pattern=r"^[a-z_]{3,8}(\+[a-z_]{3,8}){0,3}$")
    ocr_min_quality: int | None = Field(None, ge=0, le=100)
