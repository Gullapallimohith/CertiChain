from datetime import datetime
import uuid
from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.models.enums import StudentAcademicStatus, StudentLinkStatus


class StudentCreate(BaseModel):
    registration_number: str = Field(min_length=2, max_length=100)
    roll_number: str | None = Field(default=None, max_length=100)
    full_name: str = Field(min_length=2, max_length=150)
    email: EmailStr
    department: str = Field(min_length=2, max_length=150)
    program: str = Field(min_length=2, max_length=150)
    specialization: str | None = Field(default=None, max_length=150)
    academic_year: str | None = Field(default=None, max_length=32)
    enrollment_year: int | None = Field(default=None, ge=1950, le=2100)
    graduation_year: int | None = Field(default=None, ge=1950, le=2100)
    academic_status: StudentAcademicStatus = StudentAcademicStatus.ACTIVE
    cgpa_or_percentage: str | None = Field(default=None, max_length=32)
    honors_or_distinctions: str | None = Field(default=None, max_length=255)

    @field_validator("graduation_year")
    @classmethod
    def check_grad_year(cls, value: int | None, info) -> int | None:
        enrollment = info.data.get("enrollment_year")
        if value is not None and enrollment is not None and value < enrollment:
            raise ValueError("Graduation year cannot be earlier than admission/enrollment year.")
        return value


class StudentUpdate(BaseModel):
    roll_number: str | None = Field(default=None, max_length=100)
    full_name: str | None = Field(default=None, min_length=2, max_length=150)
    email: EmailStr | None = None
    department: str | None = Field(default=None, min_length=2, max_length=150)
    program: str | None = Field(default=None, min_length=2, max_length=150)
    specialization: str | None = Field(default=None, max_length=150)
    academic_year: str | None = Field(default=None, max_length=32)
    enrollment_year: int | None = Field(default=None, ge=1950, le=2100)
    graduation_year: int | None = Field(default=None, ge=1950, le=2100)
    academic_status: StudentAcademicStatus | None = None
    cgpa_or_percentage: str | None = Field(default=None, max_length=32)
    honors_or_distinctions: str | None = Field(default=None, max_length=255)


class StudentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    institution_id: uuid.UUID
    user_id: uuid.UUID | None = None
    registration_number: str
    roll_number: str | None = None
    full_name: str
    email: EmailStr
    department: str
    program: str
    specialization: str | None = None
    academic_year: str | None = None
    enrollment_year: int | None = None
    graduation_year: int | None = None
    academic_status: StudentAcademicStatus
    is_archived: bool
    cgpa_or_percentage: str | None = None
    honors_or_distinctions: str | None = None
    has_photo: bool = False
    link_status: StudentLinkStatus
    link_invited_at: datetime | None = None
    link_verified_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class StudentListResponse(BaseModel):
    items: list[StudentRead]
    total: int
    page: int
    page_size: int
    stats: dict[str, int]
    departments: list[str]
    programs: list[str]


class StudentLinkInviteResponse(BaseModel):
    student_id: uuid.UUID
    link_status: StudentLinkStatus
    verification_token: str
    delivery_status: str


class StudentVerifyLinkRequest(BaseModel):
    token: str = Field(min_length=12, max_length=256)
    registration_number: str = Field(min_length=2, max_length=100)


class StudentImportRowInput(BaseModel):
    row_number: int
    registration_number: str = ""
    roll_number: str | None = None
    full_name: str = ""
    email: str = ""
    department: str = ""
    program: str = ""
    specialization: str | None = None
    academic_year: str | None = None
    enrollment_year: int | str | None = None
    graduation_year: int | str | None = None
    academic_status: str | None = "ACTIVE"
    cgpa_or_percentage: str | None = None
    honors_or_distinctions: str | None = None


class StudentImportPreviewRow(BaseModel):
    row_number: int
    data: dict
    errors: list[str]
    is_duplicate: bool
    is_valid: bool


class StudentImportPreviewResponse(BaseModel):
    filename: str
    file_format: str
    columns: list[str]
    suggested_mapping: dict[str, str]
    total_rows: int
    valid_count: int
    invalid_count: int
    duplicate_count: int
    rows: list[StudentImportPreviewRow]


class StudentImportConfirmRequest(BaseModel):
    filename: str = "manual_import.xlsx"
    file_format: str = "xlsx"
    rows: list[StudentImportRowInput]


class StudentImportConfirmResponse(BaseModel):
    batch_id: uuid.UUID
    total_rows: int
    imported_rows: int
    skipped_rows: int
    error_rows: list[dict]
