"""Pydantic v2 domain models for validation and serialization."""

from datetime import date, time
from typing import Any, Literal
from pydantic import BaseModel, EmailStr, Field, model_validator

DayOfWeek = Literal[
    "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"
]
RoleLiteral = Literal[
    "super_admin", "admin", "principal", "teacher", "student", "parent"
]
VersionStatus = Literal["draft", "in_review", "published", "archived"]


class SchoolCreate(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    code: str = Field(min_length=2, max_length=32)
    address: str | None = None
    phone: str | None = None
    email: EmailStr | None = None
    is_active: bool = True


class BranchCreate(BaseModel):
    school_id: str
    name: str = Field(min_length=2, max_length=200)
    code: str = Field(min_length=2, max_length=32)
    address: str | None = None
    working_days: list[DayOfWeek] = Field(
        default_factory=lambda: ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]
    )
    timezone: str = "UTC"
    is_active: bool = True


class AcademicSessionCreate(BaseModel):
    school_id: str
    branch_id: str
    name: str = Field(min_length=2, max_length=100)
    start_date: date
    end_date: date
    is_current: bool = False

    @model_validator(mode="after")
    def validate_dates(self) -> "AcademicSessionCreate":
        if self.end_date <= self.start_date:
            raise ValueError("end_date must be after start_date")
        return self


class TeacherCreate(BaseModel):
    school_id: str
    branch_id: str
    user_id: str | None = None
    employee_code: str = Field(min_length=1, max_length=40)
    full_name: str = Field(min_length=2, max_length=200)
    email: EmailStr
    phone: str | None = None
    max_periods_per_day: int = Field(default=6, ge=1, le=12)
    max_periods_per_week: int = Field(default=30, ge=1, le=60)
    max_consecutive_periods: int = Field(default=3, ge=1, le=8)
    is_active: bool = True


class SubjectCreate(BaseModel):
    school_id: str
    branch_id: str
    name: str = Field(min_length=1, max_length=150)
    code: str = Field(min_length=1, max_length=32)
    subject_type: Literal["theory", "practical", "lab", "elective"] = "theory"
    requires_lab: bool = False
    default_room_type: str = "regular"
    color_hex: str = "#3B82F6"


class TeacherSubjectCreate(BaseModel):
    school_id: str
    branch_id: str
    teacher_id: str
    subject_id: str
    proficiency_level: int = Field(default=3, ge=1, le=5)


class TeacherAvailabilityCreate(BaseModel):
    school_id: str
    branch_id: str
    teacher_id: str
    day_of_week: DayOfWeek
    period_number: int = Field(ge=1, le=16)
    is_available: bool = True
    is_preferred: bool = False


class ClassroomCreate(BaseModel):
    school_id: str
    branch_id: str
    name: str = Field(min_length=1, max_length=100)
    code: str = Field(min_length=1, max_length=32)
    room_type: Literal[
        "regular", "lab", "computer_lab", "science_lab", "auditorium", "sports"
    ] = "regular"
    capacity: int = Field(default=40, ge=1, le=1000)
    floor: str | None = None
    building: str | None = None
    is_active: bool = True


class ClassSectionCreate(BaseModel):
    school_id: str
    branch_id: str
    academic_session_id: str
    grade_level: str = Field(min_length=1, max_length=40)
    section: str = Field(min_length=1, max_length=20)
    name: str = Field(min_length=1, max_length=100)
    student_strength: int = Field(default=30, ge=1, le=500)
    class_teacher_id: str | None = None
    home_room_id: str | None = None


class ClassSubjectRequirementCreate(BaseModel):
    school_id: str
    branch_id: str
    academic_session_id: str
    class_id: str
    subject_id: str
    periods_per_week: int = Field(ge=1, le=20)
    requires_consecutive: bool = False
    consecutive_length: int = Field(default=2, ge=1, le=4)
    preferred_teacher_id: str | None = None
    preferred_room_type: str | None = None


class PeriodCreate(BaseModel):
    school_id: str
    branch_id: str
    period_number: int = Field(ge=1, le=16)
    label: str = Field(min_length=1, max_length=60)
    start_time: time
    end_time: time
    is_break: bool = False
    break_type: Literal["short_break", "lunch", "assembly"] | None = None

    @model_validator(mode="after")
    def validate_times(self) -> "PeriodCreate":
        if self.end_time <= self.start_time:
            raise ValueError("end_time must be after start_time")
        return self


class StudentCreate(BaseModel):
    school_id: str
    branch_id: str
    user_id: str | None = None
    class_id: str | None = None
    admission_number: str = Field(min_length=1, max_length=50)
    full_name: str = Field(min_length=2, max_length=200)
    email: EmailStr | None = None
    roll_number: str | None = None
    is_active: bool = True


class ParentCreate(BaseModel):
    school_id: str
    branch_id: str
    user_id: str | None = None
    full_name: str = Field(min_length=2, max_length=200)
    email: EmailStr
    phone: str | None = None
    relationship: str = "guardian"


class ParentStudentCreate(BaseModel):
    school_id: str
    branch_id: str
    parent_id: str
    student_id: str
    is_primary_contact: bool = True


class TimetableEntryData(BaseModel):
    id: str | None = None
    school_id: str
    branch_id: str
    version_id: str | None = None
    class_id: str
    subject_id: str
    teacher_id: str
    classroom_id: str
    day_of_week: DayOfWeek
    period_number: int = Field(ge=1)
    is_practical: bool = False
    is_locked: bool = False
    notes: str | None = None


class ClashItem(BaseModel):
    clash_type: Literal[
        "teacher_clash",
        "class_clash",
        "classroom_clash",
        "break_violation",
        "unqualified_teacher",
        "teacher_unavailable",
        "capacity_exceeded",
        "room_type_mismatch",
        "requirement_mismatch",
        "teacher_workload_exceeded",
    ]
    severity: Literal["hard", "soft"] = "hard"
    day_of_week: str
    period_number: int
    description: str
    entity_ids: dict[str, Any] = Field(default_factory=dict)


class ClashReport(BaseModel):
    is_valid: bool
    hard_clash_count: int
    soft_warning_count: int
    clashes: list[ClashItem] = Field(default_factory=list)


class AttendanceCreate(BaseModel):
    school_id: str
    branch_id: str
    class_id: str
    student_id: str
    timetable_entry_id: str | None = None
    attendance_date: date
    status: Literal["present", "absent", "late", "excused"]
    marked_by: str | None = None
    remarks: str | None = None


class NotificationCreate(BaseModel):
    school_id: str
    branch_id: str | None = None
    recipient_user_id: str | None = None
    recipient_role: RoleLiteral | None = None
    title: str = Field(min_length=2, max_length=200)
    message: str = Field(min_length=2, max_length=2000)
    category: Literal["timetable", "attendance", "system", "alert"] = "system"
    is_read: bool = False
    created_by: str | None = None


class SchoolBrandingCreate(BaseModel):
    school_id: str
    primary_color: str = "#1E3A8A"
    accent_color: str = "#3B82F6"
    logo_url: str | None = None
    tagline: str = "Smart Academic Scheduling"

