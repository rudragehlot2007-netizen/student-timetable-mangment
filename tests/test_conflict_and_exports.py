"""Tests for conflict detection, RBAC, config normalization, and PDF/Excel exports."""

import pytest

from app.config import Settings
from app.core.exceptions import AuthorizationError
from app.core.security import UserRole, assert_branch_scope, require_roles
from app.services.conflict_service import ConflictService
from app.services.export_service import (
    build_timetable_grid,
    export_timetable_excel,
    export_timetable_pdf,
)


def test_settings_normalizes_rest_v1_url():
    s = Settings(
        supabase_url="https://nirfcfazibwrwdknduqb.supabase.co/rest/v1/",
        supabase_anon_key="anon-key",
    )
    assert s.supabase_url == "https://nirfcfazibwrwdknduqb.supabase.co"


def test_rbac_and_branch_isolation():
    require_roles(UserRole.PRINCIPAL, [UserRole.ADMIN, UserRole.PRINCIPAL])
    with pytest.raises(AuthorizationError):
        require_roles(UserRole.TEACHER, [UserRole.ADMIN, UserRole.PRINCIPAL])

    # Cross-branch access blocked for branch-scoped roles
    with pytest.raises(AuthorizationError):
        assert_branch_scope(
            UserRole.PRINCIPAL,
            user_school_id="sch1",
            user_branch_id="br1",
            target_school_id="sch1",
            target_branch_id="br2",
        )

    # Super admin allowed across all schools/branches
    assert_branch_scope(
        UserRole.SUPER_ADMIN,
        user_school_id=None,
        user_branch_id=None,
        target_school_id="sch1",
        target_branch_id="br2",
    )


def test_conflict_detector_catches_all_hard_clashes():
    periods = [
        {"period_number": 1, "label": "P1", "start_time": "08:00", "end_time": "08:45", "is_break": False},
        {"period_number": 2, "label": "Break", "start_time": "08:45", "end_time": "09:00", "is_break": True},
    ]
    teachers = [{"id": "t1", "full_name": "T1"}]
    subjects = [{"id": "s1", "name": "Math", "requires_lab": False}]
    rooms = [{"id": "r1", "name": "R1", "room_type": "regular", "capacity": 25}]
    classes = [{"id": "c1", "name": "10-A", "student_strength": 35}, {"id": "c2", "name": "10-B", "student_strength": 20}]

    entries = [
        {
            "class_id": "c1",
            "subject_id": "s1",
            "teacher_id": "t1",
            "classroom_id": "r1",
            "day_of_week": "Monday",
            "period_number": 1,
        },
        {
            "class_id": "c2",
            "subject_id": "s1",
            "teacher_id": "t1",   # teacher clash
            "classroom_id": "r1", # room clash
            "day_of_week": "Monday",
            "period_number": 1,
        },
        {
            "class_id": "c2",
            "subject_id": "s1",
            "teacher_id": "t1",
            "classroom_id": "r1",
            "day_of_week": "Monday",
            "period_number": 2,   # break violation
        },
    ]

    report = ConflictService().validate_entries(
        entries=entries,
        periods=periods,
        teachers=teachers,
        subjects=subjects,
        classrooms=rooms,
        classes=classes,
        teacher_qualifications={},  # unqualified teacher
    )
    assert not report.is_valid
    types = {c.clash_type for c in report.clashes}
    assert "teacher_clash" in types
    assert "classroom_clash" in types
    assert "break_violation" in types
    assert "unqualified_teacher" in types
    assert "capacity_exceeded" in types


def test_excel_and_pdf_exports():
    headers, rows = build_timetable_grid(
        entries=[
            {
                "class_id": "c1",
                "subject_id": "s1",
                "teacher_id": "t1",
                "classroom_id": "r1",
                "day_of_week": "Monday",
                "period_number": 1,
            }
        ],
        working_days=["Monday", "Tuesday"],
        periods=[
            {"period_number": 1, "label": "P1", "start_time": "08:00", "end_time": "08:45", "is_break": False},
            {"period_number": 2, "label": "Break", "start_time": "08:45", "end_time": "09:00", "is_break": True, "break_type": "short_break"},
        ],
        subjects_by_id={"s1": "Mathematics"},
        teachers_by_id={"t1": "Alice"},
        rooms_by_id={"r1": "Room 101"},
        classes_by_id={"c1": "10-A"},
        filter_class_id="c1",
    )
    xlsx_bytes = export_timetable_excel("Class 10-A & B <Timetable>", headers, rows)
    pdf_bytes = export_timetable_pdf("Class 10-A & B <Timetable>", headers, rows)

    assert xlsx_bytes[:2] == b"PK"
    assert pdf_bytes[:4] == b"%PDF"


def test_conflict_detector_checks_teacher_workload_limits_and_breaks():
    periods = [
        {"period_number": 1, "is_break": False},
        {"period_number": 2, "is_break": False},
        {"period_number": 3, "is_break": True},
        {"period_number": 4, "is_break": False},
    ]
    teachers = [
        {
            "id": "t1",
            "full_name": "Alice",
            "max_periods_per_day": 3,
            "max_periods_per_week": 3,
            "max_consecutive_periods": 2,
        }
    ]
    subjects = [{"id": "s1", "name": "Math", "requires_lab": False}]
    rooms = [
        {"id": "r1", "name": "R1", "room_type": "regular", "capacity": 40},
        {"id": "r2", "name": "R2", "room_type": "regular", "capacity": 40},
        {"id": "r3", "name": "R3", "room_type": "regular", "capacity": 40},
    ]
    classes = [
        {"id": "c1", "name": "10-A", "student_strength": 30},
        {"id": "c2", "name": "10-B", "student_strength": 30},
        {"id": "c3", "name": "10-C", "student_strength": 30},
    ]

    # P1, P2, (Break P3), P4 => streak is 2 before break + 1 after break (valid consecutive)
    entries_ok = [
        {"class_id": "c1", "subject_id": "s1", "teacher_id": "t1", "classroom_id": "r1", "day_of_week": "Monday", "period_number": 1},
        {"class_id": "c2", "subject_id": "s1", "teacher_id": "t1", "classroom_id": "r2", "day_of_week": "Monday", "period_number": 2},
        {"class_id": "c3", "subject_id": "s1", "teacher_id": "t1", "classroom_id": "r3", "day_of_week": "Monday", "period_number": 4},
    ]
    ok_report = ConflictService().validate_entries(
        entries=entries_ok,
        periods=periods,
        teachers=teachers,
        subjects=subjects,
        classrooms=rooms,
        classes=classes,
        teacher_qualifications={"t1": {"s1"}},
    )
    assert ok_report.is_valid

    # Add 4th period on Tuesday => exceeds max_periods_per_week=3
    entries_over = entries_ok + [
        {"class_id": "c1", "subject_id": "s1", "teacher_id": "t1", "classroom_id": "r1", "day_of_week": "Tuesday", "period_number": 1},
    ]
    over_report = ConflictService().validate_entries(
        entries=entries_over,
        periods=periods,
        teachers=teachers,
        subjects=subjects,
        classrooms=rooms,
        classes=classes,
        teacher_qualifications={"t1": {"s1"}},
    )
    assert not over_report.is_valid
    assert any(c.clash_type == "teacher_workload_exceeded" for c in over_report.clashes)

