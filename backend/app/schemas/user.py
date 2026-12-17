from datetime import datetime
import uuid
from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.models.enums import UserRole


class UserRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: EmailStr
    full_name: str
    role: UserRole
    is_active: bool
    last_login_at: datetime | None = None
    created_at: datetime


class UserUpdateMe(BaseModel):
    full_name: str = Field(min_length=2, max_length=150)


class UserStatusUpdate(BaseModel):
    is_active: bool
    reason: str | None = Field(default=None, max_length=500)
