from datetime import datetime
import uuid
from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.models.enums import InstitutionStatus, UserRole


def validate_password_strength(password: str) -> str:
    if len(password) < 8:
        raise ValueError("Password must be at least 8 characters long.")
    if not any(ch.isalpha() for ch in password) or not any(ch.isdigit() for ch in password):
        raise ValueError("Password must include at least one letter and one digit.")
    return password


class RegisterRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=150)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    role: UserRole = UserRole.STUDENT

    @field_validator("role")
    @classmethod
    def restrict_public_roles(cls, value: UserRole) -> UserRole:
        if value not in (UserRole.STUDENT, UserRole.EMPLOYER):
            raise ValueError(
                "Self-registration is restricted to STUDENT and EMPLOYER accounts. "
                "Use institution onboarding for INSTITUTION accounts."
            )
        return value

    @field_validator("password")
    @classmethod
    def check_password(cls, value: str) -> str:
        return validate_password_strength(value)


class InstitutionRegisterRequest(BaseModel):
    institution_name: str = Field(min_length=3, max_length=255)
    institution_code: str = Field(min_length=2, max_length=32, pattern=r"^[A-Za-z0-9_-]+$")
    registration_number: str = Field(min_length=3, max_length=100)
    institution_type: str = Field(min_length=2, max_length=80)
    affiliated_university: str | None = Field(default=None, max_length=255)
    year_of_establishment: int | None = Field(default=None, ge=1600, le=2100)
    official_email: EmailStr | None = None
    contact_number: str | None = Field(default=None, max_length=30)
    accreditation_details: str | None = Field(default=None, max_length=2000)

    address_line: str | None = Field(default=None, max_length=255)
    country: str = Field(default="India", min_length=2, max_length=100)
    state: str | None = Field(default=None, max_length=100)
    city: str | None = Field(default=None, max_length=100)
    postal_code: str | None = Field(default=None, max_length=32)

    official_domain: str = Field(min_length=3, max_length=255)
    website_url: str | None = Field(default=None, max_length=255)

    rep_full_name: str = Field(min_length=2, max_length=150)
    rep_designation: str = Field(min_length=2, max_length=120)
    rep_email: EmailStr
    rep_phone: str = Field(min_length=6, max_length=30)
    password: str = Field(min_length=8, max_length=128)
    accreditation_disclaimer_accepted: bool

    @field_validator("accreditation_disclaimer_accepted")
    @classmethod
    def must_accept_disclaimer(cls, value: bool) -> bool:
        if not value:
            raise ValueError("You must acknowledge the platform authorization vs. accreditation disclaimer.")
        return value

    @field_validator("password")
    @classmethod
    def check_password(cls, value: str) -> str:
        return validate_password_strength(value)


class AcceptRepresentativeInviteRequest(BaseModel):
    token: str = Field(min_length=16, max_length=256)
    password: str = Field(min_length=8, max_length=128)

    @field_validator("password")
    @classmethod
    def check_password(cls, value: str) -> str:
        return validate_password_strength(value)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class UserSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: EmailStr
    full_name: str
    role: UserRole
    is_active: bool
    last_login_at: datetime | None = None
    institution_id: uuid.UUID | None = None
    institution_status: InstitutionStatus | None = None
    can_issue_certificates: bool | None = None


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in_minutes: int
    user: UserSummary


class InstitutionRegisterResponse(TokenResponse):
    id: uuid.UUID
    institution_id: uuid.UUID
    institution_status: InstitutionStatus


class LogoutResponse(BaseModel):
    message: str
