from datetime import datetime
import uuid
from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.models.enums import InstitutionStatus, UserRole


_TRIVIAL_PASSWORDS = {"password", "password1", "password1234", "qwerty123", "12345678", "letmein1"}


def validate_password_strength(password: str) -> str:
    if len(password) < 8:
        raise ValueError("Password must be at least 8 characters long.")
    if not any(ch.islower() for ch in password) or not any(ch.isupper() for ch in password):
        raise ValueError("Password must include both uppercase and lowercase letters.")
    if not any(ch.isdigit() for ch in password):
        raise ValueError("Password must include at least one digit.")
    if password.strip().lower() in _TRIVIAL_PASSWORDS:
        raise ValueError("Choose a stronger, non-trivial password.")
    return password


class RegisterRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=150)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    role: UserRole = UserRole.STUDENT
    preferred_language: str | None = Field(default=None, max_length=16)
    preferred_theme: str | None = Field(default=None, max_length=16)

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
    preferred_language: str | None = Field(default=None, max_length=16)
    preferred_theme: str | None = Field(default=None, max_length=16)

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
    totp_code: str | None = Field(default=None, max_length=12)
    recovery_code: str | None = Field(default=None, max_length=24)


class RefreshTokenRequest(BaseModel):
    refresh_token: str = Field(min_length=24, max_length=512)


class LogoutRequest(BaseModel):
    refresh_token: str | None = Field(default=None, max_length=512)


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    token: str = Field(min_length=16, max_length=256)
    new_password: str = Field(min_length=8, max_length=128)

    @field_validator("new_password")
    @classmethod
    def check_password(cls, value: str) -> str:
        return validate_password_strength(value)


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)
    totp_code: str | None = Field(default=None, max_length=12)

    @field_validator("new_password")
    @classmethod
    def check_password(cls, value: str) -> str:
        return validate_password_strength(value)


class MfaStatusResponse(BaseModel):
    totp_enabled: bool
    enrolled_at: datetime | None = None
    has_pending_enrollment: bool
    recovery_codes_remaining: int
    recommended_for_role: bool


class MfaEnrollResponse(BaseModel):
    otpauth_uri: str
    manual_entry_secret: str
    qr_code_data_url: str


class MfaVerifyEnrollmentRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    totp_code: str = Field(min_length=6, max_length=12)


class MfaRecoveryCodesResponse(BaseModel):
    recovery_codes: list[str]
    message: str


class MfaDisableRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    totp_code: str | None = Field(default=None, max_length=12)
    recovery_code: str | None = Field(default=None, max_length=24)


class UserSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: EmailStr
    full_name: str
    role: UserRole
    is_active: bool
    preferred_language: str = "en"
    preferred_theme: str = "system"
    totp_enabled: bool = False
    last_login_at: datetime | None = None
    institution_id: uuid.UUID | None = None
    institution_status: InstitutionStatus | None = None
    can_issue_certificates: bool | None = None


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str | None = None
    token_type: str = "bearer"
    expires_in_minutes: int
    user: UserSummary


class InstitutionRegisterResponse(TokenResponse):
    id: uuid.UUID
    institution_id: uuid.UUID
    institution_status: InstitutionStatus


class LogoutResponse(BaseModel):
    message: str
    access_token: str | None = None
    refresh_token: str | None = None
