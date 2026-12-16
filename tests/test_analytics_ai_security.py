"""Tests for analytics, AI advisor, domain models, and security invariants."""

from datetime import date

from app.models.domain import AttendanceCreate, NotificationCreate, SchoolBrandingCreate
from app.services.ai_advisor_service import AIAdvisorService
from app.services.analytics_service import AnalyticsService


def test_teacher_workload_and_room_utilization():
    teachers = [
        {"id": "t1", "full_name": "Alice", "employee_code": "E01", "max_periods_per_week": 20, "max_periods_per_day": 5},
        {"id": "t2", "full_name": "Bob", "employee_code": "E02", "max_periods_per_week": 20, "max_periods_per_day": 5},
    ]
    classrooms = [
        {"id": "r1", "name": "Room 101", "code": "R101", "room_type": "regular", "capacity": 40},
    ]
    periods = [
        {"period_number": 1, "is_break": False},
        {"period_number": 2, "is_break": False},
        {"period_number": 3, "is_break": True},
    ]
    days = ["Monday", "Tuesday"]  # 2 * 2 = 4 total teaching slots
    entries = [
        {"teacher_id": "t1", "classroom_id": "r1", "day_of_week": "Monday", "period_number": 1, "class_id": "c1", "subject_id": "s1"},
        {"teacher_id": "t1", "classroom_id": "r1", "day_of_week": "Tuesday", "period_number": 1, "class_id": "c1", "subject_id": "s1"},
    ]

    analytics = AnalyticsService()
    wl = analytics.compute_teacher_workload(teachers=teachers, entries=entries, working_days=days)
    assert wl[0]["teacher_name"] == "Alice"
    assert wl[0]["assigned_periods"] == 2
    assert wl[0]["utilization_pct"] == 10.0

    ru = analytics.compute_classroom_utilization(
        classrooms=classrooms, entries=entries, working_days=days, periods=periods
    )
    assert ru[0]["booked_slots"] == 2
    assert ru[0]["utilization_pct"] == 50.0


def test_ai_advisor_detects_imbalance_and_gaps():
    teachers = [
        {"id": "t1", "full_name": "Overloaded", "max_periods_per_week": 10},
        {"id": "t2", "full_name": "Idle", "max_periods_per_week": 20},
    ]
    classrooms = [{"id": "r1", "name": "Lab 1"}]
    subjects = [{"id": "s1", "name": "Physics"}]
    periods = [
        {"period_number": 1, "is_break": False},
        {"period_number": 2, "is_break": False},
        {"period_number": 3, "is_break": False},
    ]
    # 9 periods for t1 (creating gap on Monday P2), 0 for t2
    entries = [
        {"teacher_id": "t1", "classroom_id": "r1", "day_of_week": "Monday", "period_number": 1, "class_id": "c1", "subject_id": "s1"},
        {"teacher_id": "t1", "classroom_id": "r1", "day_of_week": "Monday", "period_number": 3, "class_id": "c1", "subject_id": "s1"},
    ] + [
        {"teacher_id": "t1", "classroom_id": "r1", "day_of_week": d, "period_number": p, "class_id": "c1", "subject_id": "s1"}
        for d in ["Tuesday", "Wednesday", "Thursday"]
        for p in [1, 2, 3]
    ]

    recs = AIAdvisorService().analyze_schedule(
        entries=entries,
        teachers=teachers,
        classrooms=classrooms,
        subjects=subjects,
        periods=periods,
        working_days=["Monday", "Tuesday", "Wednesday", "Thursday"],
    )
    categories = {r.category for r in recs}
    assert "Teacher Workload" in categories
    assert "Schedule Compactness" in categories


def test_attendance_notification_branding_models():
    att = AttendanceCreate(
        school_id="sch1",
        branch_id="br1",
        class_id="c1",
        student_id="st1",
        attendance_date=date(2026, 12, 10),
        status="present",
    )
    assert att.status == "present"

    notif = NotificationCreate(
        school_id="sch1",
        branch_id="br1",
        title="Schedule Updated",
        message="New timetable published.",
        category="timetable",
        recipient_role="teacher",
    )
    assert notif.category == "timetable"

    brand = SchoolBrandingCreate(school_id="sch1", primary_color="#0F172A", accent_color="#2563EB")
    assert brand.primary_color == "#0F172A"
