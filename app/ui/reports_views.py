"""Views for Workload Reports, Room Utilization, Attendance, Notifications, and School Branding."""

from datetime import date
import pandas as pd
import streamlit as st

from app.core.security import MANAGER_ROLES, UserRole
from app.models.domain import AttendanceCreate, SchoolBrandingCreate
from app.repositories.entities import (
    AttendanceRepository,
    ClassSectionRepository,
    SchoolBrandingRepository,
    StudentRepository,
    TimetableEntryRepository,
    TimetableVersionRepository,
)
from app.services.ai_advisor_service import AIAdvisorService
from app.services.analytics_service import AnalyticsService
from app.services.auth_service import AuthSession
from app.services.notification_service import NotificationService
from app.services.timetable_service import TimetableService


def render_reports_and_ai(client, branch_id: str, session_id: str) -> None:
    st.subheader("Workload, Classroom Utilization & AI Advisor")
    tt_service = TimetableService(client)
    ctx = tt_service.load_branch_context(branch_id, session_id)
    versions = TimetableVersionRepository(client).list(
        filters={"branch_id": branch_id, "academic_session_id": session_id},
        order_by="version_number",
        ascending=False,
    )
    if not versions:
        st.info("Generate a timetable version first to view workload and utilization reports.")
        return

    v_map = {f"v{v['version_number']} - {v['name']} [{v['status']}]": v for v in versions}
    sel = st.selectbox("Timetable Version", list(v_map.keys()))
    version = v_map[sel]
    entries = TimetableEntryRepository(client).list(filters={"version_id": version["id"]}, limit=5000)
    working_days = ctx["branch"].get("working_days") or ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]

    analytics = AnalyticsService()
    t1, t2, t3 = st.tabs(["Teacher Workload", "Classroom Utilization", "AI Optimization Advisor"])

    with t1:
        search_t = st.text_input("Search Teacher", placeholder="Filter by name or code...")
        wl = analytics.compute_teacher_workload(teachers=ctx["teachers"], entries=entries, working_days=working_days)
        if search_t:
            q = search_t.lower()
            wl = [r for r in wl if q in r["teacher_name"].lower() or q in r["employee_code"].lower()]
        if wl:
            df = pd.DataFrame(wl)
            df["teacher_label"] = df["teacher_name"] + " (" + df["employee_code"].astype(str) + ")"
            st.bar_chart(df.set_index("teacher_label")["utilization_pct"])
            st.dataframe(df.drop(columns=["teacher_label"]), use_container_width=True)
        else:
            st.info("No matching teachers.")

    with t2:
        search_r = st.text_input("Search Classroom", placeholder="Filter by room name or type...")
        ru = analytics.compute_classroom_utilization(
            classrooms=ctx["classrooms"],
            entries=entries,
            working_days=working_days,
            periods=ctx["periods"],
        )
        if search_r:
            q = search_r.lower()
            ru = [r for r in ru if q in r["classroom_name"].lower() or q in r["room_type"].lower()]
        if ru:
            df = pd.DataFrame(ru)
            df["room_label"] = df["classroom_name"] + " (" + df["code"].astype(str) + ")"
            st.bar_chart(df.set_index("room_label")["utilization_pct"])
            st.dataframe(df.drop(columns=["room_label"]), use_container_width=True)
        else:
            st.info("No matching classrooms.")

    with t3:
        recs = AIAdvisorService().analyze_schedule(
            entries=entries,
            teachers=ctx["teachers"],
            classrooms=ctx["classrooms"],
            subjects=ctx["subjects"],
            periods=ctx["periods"],
            working_days=working_days,
        )
        for rec in recs:
            st.markdown(f"**[{rec.category}] {rec.title}**")
            st.write(rec.explanation)
            st.caption(f"Recommendation: {rec.suggested_action}")
            st.divider()


def render_attendance_view(client, auth: AuthSession, school_id: str, branch_id: str, session_id: str) -> None:
    st.subheader("Attendance Management")
    att_repo = AttendanceRepository(client)
    cls_repo = ClassSectionRepository(client)
    st_repo = StudentRepository(client)

    classes = cls_repo.list(filters={"branch_id": branch_id, "academic_session_id": session_id}, order_by="name")
    if not classes:
        st.info("No classes found for this academic session.")
        return

    c_map = {c["name"]: c["id"] for c in classes}
    sel_cls = st.selectbox("Select Class", list(c_map.keys()))
    class_id = c_map[sel_cls]
    students = st_repo.list(filters={"branch_id": branch_id, "class_id": class_id}, order_by="full_name")

    tab_mark, tab_history = st.tabs(["Mark Attendance", "Attendance History"])
    with tab_mark:
        if not students:
            st.info("No students enrolled in this class.")
        else:
            att_date = st.date_input("Date", value=date.today())
            with st.form("mark_attendance_form"):
                statuses: dict[str, str] = {}
                for s in students:
                    statuses[s["id"]] = st.selectbox(
                        f"{s['full_name']} ({s['admission_number']})",
                        ["present", "absent", "late", "excused"],
                        key=f"att_{s['id']}",
                    )
                if st.form_submit_button("Save Attendance"):
                    try:
                        existing_rows = att_repo.list(
                            filters={
                                "branch_id": branch_id,
                                "class_id": class_id,
                                "attendance_date": att_date.isoformat(),
                            },
                            limit=500,
                        )
                        existing_by_student = {
                            r["student_id"]: r["id"]
                            for r in existing_rows
                            if r.get("timetable_entry_id") is None
                        }
                        for s_id, status_val in statuses.items():
                            if s_id in existing_by_student:
                                att_repo.update(
                                    existing_by_student[s_id],
                                    {"status": status_val, "marked_by": auth.user_id},
                                )
                            else:
                                att_repo.create(
                                    AttendanceCreate(
                                        school_id=school_id,
                                        branch_id=branch_id,
                                        class_id=class_id,
                                        student_id=s_id,
                                        attendance_date=att_date,
                                        status=status_val,
                                        marked_by=auth.user_id,
                                    )
                                )
                        st.success("Attendance saved.")
                        st.rerun()
                    except Exception as exc:
                        st.error(str(exc))

    with tab_history:
        rows = att_repo.list(filters={"branch_id": branch_id, "class_id": class_id}, order_by="attendance_date", ascending=False, limit=200)
        if rows:
            st.dataframe(pd.DataFrame(rows), use_container_width=True)
        else:
            st.info("No attendance records yet.")


def render_notifications_view(client, auth: AuthSession, school_id: str, branch_id: str) -> None:
    st.subheader("Notifications Center")
    svc = NotificationService(client)

    if auth.role in MANAGER_ROLES:
        with st.expander("Send Branch Notification"):
            with st.form("send_notif_form"):
                title = st.text_input("Title")
                message = st.text_area("Message")
                c1, c2 = st.columns(2)
                category = c1.selectbox("Category", ["timetable", "attendance", "system", "alert"])
                target_role = c2.selectbox(
                    "Target Role",
                    ["All Branch Users", "teacher", "student", "parent", "principal"],
                )
                if st.form_submit_button("Send Notification"):
                    try:
                        svc.send_notification(
                            school_id=school_id,
                            branch_id=branch_id,
                            title=title,
                            message=message,
                            category=category,
                            recipient_role=None if target_role == "All Branch Users" else target_role,
                            created_by=auth.user_id,
                        )
                        st.success("Notification sent.")
                        st.rerun()
                    except Exception as exc:
                        st.error(str(exc))

    notifs = svc.list_for_user(branch_id=branch_id, user_id=auth.user_id, role=auth.role.value, limit=50)
    if not notifs:
        st.info("No notifications found.")
        return

    for n in notifs:
        col1, col2 = st.columns([5, 1])
        col1.markdown(f"**{n['title']}** `{n['category']}`")
        col1.write(n["message"])
        can_mark_read = n.get("recipient_user_id") == auth.user_id or auth.role in MANAGER_ROLES
        if not n.get("is_read") and can_mark_read:
            if col2.button("Mark Read", key=f"read_{n['id']}"):
                svc.mark_as_read(n["id"])
                st.rerun()
        elif n.get("is_read"):
            col2.caption("Read")
        st.divider()


def render_branding_settings(client, auth: AuthSession, school_id: str) -> None:
    st.subheader("Custom School Branding")
    repo = SchoolBrandingRepository(client)
    existing = repo.list(filters={"school_id": school_id})
    current = existing[0] if existing else {}

    with st.form("branding_form"):
        c1, c2 = st.columns(2)
        primary = c1.color_picker("Primary Color", value=current.get("primary_color") or "#1E3A8A")
        accent = c2.color_picker("Accent Color", value=current.get("accent_color") or "#3B82F6")
        tagline = st.text_input("School Tagline", value=current.get("tagline") or "Smart Academic Scheduling")
        logo_url = st.text_input("Logo URL (optional)", value=current.get("logo_url") or "")
        if st.form_submit_button("Save Branding"):
            try:
                repo.upsert_branding(
                    SchoolBrandingCreate(
                        school_id=school_id,
                        primary_color=primary,
                        accent_color=accent,
                        tagline=tagline,
                        logo_url=logo_url or None,
                    )
                )
                st.success("Branding saved.")
                st.rerun()
            except Exception as exc:
                st.error(str(exc))
