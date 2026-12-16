"""Domain-specific Supabase repositories."""

from typing import Any
from supabase import Client

from app.core.exceptions import DatabaseError
from app.models.domain import (
    AcademicSessionCreate,
    AttendanceCreate,
    BranchCreate,
    ClassSectionCreate,
    ClassSubjectRequirementCreate,
    ClassroomCreate,
    NotificationCreate,
    ParentCreate,
    ParentStudentCreate,
    PeriodCreate,
    SchoolBrandingCreate,
    SchoolCreate,
    StudentCreate,
    SubjectCreate,
    TeacherAvailabilityCreate,
    TeacherCreate,
    TeacherSubjectCreate,
)
from app.repositories.base import BaseRepository


class SchoolRepository(BaseRepository[SchoolCreate]):
    def __init__(self, client: Client):
        super().__init__(client, "schools", SchoolCreate)


class BranchRepository(BaseRepository[BranchCreate]):
    def __init__(self, client: Client):
        super().__init__(client, "branches", BranchCreate)


class AcademicSessionRepository(BaseRepository[AcademicSessionCreate]):
    def __init__(self, client: Client):
        super().__init__(client, "academic_sessions", AcademicSessionCreate)


class TeacherRepository(BaseRepository[TeacherCreate]):
    def __init__(self, client: Client):
        super().__init__(client, "teachers", TeacherCreate)


class SubjectRepository(BaseRepository[SubjectCreate]):
    def __init__(self, client: Client):
        super().__init__(client, "subjects", SubjectCreate)


class TeacherSubjectRepository(BaseRepository[TeacherSubjectCreate]):
    def __init__(self, client: Client):
        super().__init__(client, "teacher_subjects", TeacherSubjectCreate)


class TeacherAvailabilityRepository(BaseRepository[TeacherAvailabilityCreate]):
    def __init__(self, client: Client):
        super().__init__(client, "teacher_availability", TeacherAvailabilityCreate)

    def upsert_slot(self, payload: TeacherAvailabilityCreate) -> dict[str, Any]:
        data = payload.model_dump(mode="json", exclude_none=True)
        try:
            resp = (
                self.client.table(self.table_name)
                .upsert(data, on_conflict="teacher_id,day_of_week,period_number")
                .execute()
            )
            return (resp.data or [data])[0]
        except Exception as exc:
            raise DatabaseError(f"Failed to upsert teacher availability: {exc}") from exc


class ClassroomRepository(BaseRepository[ClassroomCreate]):
    def __init__(self, client: Client):
        super().__init__(client, "classrooms", ClassroomCreate)


class ClassSectionRepository(BaseRepository[ClassSectionCreate]):
    def __init__(self, client: Client):
        super().__init__(client, "classes", ClassSectionCreate)


class ClassSubjectRequirementRepository(BaseRepository[ClassSubjectRequirementCreate]):
    def __init__(self, client: Client):
        super().__init__(client, "class_subject_requirements", ClassSubjectRequirementCreate)


class PeriodRepository(BaseRepository[PeriodCreate]):
    def __init__(self, client: Client):
        super().__init__(client, "periods", PeriodCreate)


class StudentRepository(BaseRepository[StudentCreate]):
    def __init__(self, client: Client):
        super().__init__(client, "students", StudentCreate)


class ParentRepository(BaseRepository[ParentCreate]):
    def __init__(self, client: Client):
        super().__init__(client, "parents", ParentCreate)


class ParentStudentRepository(BaseRepository[ParentStudentCreate]):
    def __init__(self, client: Client):
        super().__init__(client, "parent_students", ParentStudentCreate)


class TimetableVersionRepository(BaseRepository):
    def __init__(self, client: Client):
        super().__init__(client, "timetable_versions", None)

    def next_version_number(self, branch_id: str, academic_session_id: str) -> int:
        rows = self.list(
            filters={"branch_id": branch_id, "academic_session_id": academic_session_id},
            order_by="version_number",
            ascending=False,
            limit=1,
        )
        return (rows[0]["version_number"] + 1) if rows else 1


class TimetableEntryRepository(BaseRepository):
    def __init__(self, client: Client):
        super().__init__(client, "timetable_entries", None)

    def bulk_replace_version_entries(
        self, version_id: str, entries: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        try:
            self.client.table(self.table_name).delete().eq("version_id", version_id).execute()
            if not entries:
                return []
            resp = self.client.table(self.table_name).insert(entries).execute()
            return resp.data or []
        except Exception as exc:
            raise DatabaseError(f"Failed to save timetable entries: {exc}") from exc


class AuditLogRepository(BaseRepository):
    def __init__(self, client: Client):
        super().__init__(client, "audit_logs", None)


class AttendanceRepository(BaseRepository[AttendanceCreate]):
    def __init__(self, client: Client):
        super().__init__(client, "attendance_records", AttendanceCreate)


class NotificationRepository(BaseRepository[NotificationCreate]):
    def __init__(self, client: Client):
        super().__init__(client, "notifications", NotificationCreate)


class SchoolBrandingRepository(BaseRepository[SchoolBrandingCreate]):
    def __init__(self, client: Client):
        super().__init__(client, "school_branding", SchoolBrandingCreate)

    def upsert_branding(self, payload: SchoolBrandingCreate) -> dict[str, Any]:
        data = payload.model_dump(mode="json")
        try:
            resp = (
                self.client.table(self.table_name)
                .upsert(data, on_conflict="school_id")
                .execute()
            )
            return (resp.data or [data])[0]
        except Exception as exc:
            raise DatabaseError(f"Failed to save school branding: {exc}") from exc

