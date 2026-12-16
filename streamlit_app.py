"""Streamlit entry point for the School Timetable Management System."""

import streamlit as st

from app.core.security import MANAGER_ROLES, UserRole
from app.db.supabase_client import get_anon_client
from app.repositories.entities import (
    AcademicSessionRepository,
    BranchRepository,
    SchoolBrandingRepository,
    SchoolRepository,
)
from app.services.auth_service import AuthService, AuthSession
from app.ui.crud_views import (
    render_academic_sessions,
    render_academics_crud,
    render_schools_branches,
    render_students_parents,
    render_teachers_management,
)
from app.ui.dashboards import render_role_dashboard
from app.ui.reports_views import (
    render_attendance_view,
    render_branding_settings,
    render_notifications_view,
    render_reports_and_ai,
)
from app.ui.theme import apply_saas_theme, render_brand_banner
from app.ui.timetable_views import render_audit_logs, render_timetable_workspace

st.set_page_config(page_title="School Timetable Management System", layout="wide")


def render_auth_screen(auth_service: AuthService) -> None:
    apply_saas_theme(dark_mode=st.session_state.get("dark_mode", False))
    render_brand_banner("School Timetable Management System", "Multi-School AI Scheduling & Operations")

    tab_login, tab_reset = st.tabs(["Sign In", "Reset Password"])
    with tab_login:
        with st.form("login_form"):
            email = st.text_input("Email")
            password = st.text_input("Password", type="password")
            if st.form_submit_button("Login"):
                with st.spinner("Authenticating..."):
                    try:
                        session = auth_service.login(email, password)
                        st.session_state["auth"] = session
                        st.rerun()
                    except Exception as exc:
                        st.error(str(exc))

    with tab_reset:
        with st.form("reset_form"):
            reset_email = st.text_input("Account Email")
            if st.form_submit_button("Send Password Reset Email"):
                try:
                    auth_service.send_password_reset(reset_email)
                    st.success("Password reset email sent. Check your inbox.")
                except Exception as exc:
                    st.error(str(exc))


def main() -> None:
    auth_service = AuthService()
    auth: AuthSession | None = st.session_state.get("auth")

    if not auth:
        render_auth_screen(auth_service)
        return

    client = get_anon_client(auth.access_token)

    with st.sidebar:
        st.markdown(f"**{auth.full_name}**")
        st.caption(f"Role: `{auth.role.value}` | {auth.email}")
        dark_mode = st.toggle("Dark Theme", value=st.session_state.get("dark_mode", False))
        st.session_state["dark_mode"] = dark_mode

        if st.button("Logout"):
            auth_service.logout(auth.access_token)
            st.session_state.pop("auth", None)
            st.rerun()
        st.divider()

        school_repo = SchoolRepository(client)
        branch_repo = BranchRepository(client)
        session_repo = AcademicSessionRepository(client)

        try:
            schools = school_repo.list(order_by="name")
        except Exception as exc:
            st.error(f"Session or database error: {exc}")
            st.info("Your login session may have expired or migrations may not be applied. Try logging out and back in.")
            st.stop()

        if auth.role != UserRole.SUPER_ADMIN and auth.school_id:
            schools = [s for s in schools if s["id"] == auth.school_id]

        selected_school_id = auth.school_id
        selected_school_name = "School Timetable System"
        if schools:
            s_map = {f"{s['name']} ({s['code']})": s for s in schools}
            s_label = st.selectbox("School", list(s_map.keys()))
            selected_school_id = s_map[s_label]["id"]
            selected_school_name = s_map[s_label]["name"]

        try:
            branches = branch_repo.list(
                filters={"school_id": selected_school_id} if selected_school_id else None,
                order_by="name",
            )
        except Exception as exc:
            st.error(f"Database error loading branches: {exc}")
            st.stop()
        if auth.role not in {UserRole.SUPER_ADMIN, UserRole.ADMIN} and auth.branch_id:
            branches = [b for b in branches if b["id"] == auth.branch_id]

        selected_branch_id = auth.branch_id
        selected_branch_name = None
        if branches:
            b_map = {f"{b['name']} ({b['code']})": b for b in branches}
            b_label = st.selectbox("Branch", list(b_map.keys()))
            selected_branch_id = b_map[b_label]["id"]
            selected_branch_name = b_map[b_label]["name"]

        try:
            sessions = (
                session_repo.list(filters={"branch_id": selected_branch_id}, order_by="start_date", ascending=False)
                if selected_branch_id
                else []
            )
        except Exception as exc:
            st.error(f"Database error loading academic sessions: {exc}")
            st.stop()
        selected_session_id = None
        if sessions:
            sess_map = {s["name"]: s["id"] for s in sessions}
            sess_label = st.selectbox("Academic Session", list(sess_map.keys()))
            selected_session_id = sess_map[sess_label]

        pages = ["Dashboard", "Timetable & Exports", "Notifications"]
        if auth.role == UserRole.TEACHER:
            pages = ["Dashboard", "Timetable & Exports", "Attendance", "Notifications"]
        elif auth.role in MANAGER_ROLES:
            pages = [
                "Dashboard",
                "Timetable & Exports",
                "Reports & AI Advisor",
                "Attendance",
                "Notifications",
                "Schools & Branches",
                "Academic Sessions",
                "Teachers & Availability",
                "Academics (Subjects/Rooms/Classes/Periods)",
                "Students, Parents & Users",
                "School Branding",
                "Audit Logs",
            ]
        page = st.radio("Navigation", pages)

    # Apply school branding & SaaS theme
    branding: dict = {}
    if selected_school_id:
        try:
            b_rows = SchoolBrandingRepository(client).list(filters={"school_id": selected_school_id})
            if b_rows:
                branding = b_rows[0]
        except Exception:
            pass

    apply_saas_theme(
        dark_mode=dark_mode,
        primary_color=branding.get("primary_color", "#1E3A8A"),
        accent_color=branding.get("accent_color", "#3B82F6"),
    )
    render_brand_banner(
        selected_school_name,
        branding.get("tagline") or "Smart Academic Scheduling",
        branch_name=selected_branch_name,
        role=auth.role.value,
    )

    if page == "Dashboard":
        render_role_dashboard(client, auth, selected_school_id, selected_branch_id, selected_session_id)
    elif page == "Schools & Branches":
        render_schools_branches(client, auth)
    elif page == "School Branding":
        if not selected_school_id:
            st.warning("Please create or select a School to continue.")
        else:
            render_branding_settings(client, auth, selected_school_id)
    elif not selected_school_id or not selected_branch_id:
        st.warning("Please create or select a School and Branch to continue.")
    elif page == "Notifications":
        render_notifications_view(client, auth, selected_school_id, selected_branch_id)
    elif page == "Academic Sessions":
        render_academic_sessions(client, auth, selected_school_id, selected_branch_id)
    elif page == "Teachers & Availability":
        render_teachers_management(client, auth, selected_school_id, selected_branch_id)
    elif page == "Audit Logs":
        render_audit_logs(client, selected_branch_id)
    elif not selected_session_id:
        st.warning("Please create or select an Academic Session first.")
    elif page == "Reports & AI Advisor":
        render_reports_and_ai(client, selected_branch_id, selected_session_id)
    elif page == "Attendance":
        render_attendance_view(client, auth, selected_school_id, selected_branch_id, selected_session_id)
    elif page == "Academics (Subjects/Rooms/Classes/Periods)":
        render_academics_crud(client, auth, selected_school_id, selected_branch_id, selected_session_id)
    elif page == "Students, Parents & Users":
        render_students_parents(client, auth, selected_school_id, selected_branch_id, selected_session_id)
    else:
        render_timetable_workspace(client, auth, selected_school_id, selected_branch_id, selected_session_id)


if __name__ == "__main__":
    main()
