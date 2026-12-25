from datetime import datetime
import uuid
from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

from app.i18n.languages import is_supported_language, normalize_language_code
from app.i18n.themes import is_supported_theme, normalize_theme_mode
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
    preferred_theme: str = "system"
    last_login_at: datetime | None = None
    created_at: datetime


class UserUpdateMe(BaseModel):
    full_name: str = Field(min_length=2, max_length=150)
    preferred_language: str | None = Field(default=None, max_length=16)
    preferred_theme: str | None = Field(default=None, max_length=16)

    @field_validator("preferred_language")
    @classmethod
    def check_language(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if not is_supported_language(value):
            raise ValueError("Unsupported language preference selected.")
        return normalize_language_code(value)

    @field_validator("preferred_theme")
    @classmethod
    def check_theme(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if not is_supported_theme(value):
            raise ValueError("Unsupported theme preference selected.")
        return normalize_theme_mode(value)


class UserPreferencesRead(BaseModel):
    preferred_language: str
    preferred_theme: str = "system"
    language_meta: LanguageMetaRead


class UserPreferencesUpdate(BaseModel):
    preferred_language: str | None = Field(default=None, max_length=16)
    preferred_theme: str | None = Field(default=None, max_length=16)

    @field_validator("preferred_language")
    @classmethod
    def check_language(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if not is_supported_language(value):
            raise ValueError("Unsupported language preference selected.")
        return normalize_language_code(value)

    @field_validator("preferred_theme")
    @classmethod
    def check_theme(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if not is_supported_theme(value):
            raise ValueError("Unsupported theme preference selected.")
        return normalize_theme_mode(value)

    @model_validator(mode="after")
    def require_any_preference(self) -> "UserPreferencesUpdate":
        if self.preferred_language is None and self.preferred_theme is None:
            raise ValueError("Provide preferred_language or preferred_theme to update.")
        return self


class UserStatusUpdate(BaseModel):
    is_active: bool
    reason: str | None = Field(default=None, max_length=500)
