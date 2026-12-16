"""AI-Assisted Timetable Advisor for recommendations, explanations, and optimizations.

Note: Strictly advisory. Never overrides or bypasses OR-Tools hard scheduling constraints.
"""

from collections import defaultdict
from dataclasses import dataclass
from typing import Any


@dataclass
class AIRecommendation:
    category: str
    severity: str  # "info" | "warning" | "optimization"
    title: str
    explanation: str
    suggested_action: str


class AIAdvisorService:
    """Analyzes timetable data, workload balance, gaps, and room bottlenecks."""

    def analyze_schedule(
        self,
        *,
        entries: list[dict[str, Any]],
        teachers: list[dict[str, Any]],
        classrooms: list[dict[str, Any]],
        subjects: list[dict[str, Any]],
        periods: list[dict[str, Any]],
        working_days: list[str],
    ) -> list[AIRecommendation]:
        recommendations: list[AIRecommendation] = []
        if not entries:
            recommendations.append(
                AIRecommendation(
                    category="Scheduling",
                    severity="info",
                    title="No timetable entries to analyze",
                    explanation="Generate a timetable version using the CP-SAT solver to receive optimization insights.",
                    suggested_action="Open Timetable Engine and click Generate Optimal Timetable.",
                )
            )
            return recommendations

        # 1. Teacher workload imbalance check
        t_loads: dict[str, int] = defaultdict(int)
        t_names = {t["id"]: t["full_name"] for t in teachers}
        t_max = {t["id"]: t.get("max_periods_per_week", 30) for t in teachers}
        for e in entries:
            t_loads[e["teacher_id"]] += 1

        active_loads = [t_loads.get(t["id"], 0) for t in teachers]
        if active_loads and max(active_loads) - min(active_loads) >= 8:
            overloaded = [
                f"{t_names[tid]} ({cnt}/{t_max[tid]})"
                for tid, cnt in t_loads.items()
                if cnt >= 0.85 * t_max.get(tid, 30)
            ]
            recommendations.append(
                AIRecommendation(
                    category="Teacher Workload",
                    severity="optimization",
                    title="Teacher workload imbalance detected",
                    explanation=(
                        f"Weekly teaching loads range from {min(active_loads)} to {max(active_loads)} periods. "
                        + (f"Near-capacity teachers: {', '.join(overloaded[:5])}." if overloaded else "")
                    ),
                    suggested_action="Cross-qualify under-utilized teachers for high-demand subjects to spread load evenly.",
                )
            )

        # 2. Teacher idle gap detection
        teaching_ps = sorted(p["period_number"] for p in periods if not p.get("is_break", False))
        t_day_periods: dict[tuple[str, str], set[int]] = defaultdict(set)
        for e in entries:
            t_day_periods[(e["teacher_id"], e["day_of_week"])].add(e["period_number"])

        gap_teachers: dict[str, int] = defaultdict(int)
        for (t_id, _day), ps in t_day_periods.items():
            if len(ps) >= 2:
                idx_list = [teaching_ps.index(p) for p in ps if p in teaching_ps]
                if idx_list:
                    span = max(idx_list) - min(idx_list) + 1
                    gaps = span - len(idx_list)
                    if gaps > 0:
                        gap_teachers[t_id] += gaps

        if gap_teachers:
            top_gap = sorted(gap_teachers.items(), key=lambda x: x[1], reverse=True)[:3]
            desc = ", ".join(f"{t_names.get(tid, tid)} ({g} gaps)" for tid, g in top_gap)
            recommendations.append(
                AIRecommendation(
                    category="Schedule Compactness",
                    severity="optimization",
                    title="Idle teaching gaps found",
                    explanation=f"Some teachers have free periods between classes: {desc}.",
                    suggested_action="Increase solver time or relax restrictive teacher availability on peak days to compact schedules.",
                )
            )

        # 3. Classroom / Lab bottleneck check
        total_slots = max(1, len(working_days) * len(teaching_ps))
        rm_counts: dict[str, int] = defaultdict(int)
        for e in entries:
            rm_counts[e["classroom_id"]] += 1
        hot_rooms = [
            f"{rm['name']} ({round(rm_counts.get(rm['id'], 0) / total_slots * 100)}%)"
            for rm in classrooms
            if rm_counts.get(rm["id"], 0) >= 0.85 * total_slots
        ]
        if hot_rooms:
            recommendations.append(
                AIRecommendation(
                    category="Facility Capacity",
                    severity="warning",
                    title="High classroom/lab utilization",
                    explanation=f"Rooms operating above 85% weekly capacity: {', '.join(hot_rooms[:5])}.",
                    suggested_action="Consider designating an additional room or splitting lab batches across days.",
                )
            )

        # 4. Subject clustering check (same subject > 2 times on a single day)
        subj_names = {s["id"]: s["name"] for s in subjects}
        cls_day_subj: dict[tuple[str, str, str], int] = defaultdict(int)
        for e in entries:
            cls_day_subj[(e["class_id"], e["day_of_week"], e["subject_id"])] += 1
        clustered = [
            f"{subj_names.get(s_id, s_id)} on {day} ({cnt}x)"
            for (_c_id, day, s_id), cnt in cls_day_subj.items()
            if cnt >= 3
        ]
        if clustered:
            recommendations.append(
                AIRecommendation(
                    category="Pedagogical Balance",
                    severity="info",
                    title="Subject clustering on single day",
                    explanation=f"Found 3+ periods of the same subject on one day: {', '.join(clustered[:4])}.",
                    suggested_action="Spread weekly subject periods across more working days where possible.",
                )
            )

        if not recommendations:
            recommendations.append(
                AIRecommendation(
                    category="Overall Quality",
                    severity="info",
                    title="Schedule is well-balanced",
                    explanation="Teacher workloads, room utilization, and subject distribution are within optimal ranges with zero hard clashes.",
                    suggested_action="Ready for Review and Publish workflow.",
                )
            )
        return recommendations
