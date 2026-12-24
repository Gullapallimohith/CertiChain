from datetime import datetime
import uuid
from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.i18n.languages import is_supported_language, normalize_language_code
from app.models.enums import UserRole


class LanguageMetaRead(BaseModel):
    code: str
    name: str
    native_name: str
    dir: str
    intl_locale: str
    pdf_font_family: str


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: EmailStr
    full_name: str
    role: UserRole
    is_active: bool
    preferred_language: str = "en"
    last_login_at: datetime | None = None
    created_at: datetime


class UserUpdateMe(BaseModel):
    full_name: str = Field(min_length=2, max_length=150)
    preferred_language: str | None = Field(default=None, max_length=16)

    @field_validator("preferred_language")
    @classmethod
    def check_language(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if not is_supported_language(value):
            raise ValueError("Unsupported language preference selected.")
        return normalize_language_code(value)


class UserPreferencesRead(BaseModel):
    preferred_language: str
    language_meta: LanguageMetaRead


class UserPreferencesUpdate(BaseModel):
    preferred_language: str = Field(min_length=2, max_length=16)

    @field_validator("preferred_language")
    @classmethod
    def check_language(cls, value: str) -> str:
        if not is_supported_language(value):
            raise ValueError("Unsupported language preference selected.")
        return normalize_language_code(value)


class UserStatusUpdate(BaseModel):
    is_active: bool
    reason: str | None = Field(default=None, max_length=500)
