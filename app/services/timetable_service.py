"""Orchestration service for timetable generation, manual editing, versioning, and publishing."""

from datetime import datetime, timezone
from typing import Any
from supabase import Client

from app.config import get_settings
from app.core.exceptions import ConflictError, ValidationError
from app.core.security import MANAGER_ROLES, UserRole, require_roles
from app.models.domain import ClashReport
from app.repositories.entities import (
    BranchRepository,
    ClassSectionRepository,
    ClassSubjectRequirementRepository,
    ClassroomRepository,
    PeriodRepository,
    SubjectRepository,
    TeacherAvailabilityRepository,
    TeacherRepository,
    TeacherSubjectRepository,
    TimetableEntryRepository,
    TimetableVersionRepository,
)
from app.services.audit_service import AuditService
from app.services.conflict_service import ConflictService
from app.solver.timetable_solver import SolverProblem, TimetableSolver


class TimetableService:
    def __init__(self, client: Client):
        self.client = client
        self.branch_repo = BranchRepository(client)
        self.teacher_repo = TeacherRepository(client)
        self.subject_repo = SubjectRepository(client)
        self.ts_repo = TeacherSubjectRepository(client)
        self.avail_repo = TeacherAvailabilityRepository(client)
        self.room_repo = ClassroomRepository(client)
        self.class_repo = ClassSectionRepository(client)
        self.req_repo = ClassSubjectRequirementRepository(client)
        self.period_repo = PeriodRepository(client)
        self.version_repo = TimetableVersionRepository(client)
        self.entry_repo = TimetableEntryRepository(client)
        self.conflict_service = ConflictService()
        self.audit = AuditService(client)
        self.solver = TimetableSolver()

    def load_branch_context(self, branch_id: str, academic_session_id: str) -> dict[str, Any]:
        branch = self.branch_repo.get_by_id(branch_id)
        periods = self.period_repo.list(filters={"branch_id": branch_id}, order_by="period_number", limit=100)
        teachers = self.teacher_repo.list(filters={"branch_id": branch_id, "is_active": True}, limit=5000)
        subjects = self.subject_repo.list(filters={"branch_id": branch_id}, limit=5000)
        ts_rows = self.ts_repo.list(filters={"branch_id": branch_id}, limit=10000)
        avail_rows = self.avail_repo.list(filters={"branch_id": branch_id}, limit=10000)
        classrooms = self.room_repo.list(filters={"branch_id": branch_id, "is_active": True}, limit=5000)
        classes = self.class_repo.list(
            filters={"branch_id": branch_id, "academic_session_id": academic_session_id}, limit=5000
        )
        requirements = self.req_repo.list(
            filters={"branch_id": branch_id, "academic_session_id": academic_session_id}, limit=10000
        )

        qualifications: dict[str, set[str]] = {}
        for row in ts_rows:
            qualifications.setdefault(row["teacher_id"], set()).add(row["subject_id"])

        availability: dict[tuple[str, str, int], tuple[bool, bool]] = {}
        for row in avail_rows:
            availability[(row["teacher_id"], row["day_of_week"], row["period_number"])] = (
                bool(row["is_available"]),
                bool(row["is_preferred"]),
            )

        return {
            "branch": branch,
            "periods": periods,
            "teachers": teachers,
            "subjects": subjects,
            "qualifications": qualifications,
            "availability": availability,
            "classrooms": classrooms,
            "classes": classes,
            "requirements": requirements,
        }

    def generate_timetable(
        self,
        *,
        school_id: str,
        branch_id: str,
        academic_session_id: str,
        version_name: str,
        actor_id: str,
        actor_email: str,
        actor_role: UserRole,
        max_time_seconds: int | None = None,
    ) -> dict[str, Any]:
        require_roles(actor_role, MANAGER_ROLES)
        ctx = self.load_branch_context(branch_id, academic_session_id)
        settings = get_settings()

        problem = SolverProblem(
            school_id=school_id,
            branch_id=branch_id,
            academic_session_id=academic_session_id,
            working_days=ctx["branch"].get("working_days") or ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"],
            periods=ctx["periods"],
            teachers=ctx["teachers"],
            subjects=ctx["subjects"],
            teacher_qualifications=ctx["qualifications"],
            teacher_availability=ctx["availability"],
            classrooms=ctx["classrooms"],
            classes=ctx["classes"],
            requirements=ctx["requirements"],
            max_time_seconds=max_time_seconds or settings.solver_max_time_seconds,
        )

        result = self.solver.solve(problem)

        # Verify zero hard clashes before persisting
        clash_report = self.conflict_service.validate_entries(
            entries=result.entries,
            periods=ctx["periods"],
            teachers=ctx["teachers"],
            subjects=ctx["subjects"],
            classrooms=ctx["classrooms"],
            classes=ctx["classes"],
            teacher_qualifications=ctx["qualifications"],
            teacher_availability=ctx["availability"],
            requirements=ctx["requirements"],
        )
        if not clash_report.is_valid:
            raise ConflictError(
                f"Solver output failed post-validation with {clash_report.hard_clash_count} clashes."
            )

        version_num = self.version_repo.next_version_number(branch_id, academic_session_id)
        version = self.version_repo.create(
            {
                "school_id": school_id,
                "branch_id": branch_id,
                "academic_session_id": academic_session_id,
                "version_number": version_num,
                "name": version_name or f"Timetable v{version_num}",
                "status": "draft",
                "solver_status": result.status,
                "objective_score": result.objective_score,
                "generation_metadata": result.metadata,
                "created_by": actor_id,
            }
        )

        for e in result.entries:
            e["version_id"] = version["id"]
        saved_entries = self.entry_repo.bulk_replace_version_entries(version["id"], result.entries)

        self.audit.log(
            action="timetable.generate",
            entity_type="timetable_version",
            entity_id=version["id"],
            school_id=school_id,
            branch_id=branch_id,
            user_id=actor_id,
            user_email=actor_email,
            user_role=actor_role.value,
            new_data={"version_number": version_num, "entries_count": len(saved_entries)},
        )
        return {"version": version, "entries": saved_entries, "clash_report": clash_report}

    def check_version_clashes(self, version_id: str) -> ClashReport:
        version = self.version_repo.get_by_id(version_id)
        ctx = self.load_branch_context(version["branch_id"], version["academic_session_id"])
        entries = self.entry_repo.list(filters={"version_id": version_id}, limit=5000)
        return self.conflict_service.validate_entries(
            entries=entries,
            periods=ctx["periods"],
            teachers=ctx["teachers"],
            subjects=ctx["subjects"],
            classrooms=ctx["classrooms"],
            classes=ctx["classes"],
            teacher_qualifications=ctx["qualifications"],
            teacher_availability=ctx["availability"],
            requirements=ctx["requirements"],
        )

    def update_entry_manually(
        self,
        *,
        entry_id: str,
        updates: dict[str, Any],
        actor_id: str,
        actor_email: str,
        actor_role: UserRole,
    ) -> dict[str, Any]:
        require_roles(actor_role, MANAGER_ROLES)
        existing = self.entry_repo.get_by_id(entry_id)
        if existing.get("is_locked"):
            raise ValidationError("This timetable entry is locked and cannot be modified.")
        version = self.version_repo.get_by_id(existing["version_id"])
        if version["status"] == "published":
            raise ValidationError(
                "Published timetables cannot be edited directly. Create or edit a draft/in_review version."
            )

        try:
            updated = self.entry_repo.update(entry_id, updates)
        except ValidationError as exc:
            raise ConflictError(
                "Manual edit conflicts with an existing class, teacher, or classroom assignment in that slot."
            ) from exc
        self.audit.log(
            action="timetable_entry.manual_edit",
            entity_type="timetable_entry",
            entity_id=entry_id,
            school_id=existing["school_id"],
            branch_id=existing["branch_id"],
            user_id=actor_id,
            user_email=actor_email,
            user_role=actor_role.value,
            old_data=existing,
            new_data=updated,
        )
        return updated

    def transition_version_status(
        self,
        *,
        version_id: str,
        target_status: str,
        actor_id: str,
        actor_email: str,
        actor_role: UserRole,
    ) -> dict[str, Any]:
        require_roles(actor_role, MANAGER_ROLES)
        version = self.version_repo.get_by_id(version_id)
        current_status = version["status"]

        allowed_transitions = {
            "draft": {"in_review", "archived"},
            "in_review": {"draft", "published", "archived"},
            "published": {"archived"},
            "archived": {"draft"},
        }
        if target_status not in allowed_transitions.get(current_status, set()):
            raise ValidationError(
                f"Invalid workflow transition from '{current_status}' to '{target_status}'."
            )

        updates: dict[str, Any] = {"status": target_status}
        if target_status == "in_review":
            updates["reviewed_by"] = actor_id
        elif target_status == "published":
            # Hard gate: NEVER publish a timetable with hard-constraint violations
            report = self.check_version_clashes(version_id)
            if not report.is_valid:
                raise ConflictError(
                    f"Cannot publish timetable: {report.hard_clash_count} hard-constraint violation(s) detected."
                )
            # Archive any previously published version for the same branch & session
            existing_pub = self.version_repo.list(
                filters={
                    "branch_id": version["branch_id"],
                    "academic_session_id": version["academic_session_id"],
                    "status": "published",
                }
            )
            for pub in existing_pub:
                if pub["id"] != version_id:
                    self.version_repo.update(pub["id"], {"status": "archived"})
            updates["published_by"] = actor_id
            updates["published_at"] = datetime.now(timezone.utc).isoformat()

        updated = self.version_repo.update(version_id, updates)
        self.audit.log(
            action=f"timetable_version.{target_status}",
            entity_type="timetable_version",
            entity_id=version_id,
            school_id=version["school_id"],
            branch_id=version["branch_id"],
            user_id=actor_id,
            user_email=actor_email,
            user_role=actor_role.value,
            old_data={"status": current_status},
            new_data={"status": target_status},
        )
        return updated
