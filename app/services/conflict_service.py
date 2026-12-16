"""Conflict detection and validation service for timetables and manual edits."""

from collections import defaultdict
from typing import Any

from app.models.domain import ClashItem, ClashReport


class ConflictService:
    """Detects all hard and soft constraint violations in a timetable."""

    def validate_entries(
        self,
        *,
        entries: list[dict[str, Any]],
        periods: list[dict[str, Any]],
        teachers: list[dict[str, Any]],
        subjects: list[dict[str, Any]],
        classrooms: list[dict[str, Any]],
        classes: list[dict[str, Any]],
        teacher_qualifications: dict[str, set[str]],
        teacher_availability: dict[tuple[str, str, int], tuple[bool, bool]] | None = None,
        requirements: list[dict[str, Any]] | None = None,
    ) -> ClashReport:
        clashes: list[ClashItem] = []

        break_periods = {p["period_number"] for p in periods if p.get("is_break", False)}
        teachers_by_id = {t["id"]: t for t in teachers}
        subjects_by_id = {s["id"]: s for s in subjects}
        rooms_by_id = {r["id"]: r for r in classrooms}
        classes_by_id = {c["id"]: c for c in classes}
        avail_map = teacher_availability or {}

        teacher_slots: dict[tuple[str, str, int], list[dict[str, Any]]] = defaultdict(list)
        class_slots: dict[tuple[str, str, int], list[dict[str, Any]]] = defaultdict(list)
        room_slots: dict[tuple[str, str, int], list[dict[str, Any]]] = defaultdict(list)
        req_counts: dict[tuple[str, str], int] = defaultdict(int)

        for e in entries:
            d = e["day_of_week"]
            p = e["period_number"]
            t_id = e["teacher_id"]
            c_id = e["class_id"]
            rm_id = e["classroom_id"]
            s_id = e["subject_id"]

            teacher_slots[(t_id, d, p)].append(e)
            class_slots[(c_id, d, p)].append(e)
            room_slots[(rm_id, d, p)].append(e)
            req_counts[(c_id, s_id)] += 1

            # 1. Break violation
            if p in break_periods:
                clashes.append(
                    ClashItem(
                        clash_type="break_violation",
                        severity="hard",
                        day_of_week=d,
                        period_number=p,
                        description=f"Scheduled during break period {p} on {d}.",
                        entity_ids={"class_id": c_id, "teacher_id": t_id},
                    )
                )

            # 2. Unqualified teacher
            if s_id not in teacher_qualifications.get(t_id, set()):
                t_name = teachers_by_id.get(t_id, {}).get("full_name", t_id)
                s_name = subjects_by_id.get(s_id, {}).get("name", s_id)
                clashes.append(
                    ClashItem(
                        clash_type="unqualified_teacher",
                        severity="hard",
                        day_of_week=d,
                        period_number=p,
                        description=f"Teacher '{t_name}' is not qualified to teach '{s_name}'.",
                        entity_ids={"teacher_id": t_id, "subject_id": s_id},
                    )
                )

            # 3. Teacher availability
            is_avail, _ = avail_map.get((t_id, d, p), (True, False))
            if not is_avail:
                t_name = teachers_by_id.get(t_id, {}).get("full_name", t_id)
                clashes.append(
                    ClashItem(
                        clash_type="teacher_unavailable",
                        severity="hard",
                        day_of_week=d,
                        period_number=p,
                        description=f"Teacher '{t_name}' is unavailable on {d} period {p}.",
                        entity_ids={"teacher_id": t_id},
                    )
                )

            # 4. Classroom capacity & lab room type
            cls = classes_by_id.get(c_id)
            rm = rooms_by_id.get(rm_id)
            subj = subjects_by_id.get(s_id)
            if cls and rm and rm["capacity"] < cls["student_strength"]:
                clashes.append(
                    ClashItem(
                        clash_type="capacity_exceeded",
                        severity="hard",
                        day_of_week=d,
                        period_number=p,
                        description=(
                            f"Room '{rm['name']}' (capacity {rm['capacity']}) is too small for "
                            f"Class '{cls['name']}' (strength {cls['student_strength']})."
                        ),
                        entity_ids={"classroom_id": rm_id, "class_id": c_id},
                    )
                )
            if subj and rm and subj.get("requires_lab") and rm.get("room_type") == "regular":
                clashes.append(
                    ClashItem(
                        clash_type="room_type_mismatch",
                        severity="hard",
                        day_of_week=d,
                        period_number=p,
                        description=(
                            f"Lab subject '{subj['name']}' is assigned to regular room '{rm['name']}'."
                        ),
                        entity_ids={"subject_id": s_id, "classroom_id": rm_id},
                    )
                )

        # 5. Teacher clashes
        for (t_id, d, p), items in teacher_slots.items():
            if len(items) > 1:
                t_name = teachers_by_id.get(t_id, {}).get("full_name", t_id)
                clashes.append(
                    ClashItem(
                        clash_type="teacher_clash",
                        severity="hard",
                        day_of_week=d,
                        period_number=p,
                        description=f"Teacher '{t_name}' is double-booked ({len(items)} classes) on {d} period {p}.",
                        entity_ids={"teacher_id": t_id, "count": len(items)},
                    )
                )

        # 6. Class clashes
        for (c_id, d, p), items in class_slots.items():
            if len(items) > 1:
                c_name = classes_by_id.get(c_id, {}).get("name", c_id)
                clashes.append(
                    ClashItem(
                        clash_type="class_clash",
                        severity="hard",
                        day_of_week=d,
                        period_number=p,
                        description=f"Class '{c_name}' has {len(items)} simultaneous subjects on {d} period {p}.",
                        entity_ids={"class_id": c_id, "count": len(items)},
                    )
                )

        # 7. Classroom clashes
        for (rm_id, d, p), items in room_slots.items():
            if len(items) > 1:
                rm_name = rooms_by_id.get(rm_id, {}).get("name", rm_id)
                clashes.append(
                    ClashItem(
                        clash_type="classroom_clash",
                        severity="hard",
                        day_of_week=d,
                        period_number=p,
                        description=f"Classroom '{rm_name}' is double-booked ({len(items)} classes) on {d} period {p}.",
                        entity_ids={"classroom_id": rm_id, "count": len(items)},
                    )
                )

        # 8. Teacher daily, weekly, and consecutive workload limits
        teaching_ps = sorted(p["period_number"] for p in periods if not p.get("is_break", False))
        teacher_day_ps: dict[tuple[str, str], set[int]] = defaultdict(set)
        teacher_week_count: dict[str, int] = defaultdict(int)
        for (t_id, d, p), items in teacher_slots.items():
            if items:
                teacher_day_ps[(t_id, d)].add(p)
                teacher_week_count[t_id] += len(items)

        for t_id, week_cnt in teacher_week_count.items():
            t_info = teachers_by_id.get(t_id, {})
            t_name = t_info.get("full_name", t_id)
            max_week = t_info.get("max_periods_per_week")
            if max_week and week_cnt > max_week:
                clashes.append(
                    ClashItem(
                        clash_type="teacher_workload_exceeded",
                        severity="hard",
                        day_of_week="-",
                        period_number=0,
                        description=f"Teacher '{t_name}' has {week_cnt} periods/week (limit {max_week}).",
                        entity_ids={"teacher_id": t_id},
                    )
                )

        for (t_id, d), ps in teacher_day_ps.items():
            t_info = teachers_by_id.get(t_id, {})
            t_name = t_info.get("full_name", t_id)
            max_day = t_info.get("max_periods_per_day")
            if max_day and len(ps) > max_day:
                clashes.append(
                    ClashItem(
                        clash_type="teacher_workload_exceeded",
                        severity="hard",
                        day_of_week=d,
                        period_number=0,
                        description=f"Teacher '{t_name}' has {len(ps)} periods on {d} (daily limit {max_day}).",
                        entity_ids={"teacher_id": t_id},
                    )
                )
            max_consec = t_info.get("max_consecutive_periods")
            if max_consec and teaching_ps:
                streak = 0
                prev_tp: int | None = None
                for tp in teaching_ps:
                    if prev_tp is not None and (
                        tp != prev_tp + 1 or any(bp in break_periods for bp in range(prev_tp + 1, tp))
                    ):
                        streak = 0
                    prev_tp = tp
                    if tp in ps:
                        streak += 1
                        if streak > max_consec:
                            clashes.append(
                                ClashItem(
                                    clash_type="teacher_workload_exceeded",
                                    severity="hard",
                                    day_of_week=d,
                                    period_number=tp,
                                    description=(
                                        f"Teacher '{t_name}' exceeds max consecutive periods "
                                        f"({streak} > {max_consec}) on {d}."
                                    ),
                                    entity_ids={"teacher_id": t_id},
                                )
                            )
                            break
                    else:
                        streak = 0

        # 9. Weekly requirement mismatch (optional when requirements provided)
        if requirements:
            for req in requirements:
                actual = req_counts.get((req["class_id"], req["subject_id"]), 0)
                expected = req["periods_per_week"]
                if actual != expected:
                    c_name = classes_by_id.get(req["class_id"], {}).get("name", req["class_id"])
                    s_name = subjects_by_id.get(req["subject_id"], {}).get("name", req["subject_id"])
                    clashes.append(
                        ClashItem(
                            clash_type="requirement_mismatch",
                            severity="hard",
                            day_of_week="-",
                            period_number=0,
                            description=(
                                f"Class '{c_name}' / '{s_name}' has {actual} periods scheduled "
                                f"instead of required {expected}."
                            ),
                            entity_ids={"class_id": req["class_id"], "subject_id": req["subject_id"]},
                        )
                    )

        hard_count = sum(1 for c in clashes if c.severity == "hard")
        soft_count = sum(1 for c in clashes if c.severity == "soft")
        return ClashReport(
            is_valid=(hard_count == 0),
            hard_clash_count=hard_count,
            soft_warning_count=soft_count,
            clashes=clashes,
        )
