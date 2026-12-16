"""Analytics service for teacher workload, classroom utilization, and dashboard KPIs."""

from collections import defaultdict
from typing import Any


class AnalyticsService:
    """Computes workload, classroom utilization, and scheduling metrics."""

    def compute_teacher_workload(
        self,
        *,
        teachers: list[dict[str, Any]],
        entries: list[dict[str, Any]],
        working_days: list[str],
    ) -> list[dict[str, Any]]:
        teacher_day_counts: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
        teacher_total: dict[str, int] = defaultdict(int)

        for e in entries:
            t_id = e["teacher_id"]
            teacher_total[t_id] += 1
            teacher_day_counts[t_id][e["day_of_week"]] += 1

        report: list[dict[str, Any]] = []
        for t in teachers:
            t_id = t["id"]
            assigned = teacher_total.get(t_id, 0)
            max_week = t.get("max_periods_per_week", 30) or 30
            util_pct = round((assigned / max_week) * 100.0, 1)
            day_loads = {d: teacher_day_counts[t_id].get(d, 0) for d in working_days}
            peak_day_load = max(day_loads.values()) if day_loads else 0
            report.append(
                {
                    "teacher_id": t_id,
                    "teacher_name": t["full_name"],
                    "employee_code": t.get("employee_code", ""),
                    "assigned_periods": assigned,
                    "max_periods_per_week": max_week,
                    "utilization_pct": util_pct,
                    "peak_day_load": peak_day_load,
                    "max_periods_per_day": t.get("max_periods_per_day", 6),
                    **{f"day_{d}": day_loads[d] for d in working_days},
                }
            )
        return sorted(report, key=lambda r: r["utilization_pct"], reverse=True)

    def compute_classroom_utilization(
        self,
        *,
        classrooms: list[dict[str, Any]],
        entries: list[dict[str, Any]],
        working_days: list[str],
        periods: list[dict[str, Any]],
    ) -> list[dict[str, Any]]:
        teaching_periods_count = sum(1 for p in periods if not p.get("is_break", False))
        total_weekly_slots = max(1, len(working_days) * teaching_periods_count)

        room_counts: dict[str, int] = defaultdict(int)
        for e in entries:
            room_counts[e["classroom_id"]] += 1

        report: list[dict[str, Any]] = []
        for rm in classrooms:
            rm_id = rm["id"]
            booked = room_counts.get(rm_id, 0)
            util_pct = round((booked / total_weekly_slots) * 100.0, 1)
            report.append(
                {
                    "classroom_id": rm_id,
                    "classroom_name": rm["name"],
                    "code": rm.get("code", ""),
                    "room_type": rm.get("room_type", "regular"),
                    "capacity": rm.get("capacity", 0),
                    "booked_slots": booked,
                    "available_slots": total_weekly_slots,
                    "utilization_pct": util_pct,
                }
            )
        return sorted(report, key=lambda r: r["utilization_pct"], reverse=True)
