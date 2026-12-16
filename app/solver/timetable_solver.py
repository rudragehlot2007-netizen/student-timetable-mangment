"""OR-Tools CP-SAT Automatic Timetable Generation Engine.

Supports multi-branch school scheduling with 100+ teachers, 50+ classes,
practical/lab consecutive blocks, break avoidance, teacher availability,
workload limits, and infeasibility diagnostics with alternative suggestions.
"""

from dataclasses import dataclass, field
import math
from typing import Any

from ortools.sat.python import cp_model

from app.core.exceptions import SolverInfeasibleError


@dataclass
class SolverProblem:
    school_id: str
    branch_id: str
    academic_session_id: str
    working_days: list[str]
    periods: list[dict[str, Any]]
    teachers: list[dict[str, Any]]
    subjects: list[dict[str, Any]]
    teacher_qualifications: dict[str, set[str]]
    teacher_availability: dict[tuple[str, str, int], tuple[bool, bool]]
    classrooms: list[dict[str, Any]]
    classes: list[dict[str, Any]]
    requirements: list[dict[str, Any]]
    max_time_seconds: int = 60


@dataclass
class SolverResult:
    status: str
    objective_score: float
    entries: list[dict[str, Any]]
    metadata: dict[str, Any] = field(default_factory=dict)


class TimetableSolver:
    """Constraint programming timetable generator powered by Google OR-Tools CP-SAT."""

    def solve(self, problem: SolverProblem) -> SolverResult:
        teaching_periods = sorted(
            [p["period_number"] for p in problem.periods if not p.get("is_break", False)]
        )
        break_periods = {
            p["period_number"] for p in problem.periods if p.get("is_break", False)
        }
        if not teaching_periods:
            raise SolverInfeasibleError(
                "No teaching periods configured.",
                diagnostics=["All configured periods are marked as breaks or none exist."],
                suggestions=["Add non-break teaching periods in Periods & Breaks."],
            )
        if not problem.working_days:
            raise SolverInfeasibleError(
                "No working days configured for this branch.",
                diagnostics=["Branch working_days list is empty."],
                suggestions=["Configure at least one working day on the branch."],
            )
        if not problem.requirements:
            raise SolverInfeasibleError(
                "No weekly subject requirements configured.",
                diagnostics=["No class-subject weekly requirements exist for this branch and session."],
                suggestions=["Add Weekly Subject Requirements under Academics before generating a timetable."],
            )
        if not problem.teachers or not problem.classes or not problem.classrooms:
            raise SolverInfeasibleError(
                "Missing core scheduling entities.",
                diagnostics=[
                    f"Active teachers: {len(problem.teachers)}, classes: {len(problem.classes)}, active classrooms: {len(problem.classrooms)}."
                ],
                suggestions=["Ensure at least one active teacher, class, and classroom exist for this branch."],
            )

        teachers_by_id = {t["id"]: t for t in problem.teachers if t.get("is_active", True)}
        subjects_by_id = {s["id"]: s for s in problem.subjects}
        rooms_by_id = {r["id"]: r for r in problem.classrooms if r.get("is_active", True)}
        classes_by_id = {c["id"]: c for c in problem.classes}

        # Contiguous teaching period segments (split by breaks)
        contiguous_segments = self._compute_contiguous_segments(teaching_periods, break_periods)

        # Pre-compute valid teachers and classrooms per requirement, and run fast diagnostics
        req_valid_teachers: dict[int, list[str]] = {}
        req_valid_rooms: dict[int, list[str]] = {}
        self._run_pre_solve_diagnostics(
            problem=problem,
            teaching_periods=teaching_periods,
            contiguous_segments=contiguous_segments,
            teachers_by_id=teachers_by_id,
            subjects_by_id=subjects_by_id,
            rooms_by_id=rooms_by_id,
            classes_by_id=classes_by_id,
            req_valid_teachers=req_valid_teachers,
            req_valid_rooms=req_valid_rooms,
        )

        model = cp_model.CpModel()
        days = problem.working_days
        num_days = len(days)

        # Decision variables
        assign: dict[tuple[int, str, int], cp_model.IntVar] = {}
        teach_slot: dict[tuple[int, str, str, int], cp_model.IntVar] = {}
        room_slot: dict[tuple[int, str, str, int], cp_model.IntVar] = {}
        teacher_active: dict[tuple[str, str, int], cp_model.IntVar] = {}
        class_slot_reqs: dict[tuple[str, str, int], list[cp_model.IntVar]] = {}
        teacher_slot_vars: dict[tuple[str, str, int], list[cp_model.IntVar]] = {}
        room_slot_vars: dict[tuple[str, str, int], list[cp_model.IntVar]] = {}

        objective_terms: list[cp_model.LinearExpr] = []

        for r_idx, req in enumerate(problem.requirements):
            c_id = req["class_id"]
            s_id = req["subject_id"]
            subj = subjects_by_id[s_id]
            cls = classes_by_id[c_id]
            home_room_id = cls.get("home_room_id")
            pref_teacher_id = req.get("preferred_teacher_id")
            valid_teachers = req_valid_teachers[r_idx]
            valid_rooms = req_valid_rooms[r_idx]

            req_all_slots: list[cp_model.IntVar] = []

            for d in days:
                day_vars: list[cp_model.IntVar] = []
                for p in teaching_periods:
                    a_var = model.new_bool_var(f"a_{r_idx}_{d}_{p}")
                    assign[(r_idx, d, p)] = a_var
                    req_all_slots.append(a_var)
                    day_vars.append(a_var)
                    class_slot_reqs.setdefault((c_id, d, p), []).append(a_var)

                    # Teacher assignment for this (req, day, period)
                    t_vars_here: list[cp_model.IntVar] = []
                    for t_id in valid_teachers:
                        is_avail, is_pref = problem.teacher_availability.get(
                            (t_id, d, p), (True, False)
                        )
                        if not is_avail:
                            continue
                        tv = model.new_bool_var(f"t_{r_idx}_{t_id}_{d}_{p}")
                        teach_slot[(r_idx, t_id, d, p)] = tv
                        t_vars_here.append(tv)
                        teacher_slot_vars.setdefault((t_id, d, p), []).append(tv)

                        if is_pref:
                            objective_terms.append(tv * 5)
                        if pref_teacher_id and t_id == pref_teacher_id:
                            objective_terms.append(tv * 8)

                    if t_vars_here:
                        model.add(sum(t_vars_here) == a_var)
                    else:
                        model.add(a_var == 0)

                    # Classroom assignment for this (req, day, period)
                    r_vars_here: list[cp_model.IntVar] = []
                    for rm_id in valid_rooms:
                        rv = model.new_bool_var(f"r_{r_idx}_{rm_id}_{d}_{p}")
                        room_slot[(r_idx, rm_id, d, p)] = rv
                        r_vars_here.append(rv)
                        room_slot_vars.setdefault((rm_id, d, p), []).append(rv)
                        if home_room_id and rm_id == home_room_id and not subj.get("requires_lab", False):
                            objective_terms.append(rv * 3)

                    model.add(sum(r_vars_here) == a_var)

                # Soft constraint: balance subject distribution across the week
                max_per_day = max(1, math.ceil(req["periods_per_week"] / num_days))
                excess_day = model.new_int_var(0, len(teaching_periods), f"ex_day_{r_idx}_{d}")
                model.add(sum(day_vars) - max_per_day <= excess_day)
                objective_terms.append(excess_day * -15)

            # Hard constraint: exact weekly subject periods
            model.add(sum(req_all_slots) == req["periods_per_week"])

            # Hard constraint: consecutive periods for practicals / labs
            if req.get("requires_consecutive") and req.get("consecutive_length", 1) > 1:
                block_len = req["consecutive_length"]
                block_starts: list[cp_model.IntVar] = []
                for d in days:
                    for seg in contiguous_segments:
                        if len(seg) < block_len:
                            continue
                        period_cover_vars: dict[int, list[cp_model.IntVar]] = {}
                        for start_idx in range(len(seg) - block_len + 1):
                            block_ps = seg[start_idx : start_idx + block_len]
                            b_var = model.new_bool_var(f"blk_{r_idx}_{d}_{block_ps[0]}")
                            block_starts.append(b_var)
                            for bp in block_ps:
                                model.add(assign[(r_idx, d, bp)] >= b_var)
                                period_cover_vars.setdefault(bp, []).append(b_var)
                            # Keep same teacher & room across the consecutive block
                            for t_id in valid_teachers:
                                if all((r_idx, t_id, d, bp) in teach_slot for bp in block_ps):
                                    for bp in block_ps[1:]:
                                        model.add(
                                            teach_slot[(r_idx, t_id, d, bp)]
                                            == teach_slot[(r_idx, t_id, d, block_ps[0])]
                                        ).only_enforce_if(b_var)
                                else:
                                    for bp in block_ps:
                                        if (r_idx, t_id, d, bp) in teach_slot:
                                            model.add(teach_slot[(r_idx, t_id, d, bp)] == 0).only_enforce_if(b_var)
                            for rm_id in valid_rooms:
                                for bp in block_ps[1:]:
                                    model.add(
                                        room_slot[(r_idx, rm_id, d, bp)]
                                        == room_slot[(r_idx, rm_id, d, block_ps[0])]
                                    ).only_enforce_if(b_var)
                        # Prevent overlapping consecutive blocks on the same day
                        for cover_vars in period_cover_vars.values():
                            if len(cover_vars) > 1:
                                model.add(sum(cover_vars) <= 1)

                needed_blocks = req["periods_per_week"] // block_len
                if needed_blocks > 0:
                    model.add(sum(block_starts) >= needed_blocks)

        # Hard constraint: no class clash
        for (c_id, d, p), vars_list in class_slot_reqs.items():
            if len(vars_list) > 1:
                model.add(sum(vars_list) <= 1)

        # Hard constraint: no classroom clash
        for (rm_id, d, p), vars_list in room_slot_vars.items():
            if len(vars_list) > 1:
                model.add(sum(vars_list) <= 1)

        # Teacher hard & soft constraints
        teacher_week_loads: list[cp_model.IntVar] = []
        for t_id, t_info in teachers_by_id.items():
            week_vars: list[cp_model.IntVar] = []
            for d in days:
                day_active_vars: list[cp_model.IntVar] = []
                for p in teaching_periods:
                    t_vars = teacher_slot_vars.get((t_id, d, p), [])
                    act = model.new_bool_var(f"tact_{t_id}_{d}_{p}")
                    teacher_active[(t_id, d, p)] = act
                    if t_vars:
                        model.add(sum(t_vars) <= 1)
                        model.add(sum(t_vars) == act)
                    else:
                        model.add(act == 0)
                    day_active_vars.append(act)
                    week_vars.append(act)

                # Hard: max_periods_per_day
                model.add(sum(day_active_vars) <= t_info.get("max_periods_per_day", 6))

                # Hard: max_consecutive_periods within contiguous segments
                max_consec = t_info.get("max_consecutive_periods", 3)
                for seg in contiguous_segments:
                    if len(seg) > max_consec:
                        for i in range(len(seg) - max_consec):
                            window = [teacher_active[(t_id, d, seg[j])] for j in range(i, i + max_consec + 1)]
                            model.add(sum(window) <= max_consec)

                # Soft: reduce isolated idle gaps (teaching p-1 and p+1 while p is free)
                for seg in contiguous_segments:
                    if len(seg) >= 3:
                        for i in range(1, len(seg) - 1):
                            prev_v = teacher_active[(t_id, d, seg[i - 1])]
                            curr_v = teacher_active[(t_id, d, seg[i])]
                            next_v = teacher_active[(t_id, d, seg[i + 1])]
                            gap = model.new_bool_var(f"gap_{t_id}_{d}_{seg[i]}")
                            model.add(prev_v + next_v - curr_v - 1 <= gap)
                            objective_terms.append(gap * -6)

            # Hard: max_periods_per_week
            t_week_load = model.new_int_var(0, t_info.get("max_periods_per_week", 30), f"tload_{t_id}")
            model.add(t_week_load == sum(week_vars))
            teacher_week_loads.append(t_week_load)

        # Soft: balance teacher workloads (minimize max - min load across active teachers)
        if len(teacher_week_loads) > 1:
            max_load = model.new_int_var(0, 60, "max_teacher_load")
            min_load = model.new_int_var(0, 60, "min_teacher_load")
            model.add_max_equality(max_load, teacher_week_loads)
            model.add_min_equality(min_load, teacher_week_loads)
            objective_terms.append((max_load - min_load) * -4)

        if objective_terms:
            model.maximize(sum(objective_terms))

        solver = cp_model.CpSolver()
        solver.parameters.max_time_in_seconds = float(problem.max_time_seconds)
        solver.parameters.num_search_workers = 8

        status = solver.solve(model)
        status_name = solver.status_name(status)

        if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
            diagnostics, suggestions = self._analyze_infeasibility(
                problem, teaching_periods, teachers_by_id, subjects_by_id, classes_by_id
            )
            raise SolverInfeasibleError(
                f"Timetable generation failed with solver status: {status_name}",
                diagnostics=diagnostics,
                suggestions=suggestions,
            )

        entries: list[dict[str, Any]] = []
        for r_idx, req in enumerate(problem.requirements):
            c_id = req["class_id"]
            s_id = req["subject_id"]
            subj = subjects_by_id[s_id]
            is_practical = bool(subj.get("requires_lab", False) or req.get("requires_consecutive", False))
            for d in days:
                for p in teaching_periods:
                    if solver.value(assign[(r_idx, d, p)]) == 1:
                        chosen_teacher = next(
                            t_id
                            for t_id in req_valid_teachers[r_idx]
                            if (r_idx, t_id, d, p) in teach_slot
                            and solver.value(teach_slot[(r_idx, t_id, d, p)]) == 1
                        )
                        chosen_room = next(
                            rm_id
                            for rm_id in req_valid_rooms[r_idx]
                            if (r_idx, rm_id, d, p) in room_slot
                            and solver.value(room_slot[(r_idx, rm_id, d, p)]) == 1
                        )
                        entries.append(
                            {
                                "school_id": problem.school_id,
                                "branch_id": problem.branch_id,
                                "class_id": c_id,
                                "subject_id": s_id,
                                "teacher_id": chosen_teacher,
                                "classroom_id": chosen_room,
                                "day_of_week": d,
                                "period_number": p,
                                "is_practical": is_practical,
                                "is_locked": False,
                            }
                        )

        return SolverResult(
            status=status_name,
            objective_score=float(solver.objective_value) if objective_terms else 0.0,
            entries=entries,
            metadata={
                "wall_time_seconds": round(solver.wall_time, 3),
                "total_entries": len(entries),
                "num_classes": len(classes_by_id),
                "num_teachers": len(teachers_by_id),
            },
        )

    @staticmethod
    def _compute_contiguous_segments(
        teaching_periods: list[int], break_periods: set[int]
    ) -> list[list[int]]:
        segments: list[list[int]] = []
        current: list[int] = []
        for p in teaching_periods:
            if not current:
                current.append(p)
            elif p == current[-1] + 1 and not any(
                bp in break_periods for bp in range(current[-1] + 1, p)
            ):
                current.append(p)
            else:
                segments.append(current)
                current = [p]
        if current:
            segments.append(current)
        return segments

    def _run_pre_solve_diagnostics(
        self,
        *,
        problem: SolverProblem,
        teaching_periods: list[int],
        contiguous_segments: list[list[int]],
        teachers_by_id: dict[str, dict[str, Any]],
        subjects_by_id: dict[str, dict[str, Any]],
        rooms_by_id: dict[str, dict[str, Any]],
        classes_by_id: dict[str, dict[str, Any]],
        req_valid_teachers: dict[int, list[str]],
        req_valid_rooms: dict[int, list[str]],
    ) -> None:
        diagnostics: list[str] = []
        suggestions: list[str] = []
        total_slots = len(problem.working_days) * len(teaching_periods)

        class_period_totals: dict[str, int] = {}
        for r_idx, req in enumerate(problem.requirements):
            c_id = req["class_id"]
            s_id = req["subject_id"]
            cls = classes_by_id.get(c_id)
            subj = subjects_by_id.get(s_id)
            if not cls or not subj:
                diagnostics.append(f"Requirement #{r_idx + 1} references missing class or subject.")
                continue

            class_period_totals[c_id] = class_period_totals.get(c_id, 0) + req["periods_per_week"]

            # Valid qualified teachers
            q_teachers = [
                t_id
                for t_id in teachers_by_id
                if s_id in problem.teacher_qualifications.get(t_id, set())
            ]
            if not q_teachers:
                diagnostics.append(
                    f"No active qualified teacher found for subject '{subj['name']}' (Class '{cls['name']}')."
                )
                suggestions.append(
                    f"Assign at least one qualified teacher to '{subj['name']}' in Teacher Qualifications."
                )
            req_valid_teachers[r_idx] = q_teachers

            # Valid classrooms matching capacity and room type
            req_room_type = req.get("preferred_room_type") or (
                subj.get("default_room_type", "lab") if subj.get("requires_lab") else None
            )
            valid_rooms = []
            for rm_id, rm in rooms_by_id.items():
                if rm["capacity"] < cls["student_strength"]:
                    continue
                if req_room_type and rm["room_type"] != req_room_type:
                    continue
                valid_rooms.append(rm_id)

            if not valid_rooms:
                diagnostics.append(
                    f"No classroom available for Class '{cls['name']}' (strength {cls['student_strength']}) "
                    f"and Subject '{subj['name']}' (room_type={req_room_type or 'any'})."
                )
                suggestions.append(
                    f"Add or resize a '{req_room_type or 'regular'}' classroom with capacity >= {cls['student_strength']}."
                )
            req_valid_rooms[r_idx] = valid_rooms

            if req.get("requires_consecutive") and req.get("consecutive_length", 1) > 1:
                blen = req["consecutive_length"]
                if not any(len(seg) >= blen for seg in contiguous_segments):
                    diagnostics.append(
                        f"Subject '{subj['name']}' requires {blen} consecutive periods, "
                        f"but no uninterrupted period block of length {blen} exists between breaks."
                    )
                    suggestions.append(
                        f"Adjust break placement or reduce consecutive_length for '{subj['name']}'."
                    )

        for c_id, total_req in class_period_totals.items():
            if total_req > total_slots:
                cls_name = classes_by_id[c_id]["name"]
                diagnostics.append(
                    f"Class '{cls_name}' requires {total_req} periods/week, "
                    f"exceeding the {total_slots} available teaching slots."
                )
                suggestions.append(
                    f"Reduce weekly subject requirements for '{cls_name}' or add more periods/working days."
                )

        if diagnostics:
            raise SolverInfeasibleError(
                "Pre-solve validation detected impossible scheduling requirements.",
                diagnostics=diagnostics,
                suggestions=list(dict.fromkeys(suggestions)),
            )

    def _analyze_infeasibility(
        self,
        problem: SolverProblem,
        teaching_periods: list[int],
        teachers_by_id: dict[str, dict[str, Any]],
        subjects_by_id: dict[str, dict[str, Any]],
        classes_by_id: dict[str, dict[str, Any]],
    ) -> tuple[list[str], list[str]]:
        diagnostics: list[str] = []
        suggestions: list[str] = []

        total_required_periods = sum(r["periods_per_week"] for r in problem.requirements)
        total_teacher_capacity = sum(
            min(
                t.get("max_periods_per_week", 30),
                sum(
                    1
                    for d in problem.working_days
                    for p in teaching_periods
                    if problem.teacher_availability.get((t_id, d, p), (True, False))[0]
                ),
            )
            for t_id, t in teachers_by_id.items()
        )
        if total_required_periods > total_teacher_capacity:
            diagnostics.append(
                f"Total required teaching periods ({total_required_periods}) exceed "
                f"available teacher capacity ({total_teacher_capacity})."
            )
            suggestions.append(
                "Increase teacher max_periods_per_week, widen teacher availability, or hire/assign additional teachers."
            )

        # Check subject-level teacher supply vs demand
        subj_demand: dict[str, int] = {}
        for req in problem.requirements:
            subj_demand[req["subject_id"]] = subj_demand.get(req["subject_id"], 0) + req["periods_per_week"]

        for s_id, demand in subj_demand.items():
            cap = sum(
                teachers_by_id[t_id].get("max_periods_per_week", 30)
                for t_id in teachers_by_id
                if s_id in problem.teacher_qualifications.get(t_id, set())
            )
            if demand > cap:
                s_name = subjects_by_id[s_id]["name"]
                diagnostics.append(
                    f"Subject '{s_name}' needs {demand} periods/week, but qualified teachers can only cover {cap} periods."
                )
                suggestions.append(
                    f"Qualify more teachers for '{s_name}' or increase their weekly workload limit."
                )

        if not diagnostics:
            diagnostics.append(
                "Combined constraints (teacher availability, consecutive limits, and lab room contention) "
                "left no valid assignment."
            )
            suggestions.extend(
                [
                    "Relax teacher availability restrictions on peak days.",
                    "Increase max_consecutive_periods for overloaded teachers.",
                    "Add an extra lab/classroom for high-demand practical subjects.",
                ]
            )

        return diagnostics, list(dict.fromkeys(suggestions))
