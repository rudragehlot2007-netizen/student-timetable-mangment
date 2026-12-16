"""Role-specific SaaS dashboards for all 6 user roles."""

import pandas as pd
import streamlit as st

from app.core.security import UserRole
from app.models.domain import TeacherAvailabilityCreate
from app.repositories.entities import (
    AttendanceRepository,
    BranchRepository,
    ParentRepository,
    ParentStudentRepository,
    SchoolRepository,
    StudentRepository,
    TeacherAvailabilityRepository,
    TeacherRepository,
    TimetableEntryRepository,
    TimetableVersionRepository,
)
from app.services.ai_advisor_service import AIAdvisorService
from app.services.analytics_service import AnalyticsService
from app.services.auth_service import AuthSession
from app.services.export_service import build_timetable_grid
from app.services.notification_service import NotificationService
from app.services.timetable_service import TimetableService
from app.ui.theme import render_html_timetable, render_kpi_row


def render_role_dashboard(
    client,
    auth: AuthSession,
    school_id: str | None,
    branch_id: str | None,
    session_id: str | None,
) -> None:
    role = auth.role
    if role == UserRole.SUPER_ADMIN:
        _render_super_admin_dashboard(client, auth, school_id, branch_id, session_id)
    elif role == UserRole.ADMIN:
        _render_school_admin_dashboard(client, auth, school_id, branch_id, session_id)
    elif role == UserRole.PRINCIPAL:
        _render_principal_dashboard(client, auth, school_id, branch_id, session_id)
    elif role == UserRole.TEACHER:
        _render_teacher_dashboard(client, auth, branch_id, session_id)
    elif role == UserRole.STUDENT:
        _render_student_dashboard(client, auth, branch_id, session_id)
    elif role == UserRole.PARENT:
        _render_parent_dashboard(client, auth, branch_id, session_id)


def _render_super_admin_dashboard(client, auth, school_id, branch_id, session_id):
    st.subheader("Super Admin Command Center")
    schools = SchoolRepository(client).list()
    branches = BranchRepository(client).list()
    teachers = TeacherRepository(client).list()
    students = StudentRepository(client).list()

    render_kpi_row([
        ("Total Schools", len(schools)),
        ("Total Branches", len(branches)),
        ("Total Teachers", len(teachers)),
        ("Total Students", len(students)),
    ])

    if branches:
        st.markdown("#### Branch Distribution Across Schools")
        df_b = pd.DataFrame(branches)
        if "school_id" in df_b.columns:
            counts = df_b.groupby("school_id").size().reset_index(name="Branches")
            st.bar_chart(counts.set_index("school_id"))

    if branch_id and session_id:
        _render_branch_analytics_block(client, branch_id, session_id)


def _render_school_admin_dashboard(client, auth, school_id, branch_id, session_id):
    st.subheader("School Admin Dashboard")
    branches = BranchRepository(client).list(filters={"school_id": school_id} if school_id else None)
    teachers = TeacherRepository(client).list(filters={"school_id": school_id} if school_id else None)
    students = StudentRepository(client).list(filters={"school_id": school_id} if school_id else None)
    versions = TimetableVersionRepository(client).list(filters={"school_id": school_id} if school_id else None)

    render_kpi_row([
        ("School Branches", len(branches)),
        ("Teachers", len(teachers)),
        ("Students", len(students)),
        ("Published Timetables", sum(1 for v in versions if v.get("status") == "published")),
    ])

    if branch_id and session_id:
        _render_branch_analytics_block(client, branch_id, session_id)


def _render_principal_dashboard(client, auth, school_id, branch_id, session_id):
    st.subheader("Principal Operations Dashboard")
    if not branch_id or not session_id:
        st.info("Select a branch and academic session to view branch analytics.")
        return
    _render_branch_analytics_block(client, branch_id, session_id)


def _render_branch_analytics_block(client, branch_id: str, session_id: str) -> None:
    tt_service = TimetableService(client)
    ctx = tt_service.load_branch_context(branch_id, session_id)
    versions = TimetableVersionRepository(client).list(
        filters={"branch_id": branch_id, "academic_session_id": session_id},
        order_by="version_number",
        ascending=False,
    )
    active_v = next((v for v in versions if v["status"] == "published"), versions[0] if versions else None)
    entries = (
        TimetableEntryRepository(client).list(filters={"version_id": active_v["id"]}, limit=5000)
        if active_v
        else []
    )

    render_kpi_row([
        ("Active Teachers", len(ctx["teachers"])),
        ("Classes & Sections", len(ctx["classes"])),
        ("Classrooms & Labs", len(ctx["classrooms"])),
        ("Scheduled Slots", len(entries)),
    ])

    analytics = AnalyticsService()
    working_days = ctx["branch"].get("working_days") or ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]

    c1, c2 = st.columns(2)
    with c1:
        st.markdown("#### Teacher Workload (Periods / Week)")
        wl = analytics.compute_teacher_workload(teachers=ctx["teachers"], entries=entries, working_days=working_days)
        if wl:
            df_wl = pd.DataFrame(wl)
            df_wl["teacher_label"] = df_wl["teacher_name"] + " (" + df_wl["employee_code"].astype(str) + ")"
            st.bar_chart(df_wl.set_index("teacher_label")["assigned_periods"])
        else:
            st.info("No teacher workload data yet.")

    with c2:
        st.markdown("#### Classroom Utilization (%)")
        ru = analytics.compute_classroom_utilization(
            classrooms=ctx["classrooms"],
            entries=entries,
            working_days=working_days,
            periods=ctx["periods"],
        )
        if ru:
            df_ru = pd.DataFrame(ru)
            df_ru["room_label"] = df_ru["classroom_name"] + " (" + df_ru["code"].astype(str) + ")"
            st.bar_chart(df_ru.set_index("room_label")["utilization_pct"])
        else:
            st.info("No classroom utilization data yet.")

    st.markdown("#### AI Scheduling Advisor")
    recs = AIAdvisorService().analyze_schedule(
        entries=entries,
        teachers=ctx["teachers"],
        classrooms=ctx["classrooms"],
        subjects=ctx["subjects"],
        periods=ctx["periods"],
        working_days=working_days,
    )
    for rec in recs:
        badge = "Warning" if rec.severity == "warning" else ("Optimization" if rec.severity == "optimization" else "Info")
        with st.expander(f"[{badge}] {rec.title}", expanded=(rec.severity != "info")):
            st.write(rec.explanation)
            st.caption(f"Suggested Action: {rec.suggested_action}")


def _render_teacher_dashboard(client, auth: AuthSession, branch_id: str | None, session_id: str | None):
    st.subheader("Teacher Portal")
    if not branch_id or not session_id:
        st.info("No branch or academic session assigned.")
        return

    teachers = TeacherRepository(client).list(filters={"branch_id": branch_id, "user_id": auth.user_id})
    if not teachers:
        teachers = TeacherRepository(client).list(filters={"branch_id": branch_id, "email": auth.email})
    teacher = teachers[0] if teachers else None
    if not teacher:
        st.warning("Your login is not linked to a teacher profile yet. Ask an admin to add your teacher record.")
    versions = TimetableVersionRepository(client).list(
        filters={"branch_id": branch_id, "academic_session_id": session_id, "status": "published"},
        order_by="version_number",
        ascending=False,
        limit=1,
    )
    if not versions:
        st.info("No published timetable is available yet.")
        _render_user_notifications_widget(client, auth, branch_id)
        return

    ctx = TimetableService(client).load_branch_context(branch_id, session_id)
    entries = TimetableEntryRepository(client).list(filters={"version_id": versions[0]["id"]}, limit=5000)
    my_entries = [e for e in entries if teacher and e["teacher_id"] == teacher["id"]] if teacher else []

    render_kpi_row([
        ("My Weekly Periods", len(my_entries)),
        ("Max Weekly Limit", teacher.get("max_periods_per_week", 30) if teacher else "-"),
        ("Published Version", f"v{versions[0]['version_number']}"),
    ])

    if teacher:
        headers, rows = build_timetable_grid(
            entries=my_entries,
            working_days=ctx["branch"].get("working_days") or ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"],
            periods=ctx["periods"],
            subjects_by_id={s["id"]: s["name"] for s in ctx["subjects"]},
            teachers_by_id={t["id"]: t["full_name"] for t in ctx["teachers"]},
            rooms_by_id={r["id"]: r["name"] for r in ctx["classrooms"]},
            classes_by_id={c["id"]: c["name"] for c in ctx["classes"]},
            filter_teacher_id=teacher["id"],
        )
        render_html_timetable(headers, rows)

        with st.expander("Update My Availability / Preferred Periods"):
            working_days = ctx["branch"].get("working_days") or ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]
            teaching_ps = [p["period_number"] for p in ctx["periods"] if not p.get("is_break")]
            if working_days and teaching_ps:
                with st.form("teacher_self_avail_form"):
                    a_day = st.selectbox("Day", working_days)
                    a_per = st.selectbox("Period", teaching_ps)
                    c_a, c_p = st.columns(2)
                    a_ok = c_a.checkbox("Available", value=True)
                    a_pref = c_p.checkbox("Preferred", value=False)
                    if st.form_submit_button("Save My Availability"):
                        try:
                            TeacherAvailabilityRepository(client).upsert_slot(
                                TeacherAvailabilityCreate(
                                    school_id=teacher["school_id"],
                                    branch_id=branch_id,
                                    teacher_id=teacher["id"],
                                    day_of_week=a_day,
                                    period_number=int(a_per),
                                    is_available=a_ok,
                                    is_preferred=a_pref,
                                )
                            )
                            st.success("Availability updated.")
                        except Exception as exc:
                            st.error(str(exc))

    _render_user_notifications_widget(client, auth, branch_id)


def _render_student_dashboard(client, auth: AuthSession, branch_id: str | None, session_id: str | None):
    st.subheader("Student Portal")
    if not branch_id or not session_id:
        st.info("No branch or academic session assigned.")
        return

    students = StudentRepository(client).list(filters={"branch_id": branch_id, "user_id": auth.user_id})
    if not students:
        students = StudentRepository(client).list(filters={"branch_id": branch_id, "email": auth.email})
    student = students[0] if students else None
    att_rows = (
        AttendanceRepository(client).list(filters={"student_id": student["id"]}, limit=100)
        if student
        else []
    )
    present_cnt = sum(1 for a in att_rows if a["status"] == "present")
    att_pct = f"{round((present_cnt / len(att_rows)) * 100, 1)}%" if att_rows else "N/A"

    versions = TimetableVersionRepository(client).list(
        filters={"branch_id": branch_id, "academic_session_id": session_id, "status": "published"},
        order_by="version_number",
        ascending=False,
        limit=1,
    )
    render_kpi_row([
        ("Student", student["full_name"] if student else auth.full_name),
        ("Attendance Rate", att_pct),
        ("Timetable Status", "Published" if versions else "Pending"),
    ])

    if versions and student and student.get("class_id"):
        ctx = TimetableService(client).load_branch_context(branch_id, session_id)
        entries = TimetableEntryRepository(client).list(
            filters={"version_id": versions[0]["id"], "class_id": student["class_id"]}, limit=1000
        )
        headers, rows = build_timetable_grid(
            entries=entries,
            working_days=ctx["branch"].get("working_days") or ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"],
            periods=ctx["periods"],
            subjects_by_id={s["id"]: s["name"] for s in ctx["subjects"]},
            teachers_by_id={t["id"]: t["full_name"] for t in ctx["teachers"]},
            rooms_by_id={r["id"]: r["name"] for r in ctx["classrooms"]},
            classes_by_id={c["id"]: c["name"] for c in ctx["classes"]},
            filter_class_id=student["class_id"],
        )
        render_html_timetable(headers, rows)

    _render_user_notifications_widget(client, auth, branch_id)


def _render_parent_dashboard(client, auth: AuthSession, branch_id: str | None, session_id: str | None):
    st.subheader("Parent Portal")
    if not branch_id or not session_id:
        st.info("No branch or academic session assigned.")
        return

    parents = ParentRepository(client).list(filters={"branch_id": branch_id, "user_id": auth.user_id})
    if not parents:
        parents = ParentRepository(client).list(filters={"branch_id": branch_id, "email": auth.email})
    parent = parents[0] if parents else None
    links = (
        ParentStudentRepository(client).list(filters={"parent_id": parent["id"]})
        if parent
        else []
    )
    student_ids = {lk["student_id"] for lk in links}
    all_students = StudentRepository(client).list(filters={"branch_id": branch_id}, limit=5000)
    children = [s for s in all_students if s["id"] in student_ids]

    render_kpi_row([
        ("Parent", parent["full_name"] if parent else auth.full_name),
        ("Linked Students", len(children)),
    ])

    versions = TimetableVersionRepository(client).list(
        filters={"branch_id": branch_id, "academic_session_id": session_id, "status": "published"},
        order_by="version_number",
        ascending=False,
        limit=1,
    )
    if children and versions:
        ctx = TimetableService(client).load_branch_context(branch_id, session_id)
        for child in children:
            st.markdown(f"#### {child['full_name']} ({child['admission_number']})")
            if child.get("class_id"):
                entries = TimetableEntryRepository(client).list(
                    filters={"version_id": versions[0]["id"], "class_id": child["class_id"]}, limit=1000
                )
                headers, rows = build_timetable_grid(
                    entries=entries,
                    working_days=ctx["branch"].get("working_days") or ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"],
                    periods=ctx["periods"],
                    subjects_by_id={s["id"]: s["name"] for s in ctx["subjects"]},
                    teachers_by_id={t["id"]: t["full_name"] for t in ctx["teachers"]},
                    rooms_by_id={r["id"]: r["name"] for r in ctx["classrooms"]},
                    classes_by_id={c["id"]: c["name"] for c in ctx["classes"]},
                    filter_class_id=child["class_id"],
                )
                render_html_timetable(headers, rows)

    _render_user_notifications_widget(client, auth, branch_id)


def _render_user_notifications_widget(client, auth: AuthSession, branch_id: str | None):
    st.markdown("#### Recent Notifications")
    svc = NotificationService(client)
    notifs = svc.list_for_user(branch_id=branch_id, user_id=auth.user_id, role=auth.role.value, limit=10)
    if not notifs:
        st.caption("No notifications.")
        return
    for n in notifs:
        status_txt = "Read" if n.get("is_read") else "Unread"
        st.info(f"**{n['title']}** ({n['category']} | {status_txt})\n\n{n['message']}")
