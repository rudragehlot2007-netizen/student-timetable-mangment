"""Streamlit views for Timetable Generation, Conflict Detection, Manual Editing, Workflows, and Exports."""

import pandas as pd
import streamlit as st

from app.core.exceptions import SolverInfeasibleError
from app.core.security import MANAGER_ROLES
from app.repositories.entities import (
    AuditLogRepository,
    TimetableEntryRepository,
    TimetableVersionRepository,
)
from app.services.auth_service import AuthSession
from app.services.export_service import (
    build_timetable_grid,
    export_timetable_excel,
    export_timetable_pdf,
)
from app.services.notification_service import NotificationService
from app.services.timetable_service import TimetableService
from app.ui.theme import render_html_timetable


def render_timetable_workspace(
    client, auth: AuthSession, school_id: str, branch_id: str, session_id: str
) -> None:
    st.subheader("Timetable Engine, Editor & Exports")
    tt_service = TimetableService(client)
    v_repo = TimetableVersionRepository(client)
    e_repo = TimetableEntryRepository(client)

    is_manager = auth.role in MANAGER_ROLES
    versions = v_repo.list(
        filters={"branch_id": branch_id, "academic_session_id": session_id},
        order_by="version_number",
        ascending=False,
    )
    if not is_manager:
        versions = [v for v in versions if v["status"] == "published"]

    if is_manager:
        with st.expander("Generate New Automatic Timetable (OR-Tools CP-SAT)", expanded=not versions):
            with st.form("generate_tt_form"):
                v_name = st.text_input("Version Name", value="Auto-Generated Schedule")
                max_sec = st.slider("Solver Max Time (seconds)", 5, 120, 30)
                if st.form_submit_button("Generate Optimal Timetable"):
                    with st.spinner("Running OR-Tools CP-SAT constraint solver..."):
                        try:
                            res = tt_service.generate_timetable(
                                school_id=school_id,
                                branch_id=branch_id,
                                academic_session_id=session_id,
                                version_name=v_name,
                                actor_id=auth.user_id,
                                actor_email=auth.email,
                                actor_role=auth.role,
                                max_time_seconds=max_sec,
                            )
                            v = res["version"]
                            st.success(
                                f"Generated '{v['name']}' (v{v['version_number']}) | "
                                f"Status: {v['solver_status']} | Entries: {len(res['entries'])}"
                            )
                            st.rerun()
                        except SolverInfeasibleError as inf:
                            st.error(str(inf))
                            if inf.diagnostics:
                                st.markdown("**Why it could not be generated:**")
                                for d in inf.diagnostics:
                                    st.write(f"- {d}")
                            if inf.suggestions:
                                st.markdown("**Suggested fixes:**")
                                for s in inf.suggestions:
                                    st.write(f"- {s}")
                        except Exception as exc:
                            st.error(str(exc))

    if not versions:
        st.info("No timetable versions available for this branch & session yet.")
        return

    v_map = {f"v{v['version_number']} - {v['name']} [{v['status'].upper()}]": v for v in versions}
    selected_label = st.selectbox("Select Timetable Version", list(v_map.keys()))
    selected_version = v_map[selected_label]
    version_id = selected_version["id"]

    ctx = tt_service.load_branch_context(branch_id, session_id)
    entries = e_repo.list(filters={"version_id": version_id}, limit=5000)

    subjects_by_id = {s["id"]: s["name"] for s in ctx["subjects"]}
    teachers_by_id = {t["id"]: t["full_name"] for t in ctx["teachers"]}
    rooms_by_id = {r["id"]: r["name"] for r in ctx["classrooms"]}
    classes_by_id = {c["id"]: c["name"] for c in ctx["classes"]}
    working_days = ctx["branch"].get("working_days") or ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]

    # Workflow & Clash Check Bar
    if is_manager:
        c1, c2, c3, c4 = st.columns(4)
        if c1.button("Run Clash Detection"):
            report = tt_service.check_version_clashes(version_id)
            if report.is_valid:
                st.success("Zero hard-constraint violations detected!")
            else:
                st.error(f"Detected {report.hard_clash_count} hard clash(es):")
                for clash in report.clashes:
                    st.write(f"- [{clash.clash_type}] {clash.description}")

        if selected_version["status"] == "draft" and c2.button("Submit for Review"):
            try:
                tt_service.transition_version_status(
                    version_id=version_id,
                    target_status="in_review",
                    actor_id=auth.user_id,
                    actor_email=auth.email,
                    actor_role=auth.role,
                )
                st.success("Moved to In Review.")
                st.rerun()
            except Exception as exc:
                st.error(str(exc))

        if selected_version["status"] == "in_review" and c3.button("Publish Timetable"):
            try:
                tt_service.transition_version_status(
                    version_id=version_id,
                    target_status="published",
                    actor_id=auth.user_id,
                    actor_email=auth.email,
                    actor_role=auth.role,
                )
                NotificationService(client).send_notification(
                    school_id=school_id,
                    branch_id=branch_id,
                    title=f"Timetable Published: {selected_version['name']}",
                    message=f"Version v{selected_version['version_number']} is now live for your branch.",
                    category="timetable",
                    created_by=auth.user_id,
                )
                st.success("Timetable Published!")
                st.rerun()
            except Exception as exc:
                st.error(str(exc))

        if selected_version["status"] in {"draft", "in_review", "published"} and c4.button("Archive"):
            try:
                tt_service.transition_version_status(
                    version_id=version_id,
                    target_status="archived",
                    actor_id=auth.user_id,
                    actor_email=auth.email,
                    actor_role=auth.role,
                )
                st.rerun()
            except Exception as exc:
                st.error(str(exc))

    # Filter & Grid View + Exports
    f1, f2 = st.columns(2)
    cls_options = [None] + list(classes_by_id.keys())
    cls_id = f1.selectbox(
        "Filter by Class",
        cls_options,
        format_func=lambda x: "All Classes" if x is None else classes_by_id.get(x, str(x)),
    )
    teach_options = [None] + list(teachers_by_id.keys())
    teach_id = f2.selectbox(
        "Filter by Teacher",
        teach_options,
        format_func=lambda x: "All Teachers" if x is None else teachers_by_id.get(x, str(x)),
    )

    headers, rows = build_timetable_grid(
        entries=entries,
        working_days=working_days,
        periods=ctx["periods"],
        subjects_by_id=subjects_by_id,
        teachers_by_id=teachers_by_id,
        rooms_by_id=rooms_by_id,
        classes_by_id=classes_by_id,
        filter_class_id=cls_id,
        filter_teacher_id=teach_id,
    )
    view_mode = st.radio("View Mode", ["Styled Grid", "Compact Table"], horizontal=True)
    if view_mode == "Styled Grid":
        render_html_timetable(headers, rows)
    else:
        st.dataframe(pd.DataFrame(rows, columns=headers), use_container_width=True)

    title = f"{selected_version['name']} (v{selected_version['version_number']})"
    dl1, dl2 = st.columns(2)
    dl1.download_button(
        "Download Excel (.xlsx)",
        data=export_timetable_excel(title, headers, rows),
        file_name=f"timetable_v{selected_version['version_number']}.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    )
    dl2.download_button(
        "Download PDF (.pdf)",
        data=export_timetable_pdf(title, headers, rows),
        file_name=f"timetable_v{selected_version['version_number']}.pdf",
        mime="application/pdf",
    )

    # Manual Timetable Editor (only on non-published versions for managers)
    if is_manager and selected_version["status"] != "published" and entries:
        with st.expander("Manual Timetable Editor"):
            entry_labels = {
                f"{e['day_of_week']} P{e['period_number']} | {classes_by_id.get(e['class_id'])} - {subjects_by_id.get(e['subject_id'])}": e
                for e in entries
            }
            sel_entry_lbl = st.selectbox("Select Entry to Edit", list(entry_labels.keys()))
            target_e = entry_labels[sel_entry_lbl]
            teaching_ps = [p["period_number"] for p in ctx["periods"] if not p.get("is_break")]
            if not teaching_ps:
                st.warning("No teaching (non-break) periods are configured.")
            else:
                with st.form("manual_edit_form"):
                    day_idx = working_days.index(target_e["day_of_week"]) if target_e["day_of_week"] in working_days else 0
                    new_day = st.selectbox("Day", working_days, index=day_idx)
                    p_idx = teaching_ps.index(target_e["period_number"]) if target_e["period_number"] in teaching_ps else 0
                    new_period = st.selectbox("Period", teaching_ps, index=p_idx)
                    t_keys = list(teachers_by_id.keys())
                    t_idx = t_keys.index(target_e["teacher_id"]) if target_e["teacher_id"] in t_keys else 0
                    new_teacher = st.selectbox(
                        "Teacher",
                        t_keys,
                        format_func=lambda x: teachers_by_id[x],
                        index=t_idx,
                    )
                    r_keys = list(rooms_by_id.keys())
                    r_idx = r_keys.index(target_e["classroom_id"]) if target_e["classroom_id"] in r_keys else 0
                    new_room = st.selectbox(
                        "Classroom",
                        r_keys,
                        format_func=lambda x: rooms_by_id[x],
                        index=r_idx,
                    )
                    if st.form_submit_button("Save Manual Edit"):
                        try:
                            tt_service.update_entry_manually(
                                entry_id=target_e["id"],
                                updates={
                                    "day_of_week": new_day,
                                    "period_number": int(new_period),
                                    "teacher_id": new_teacher,
                                    "classroom_id": new_room,
                                },
                                actor_id=auth.user_id,
                                actor_email=auth.email,
                                actor_role=auth.role,
                            )
                            st.success("Entry updated. Run Clash Detection to verify.")
                            st.rerun()
                        except Exception as exc:
                            st.error(str(exc))


def render_audit_logs(client, branch_id: str) -> None:
    st.subheader("Audit Logs")
    repo = AuditLogRepository(client)
    logs = repo.list(filters={"branch_id": branch_id}, order_by="created_at", ascending=False, limit=200)
    if logs:
        st.dataframe(pd.DataFrame(logs), use_container_width=True)
    else:
        st.info("No audit events recorded for this branch yet.")
