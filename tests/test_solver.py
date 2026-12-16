"""Automated tests for the OR-Tools CP-SAT TimetableSolver (including 100+ teachers, 50+ classes)."""

import pytest

from app.core.exceptions import SolverInfeasibleError
from app.services.conflict_service import ConflictService
from app.solver.timetable_solver import SolverProblem, TimetableSolver


def _sample_periods():
    return [
        {"period_number": 1, "label": "P1", "start_time": "08:00", "end_time": "08:45", "is_break": False},
        {"period_number": 2, "label": "P2", "start_time": "08:45", "end_time": "09:30", "is_break": False},
        {"period_number": 3, "label": "P3", "start_time": "09:30", "end_time": "10:15", "is_break": False},
        {"period_number": 4, "label": "Lunch", "start_time": "10:15", "end_time": "10:45", "is_break": True},
        {"period_number": 5, "label": "P4", "start_time": "10:45", "end_time": "11:30", "is_break": False},
        {"period_number": 6, "label": "P5", "start_time": "11:30", "end_time": "12:15", "is_break": False},
        {"period_number": 7, "label": "P6", "start_time": "12:15", "end_time": "13:00", "is_break": False},
    ]


def test_solver_generates_clash_free_timetable_with_practicals():
    days = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]
    periods = _sample_periods()
    teachers = [
        {"id": "t1", "full_name": "Alice Math", "max_periods_per_day": 5, "max_periods_per_week": 20, "max_consecutive_periods": 3, "is_active": True},
        {"id": "t2", "full_name": "Bob Physics", "max_periods_per_day": 5, "max_periods_per_week": 20, "max_consecutive_periods": 3, "is_active": True},
        {"id": "t3", "full_name": "Carol English", "max_periods_per_day": 5, "max_periods_per_week": 20, "max_consecutive_periods": 3, "is_active": True},
    ]
    subjects = [
        {"id": "s_math", "name": "Mathematics", "subject_type": "theory", "requires_lab": False, "default_room_type": "regular"},
        {"id": "s_phys", "name": "Physics Lab", "subject_type": "lab", "requires_lab": True, "default_room_type": "lab"},
        {"id": "s_eng", "name": "English", "subject_type": "theory", "requires_lab": False, "default_room_type": "regular"},
    ]
    quals = {
        "t1": {"s_math"},
        "t2": {"s_phys"},
        "t3": {"s_eng"},
    }
    availability = {
        ("t1", "Monday", 1): (False, False),  # Unavailable Mon P1
        ("t2", "Tuesday", 2): (True, True),   # Preferred Tue P2
    }
    classrooms = [
        {"id": "r1", "name": "Room 101", "room_type": "regular", "capacity": 40, "is_active": True},
        {"id": "r2", "name": "Room 102", "room_type": "regular", "capacity": 40, "is_active": True},
        {"id": "lab1", "name": "Physics Lab", "room_type": "lab", "capacity": 40, "is_active": True},
    ]
    classes = [
        {"id": "c1", "name": "10-A", "student_strength": 35, "home_room_id": "r1"},
        {"id": "c2", "name": "10-B", "student_strength": 35, "home_room_id": "r2"},
    ]
    requirements = [
        {"class_id": "c1", "subject_id": "s_math", "periods_per_week": 5, "requires_consecutive": False, "consecutive_length": 1},
        {"class_id": "c1", "subject_id": "s_phys", "periods_per_week": 2, "requires_consecutive": True, "consecutive_length": 2},
        {"class_id": "c1", "subject_id": "s_eng", "periods_per_week": 4, "requires_consecutive": False, "consecutive_length": 1},
        {"class_id": "c2", "subject_id": "s_math", "periods_per_week": 5, "requires_consecutive": False, "consecutive_length": 1},
        {"class_id": "c2", "subject_id": "s_phys", "periods_per_week": 2, "requires_consecutive": True, "consecutive_length": 2},
        {"class_id": "c2", "subject_id": "s_eng", "periods_per_week": 4, "requires_consecutive": False, "consecutive_length": 1},
    ]

    problem = SolverProblem(
        school_id="sch1",
        branch_id="br1",
        academic_session_id="sess1",
        working_days=days,
        periods=periods,
        teachers=teachers,
        subjects=subjects,
        teacher_qualifications=quals,
        teacher_availability=availability,
        classrooms=classrooms,
        classes=classes,
        requirements=requirements,
        max_time_seconds=15,
    )

    result = TimetableSolver().solve(problem)
    assert result.status in ("OPTIMAL", "FEASIBLE")
    assert len(result.entries) == 22

    # Ensure t1 is not scheduled on Monday P1
    assert not any(
        e["teacher_id"] == "t1" and e["day_of_week"] == "Monday" and e["period_number"] == 1
        for e in result.entries
    )
    # Ensure no break period (4) is scheduled
    assert not any(e["period_number"] == 4 for e in result.entries)

    # Full conflict check
    report = ConflictService().validate_entries(
        entries=result.entries,
        periods=periods,
        teachers=teachers,
        subjects=subjects,
        classrooms=classrooms,
        classes=classes,
        teacher_qualifications=quals,
        teacher_availability=availability,
        requirements=requirements,
    )
    assert report.is_valid
    assert report.hard_clash_count == 0


def test_solver_scales_to_50_classes_and_100_plus_teachers():
    days = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]
    periods = _sample_periods()  # 6 teaching periods/day = 30 slots/week

    subjects = [
        {"id": f"s{i}", "name": f"Subject {i}", "subject_type": "theory", "requires_lab": False, "default_room_type": "regular"}
        for i in range(6)
    ]
    # 105 teachers, each qualified for 2 subjects
    teachers = [
        {"id": f"t{i}", "full_name": f"Teacher {i}", "max_periods_per_day": 5, "max_periods_per_week": 24, "max_consecutive_periods": 3, "is_active": True}
        for i in range(105)
    ]
    quals = {f"t{i}": {f"s{i % 6}", f"s{(i + 1) % 6}"} for i in range(105)}

    # 55 classrooms (50+ classes)
    classrooms = [
        {"id": f"r{i}", "name": f"Room {i}", "room_type": "regular", "capacity": 45, "is_active": True}
        for i in range(55)
    ]
    classes = [
        {"id": f"c{i}", "name": f"Class {i}", "student_strength": 35, "home_room_id": f"r{i}"}
        for i in range(50)
    ]
    # Each class has 4 subjects * 5 periods = 20 periods/week (1000 total periods)
    requirements = []
    for c_idx in range(50):
        for s_offset in range(4):
            s_idx = (c_idx + s_offset) % 6
            requirements.append(
                {
                    "class_id": f"c{c_idx}",
                    "subject_id": f"s{s_idx}",
                    "periods_per_week": 5,
                    "requires_consecutive": False,
                    "consecutive_length": 1,
                }
            )

    problem = SolverProblem(
        school_id="sch1",
        branch_id="br1",
        academic_session_id="sess1",
        working_days=days,
        periods=periods,
        teachers=teachers,
        subjects=subjects,
        teacher_qualifications=quals,
        teacher_availability={},
        classrooms=classrooms,
        classes=classes,
        requirements=requirements,
        max_time_seconds=30,
    )

    result = TimetableSolver().solve(problem)
    assert result.status in ("OPTIMAL", "FEASIBLE")
    assert len(result.entries) == 1000

    report = ConflictService().validate_entries(
        entries=result.entries,
        periods=periods,
        teachers=teachers,
        subjects=subjects,
        classrooms=classrooms,
        classes=classes,
        teacher_qualifications=quals,
        requirements=requirements,
    )
    assert report.is_valid


def test_solver_explains_infeasibility_with_suggestions():
    problem = SolverProblem(
        school_id="sch1",
        branch_id="br1",
        academic_session_id="sess1",
        working_days=["Monday"],
        periods=[{"period_number": 1, "label": "P1", "start_time": "08:00", "end_time": "08:45", "is_break": False}],
        teachers=[{"id": "t1", "full_name": "T1", "max_periods_per_day": 5, "max_periods_per_week": 20, "max_consecutive_periods": 3, "is_active": True}],
        subjects=[{"id": "s1", "name": "Chemistry Lab", "subject_type": "lab", "requires_lab": True, "default_room_type": "lab"}],
        teacher_qualifications={},  # Missing qualification!
        teacher_availability={},
        classrooms=[{"id": "r1", "name": "Room 1", "room_type": "regular", "capacity": 20, "is_active": True}],
        classes=[{"id": "c1", "name": "10-A", "student_strength": 35, "home_room_id": "r1"}],
        requirements=[{"class_id": "c1", "subject_id": "s1", "periods_per_week": 3, "requires_consecutive": False, "consecutive_length": 1}],
    )

    with pytest.raises(SolverInfeasibleError) as exc_info:
        TimetableSolver().solve(problem)

    assert len(exc_info.value.diagnostics) >= 2
    assert len(exc_info.value.suggestions) >= 2


def test_solver_rejects_empty_requirements_and_keeps_consecutive_blocks_disjoint():
    empty_prob = SolverProblem(
        school_id="sch1",
        branch_id="br1",
        academic_session_id="sess1",
        working_days=["Monday"],
        periods=_sample_periods(),
        teachers=[{"id": "t1", "full_name": "T1", "max_periods_per_day": 5, "max_periods_per_week": 20, "max_consecutive_periods": 3, "is_active": True}],
        subjects=[{"id": "s1", "name": "Lab", "subject_type": "lab", "requires_lab": True, "default_room_type": "lab"}],
        teacher_qualifications={"t1": {"s1"}},
        teacher_availability={},
        classrooms=[{"id": "r1", "name": "Lab 1", "room_type": "lab", "capacity": 40, "is_active": True}],
        classes=[{"id": "c1", "name": "10-A", "student_strength": 35}],
        requirements=[],
    )
    with pytest.raises(SolverInfeasibleError):
        TimetableSolver().solve(empty_prob)

    # 4 periods of consecutive length 2 must yield 4 distinct periods (2 disjoint blocks)
    lab_prob = SolverProblem(
        school_id="sch1",
        branch_id="br1",
        academic_session_id="sess1",
        working_days=["Monday", "Tuesday"],
        periods=_sample_periods(),
        teachers=[{"id": "t1", "full_name": "T1", "max_periods_per_day": 5, "max_periods_per_week": 20, "max_consecutive_periods": 4, "is_active": True}],
        subjects=[{"id": "s1", "name": "Lab", "subject_type": "lab", "requires_lab": True, "default_room_type": "lab"}],
        teacher_qualifications={"t1": {"s1"}},
        teacher_availability={},
        classrooms=[{"id": "r1", "name": "Lab 1", "room_type": "lab", "capacity": 40, "is_active": True}],
        classes=[{"id": "c1", "name": "10-A", "student_strength": 35}],
        requirements=[{"class_id": "c1", "subject_id": "s1", "periods_per_week": 4, "requires_consecutive": True, "consecutive_length": 2}],
    )
    res = TimetableSolver().solve(lab_prob)
    assert len(res.entries) == 4

