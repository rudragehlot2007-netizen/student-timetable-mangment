"""Streamlit CRUD views for multi-school, multi-branch academic setup."""

from datetime import date, time
import pandas as pd
import streamlit as st

from app.core.security import UserRole
from app.models.domain import (
    AcademicSessionCreate,
    BranchCreate,
    ClassSectionCreate,
    ClassSubjectRequirementCreate,
    ClassroomCreate,
    ParentCreate,
    ParentStudentCreate,
    PeriodCreate,
    SchoolCreate,
    StudentCreate,
    SubjectCreate,
    TeacherAvailabilityCreate,
    TeacherCreate,
    TeacherSubjectCreate,
)
from app.repositories.entities import (
    AcademicSessionRepository,
    BranchRepository,
    ClassSectionRepository,
    ClassSubjectRequirementRepository,
    ClassroomRepository,
    ParentRepository,
    ParentStudentRepository,
    PeriodRepository,
    SchoolRepository,
    StudentRepository,
    SubjectRepository,
    TeacherAvailabilityRepository,
    TeacherRepository,
    TeacherSubjectRepository,
)
from app.services.audit_service import AuditService
from app.services.auth_service import AuthSession, AuthService


def render_schools_branches(client, auth: AuthSession) -> None:
    st.subheader("Schools & Branches")
    school_repo = SchoolRepository(client)
    branch_repo = BranchRepository(client)
    audit = AuditService(client)

    tab1, tab2 = st.tabs(["Schools", "Branches"])
    with tab1:
        schools = school_repo.list(order_by="name")
        if schools:
            st.dataframe(pd.DataFrame(schools), use_container_width=True)
        if auth.role == UserRole.SUPER_ADMIN:
            with st.form("create_school_form"):
                name = st.text_input("School Name")
                code = st.text_input("School Code (e.g. SCH01)")
                email = st.text_input("Email (optional)")
                phone = st.text_input("Phone (optional)")
                address = st.text_area("Address (optional)")
                if st.form_submit_button("Create School"):
                    try:
                        payload = SchoolCreate(
                            name=name,
                            code=code,
                            email=email or None,
                            phone=phone or None,
                            address=address or None,
                        )
                        rec = school_repo.create(payload)
                        audit.log(
                            action="school.create",
                            entity_type="school",
                            entity_id=rec["id"],
                            school_id=rec["id"],
                            user_id=auth.user_id,
                            user_email=auth.email,
                            user_role=auth.role.value,
                            new_data=rec,
                        )
                        st.success(f"School '{rec['name']}' created.")
                        st.rerun()
                    except Exception as exc:
                        st.error(str(exc))

    with tab2:
        schools = school_repo.list(order_by="name")
        branches = branch_repo.list(order_by="name")
        if branches:
            st.dataframe(pd.DataFrame(branches), use_container_width=True)
        if auth.role in {UserRole.SUPER_ADMIN, UserRole.ADMIN} and schools:
            school_map = {f"{s['name']} ({s['code']})": s["id"] for s in schools}
            with st.form("create_branch_form"):
                s_label = st.selectbox("School", list(school_map.keys()))
                b_name = st.text_input("Branch Name")
                b_code = st.text_input("Branch Code (e.g. MAIN)")
                days = st.multiselect(
                    "Working Days",
                    ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"],
                    default=["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"],
                )
                tz = st.text_input("Timezone", value="UTC")
                if st.form_submit_button("Create Branch"):
                    try:
                        if not days:
                            raise ValueError("Select at least one working day.")
                        payload = BranchCreate(
                            school_id=school_map[s_label],
                            name=b_name,
                            code=b_code,
                            working_days=days,
                            timezone=tz,
                        )
                        rec = branch_repo.create(payload)
                        audit.log(
                            action="branch.create",
                            entity_type="branch",
                            entity_id=rec["id"],
                            school_id=rec["school_id"],
                            branch_id=rec["id"],
                            user_id=auth.user_id,
                            user_email=auth.email,
                            user_role=auth.role.value,
                            new_data=rec,
                        )
                        st.success(f"Branch '{rec['name']}' created.")
                        st.rerun()
                    except Exception as exc:
                        st.error(str(exc))


def render_academic_sessions(client, auth: AuthSession, school_id: str, branch_id: str) -> None:
    st.subheader("Academic Sessions")
    repo = AcademicSessionRepository(client)
    sessions = repo.list(filters={"branch_id": branch_id}, order_by="start_date", ascending=False)
    if sessions:
        st.dataframe(pd.DataFrame(sessions), use_container_width=True)

    with st.form("create_session_form"):
        name = st.text_input("Session Name (e.g. 2026-2027)")
        c1, c2 = st.columns(2)
        start_d = c1.date_input("Start Date", value=date.today())
        end_d = c2.date_input("End Date", value=date(date.today().year + 1, 3, 31))
        is_current = st.checkbox("Set as Current Session", value=True)
        if st.form_submit_button("Add Academic Session"):
            try:
                if is_current:
                    for existing_s in sessions:
                        if existing_s.get("is_current"):
                            repo.update(existing_s["id"], {"is_current": False})
                rec = repo.create(
                    AcademicSessionCreate(
                        school_id=school_id,
                        branch_id=branch_id,
                        name=name,
                        start_date=start_d,
                        end_date=end_d,
                        is_current=is_current,
                    )
                )
                st.success(f"Session '{rec['name']}' created.")
                st.rerun()
            except Exception as exc:
                st.error(str(exc))


def render_teachers_management(client, auth: AuthSession, school_id: str, branch_id: str) -> None:
    st.subheader("Teachers, Qualifications & Availability")
    t_repo = TeacherRepository(client)
    s_repo = SubjectRepository(client)
    ts_repo = TeacherSubjectRepository(client)
    avail_repo = TeacherAvailabilityRepository(client)
    b_repo = BranchRepository(client)

    branch = b_repo.get_by_id(branch_id)
    working_days = branch.get("working_days", ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"])
    teachers = t_repo.list(filters={"branch_id": branch_id}, order_by="full_name")
    subjects = s_repo.list(filters={"branch_id": branch_id}, order_by="name")

    tab1, tab2, tab3 = st.tabs(["Teachers", "Subject Qualifications", "Availability & Preferred Slots"])
    with tab1:
        if teachers:
            st.dataframe(pd.DataFrame(teachers), use_container_width=True)
        with st.form("create_teacher_form"):
            c1, c2 = st.columns(2)
            emp_code = c1.text_input("Employee Code")
            full_name = c2.text_input("Full Name")
            email = c1.text_input("Email")
            phone = c2.text_input("Phone (optional)")
            c3, c4, c5 = st.columns(3)
            max_day = c3.number_input("Max Periods / Day", 1, 12, 6)
            max_week = c4.number_input("Max Periods / Week", 1, 60, 30)
            max_consec = c5.number_input("Max Consecutive Periods", 1, 8, 3)
            if st.form_submit_button("Add Teacher"):
                try:
                    rec = t_repo.create(
                        TeacherCreate(
                            school_id=school_id,
                            branch_id=branch_id,
                            employee_code=emp_code,
                            full_name=full_name,
                            email=email,
                            phone=phone or None,
                            max_periods_per_day=int(max_day),
                            max_periods_per_week=int(max_week),
                            max_consecutive_periods=int(max_consec),
                        )
                    )
                    st.success(f"Teacher '{rec['full_name']}' added.")
                    st.rerun()
                except Exception as exc:
                    st.error(str(exc))

    with tab2:
        qual_rows = ts_repo.list(filters={"branch_id": branch_id})
        if qual_rows:
            st.dataframe(pd.DataFrame(qual_rows), use_container_width=True)
        if teachers and subjects:
            t_map = {f"{t['full_name']} ({t['employee_code']})": t["id"] for t in teachers}
            s_map = {f"{s['name']} ({s['code']})": s["id"] for s in subjects}
            with st.form("assign_qual_form"):
                t_sel = st.selectbox("Teacher", list(t_map.keys()))
                s_sel = st.selectbox("Qualified Subject", list(s_map.keys()))
                prof = st.slider("Proficiency Level", 1, 5, 4)
                if st.form_submit_button("Assign Qualification"):
                    try:
                        ts_repo.create(
                            TeacherSubjectCreate(
                                school_id=school_id,
                                branch_id=branch_id,
                                teacher_id=t_map[t_sel],
                                subject_id=s_map[s_sel],
                                proficiency_level=prof,
                            )
                        )
                        st.success("Qualification saved.")
                        st.rerun()
                    except Exception as exc:
                        st.error(str(exc))

    with tab3:
        avail_rows = avail_repo.list(filters={"branch_id": branch_id})
        if avail_rows:
            st.dataframe(pd.DataFrame(avail_rows), use_container_width=True)
        if teachers:
            t_map = {f"{t['full_name']} ({t['employee_code']})": t["id"] for t in teachers}
            with st.form("avail_form"):
                t_sel = st.selectbox("Teacher", list(t_map.keys()), key="avail_teacher")
                day = st.selectbox("Day", working_days)
                period_num = st.number_input("Period Number", 1, 16, 1)
                c1, c2 = st.columns(2)
                is_avail = c1.checkbox("Is Available", value=True)
                is_pref = c2.checkbox("Is Preferred Period", value=False)
                if st.form_submit_button("Save Availability Slot"):
                    try:
                        avail_repo.upsert_slot(
                            TeacherAvailabilityCreate(
                                school_id=school_id,
                                branch_id=branch_id,
                                teacher_id=t_map[t_sel],
                                day_of_week=day,
                                period_number=int(period_num),
                                is_available=is_avail,
                                is_preferred=is_pref,
                            )
                        )
                        st.success("Availability updated.")
                        st.rerun()
                    except Exception as exc:
                        st.error(str(exc))


def render_academics_crud(
    client, auth: AuthSession, school_id: str, branch_id: str, session_id: str
) -> None:
    st.subheader("Subjects, Classrooms, Periods & Classes")
    s_repo = SubjectRepository(client)
    r_repo = ClassroomRepository(client)
    p_repo = PeriodRepository(client)
    c_repo = ClassSectionRepository(client)
    req_repo = ClassSubjectRequirementRepository(client)
    t_repo = TeacherRepository(client)

    t1, t2, t3, t4, t5 = st.tabs(
        ["Subjects", "Classrooms", "Periods & Breaks", "Classes & Sections", "Weekly Subject Requirements"]
    )

    with t1:
        rows = s_repo.list(filters={"branch_id": branch_id}, order_by="name")
        if rows:
            st.dataframe(pd.DataFrame(rows), use_container_width=True)
        with st.form("subj_form"):
            c1, c2 = st.columns(2)
            name = c1.text_input("Subject Name")
            code = c2.text_input("Subject Code")
            stype = c1.selectbox("Type", ["theory", "practical", "lab", "elective"])
            req_lab = c2.checkbox("Requires Lab")
            room_type = st.selectbox(
                "Default Room Type", ["regular", "lab", "computer_lab", "science_lab", "auditorium", "sports"]
            )
            if st.form_submit_button("Add Subject"):
                try:
                    s_repo.create(
                        SubjectCreate(
                            school_id=school_id,
                            branch_id=branch_id,
                            name=name,
                            code=code,
                            subject_type=stype,
                            requires_lab=req_lab,
                            default_room_type=room_type,
                        )
                    )
                    st.success("Subject added.")
                    st.rerun()
                except Exception as exc:
                    st.error(str(exc))

    with t2:
        rows = r_repo.list(filters={"branch_id": branch_id}, order_by="name")
        if rows:
            st.dataframe(pd.DataFrame(rows), use_container_width=True)
        with st.form("room_form"):
            c1, c2, c3 = st.columns(3)
            name = c1.text_input("Room Name")
            code = c2.text_input("Room Code")
            cap = c3.number_input("Capacity", 1, 1000, 40)
            rtype = st.selectbox(
                "Room Type", ["regular", "lab", "computer_lab", "science_lab", "auditorium", "sports"]
            )
            if st.form_submit_button("Add Classroom"):
                try:
                    r_repo.create(
                        ClassroomCreate(
                            school_id=school_id,
                            branch_id=branch_id,
                            name=name,
                            code=code,
                            room_type=rtype,
                            capacity=int(cap),
                        )
                    )
                    st.success("Classroom added.")
                    st.rerun()
                except Exception as exc:
                    st.error(str(exc))

    with t3:
        rows = p_repo.list(filters={"branch_id": branch_id}, order_by="period_number")
        if rows:
            st.dataframe(pd.DataFrame(rows), use_container_width=True)
        with st.form("period_form"):
            c1, c2 = st.columns(2)
            p_num = c1.number_input("Period Number", 1, 16, 1)
            label = c2.text_input("Label (e.g. Period 1 or Lunch Break)")
            start_t = c1.time_input("Start Time", value=time(8, 0))
            end_t = c2.time_input("End Time", value=time(8, 45))
            is_brk = c1.checkbox("Is Break")
            brk_type = c2.selectbox("Break Type", [None, "short_break", "lunch", "assembly"])
            if st.form_submit_button("Add Period / Break"):
                try:
                    p_repo.create(
                        PeriodCreate(
                            school_id=school_id,
                            branch_id=branch_id,
                            period_number=int(p_num),
                            label=label,
                            start_time=start_t,
                            end_time=end_t,
                            is_break=is_brk,
                            break_type=brk_type if is_brk else None,
                        )
                    )
                    st.success("Period saved.")
                    st.rerun()
                except Exception as exc:
                    st.error(str(exc))

    with t4:
        rows = c_repo.list(filters={"branch_id": branch_id, "academic_session_id": session_id}, order_by="name")
        if rows:
            st.dataframe(pd.DataFrame(rows), use_container_width=True)
        rooms = r_repo.list(filters={"branch_id": branch_id})
        room_map = {"None": None} | {f"{r['name']} ({r['capacity']})": r["id"] for r in rooms}
        with st.form("class_form"):
            c1, c2, c3 = st.columns(3)
            grade = c1.text_input("Grade Level (e.g. 10)")
            section = c2.text_input("Section (e.g. A)")
            name = c3.text_input("Display Name (e.g. Grade 10-A)")
            strength = c1.number_input("Student Strength", 1, 500, 35)
            home_room = c2.selectbox("Home Classroom", list(room_map.keys()))
            if st.form_submit_button("Add Class"):
                try:
                    c_repo.create(
                        ClassSectionCreate(
                            school_id=school_id,
                            branch_id=branch_id,
                            academic_session_id=session_id,
                            grade_level=grade,
                            section=section,
                            name=name,
                            student_strength=int(strength),
                            home_room_id=room_map[home_room],
                        )
                    )
                    st.success("Class added.")
                    st.rerun()
                except Exception as exc:
                    st.error(str(exc))

    with t5:
        reqs = req_repo.list(filters={"branch_id": branch_id, "academic_session_id": session_id})
        if reqs:
            st.dataframe(pd.DataFrame(reqs), use_container_width=True)
        classes = c_repo.list(filters={"branch_id": branch_id, "academic_session_id": session_id})
        subjects = s_repo.list(filters={"branch_id": branch_id})
        teachers = t_repo.list(filters={"branch_id": branch_id})
        if classes and subjects:
            c_map = {f"{c['name']} ({c['grade_level']}-{c['section']})": c["id"] for c in classes}
            s_map = {f"{s['name']} ({s['code']})": s["id"] for s in subjects}
            t_map = {"Any Qualified": None} | {f"{t['full_name']} ({t['employee_code']})": t["id"] for t in teachers}
            with st.form("req_form"):
                c1, c2 = st.columns(2)
                c_sel = c1.selectbox("Class", list(c_map.keys()))
                s_sel = c2.selectbox("Subject", list(s_map.keys()))
                per_week = c1.number_input("Periods / Week", 1, 20, 5)
                pref_t = c2.selectbox("Preferred Teacher", list(t_map.keys()))
                req_consec = c1.checkbox("Requires Consecutive Periods (Practical/Lab)")
                consec_len = c2.number_input("Consecutive Block Length", 1, 4, 2)
                if st.form_submit_button("Save Subject Requirement"):
                    try:
                        req_repo.create(
                            ClassSubjectRequirementCreate(
                                school_id=school_id,
                                branch_id=branch_id,
                                academic_session_id=session_id,
                                class_id=c_map[c_sel],
                                subject_id=s_map[s_sel],
                                periods_per_week=int(per_week),
                                requires_consecutive=req_consec,
                                consecutive_length=int(consec_len),
                                preferred_teacher_id=t_map[pref_t],
                            )
                        )
                        st.success("Requirement saved.")
                        st.rerun()
                    except Exception as exc:
                        st.error(str(exc))


def render_students_parents(
    client, auth: AuthSession, school_id: str, branch_id: str, session_id: str
) -> None:
    st.subheader("Students, Parents & User Accounts")
    st_repo = StudentRepository(client)
    pa_repo = ParentRepository(client)
    ps_repo = ParentStudentRepository(client)
    c_repo = ClassSectionRepository(client)
    classes = c_repo.list(filters={"branch_id": branch_id, "academic_session_id": session_id})
    c_map = {"Unassigned": None} | {f"{c['name']} ({c['grade_level']}-{c['section']})": c["id"] for c in classes}

    t1, t2, t3, t4 = st.tabs(["Students", "Parents", "Link Parent & Student", "Provision User Login"])
    with t1:
        rows = st_repo.list(filters={"branch_id": branch_id}, order_by="full_name")
        if rows:
            st.dataframe(pd.DataFrame(rows), use_container_width=True)
        with st.form("student_form"):
            c1, c2 = st.columns(2)
            adm = c1.text_input("Admission Number")
            name = c2.text_input("Full Name")
            email = c1.text_input("Email (optional)")
            cls = c2.selectbox("Class", list(c_map.keys()))
            if st.form_submit_button("Add Student"):
                try:
                    st_repo.create(
                        StudentCreate(
                            school_id=school_id,
                            branch_id=branch_id,
                            class_id=c_map[cls],
                            admission_number=adm,
                            full_name=name,
                            email=email or None,
                        )
                    )
                    st.success("Student added.")
                    st.rerun()
                except Exception as exc:
                    st.error(str(exc))

    with t2:
        rows = pa_repo.list(filters={"branch_id": branch_id}, order_by="full_name")
        if rows:
            st.dataframe(pd.DataFrame(rows), use_container_width=True)
        with st.form("parent_form"):
            c1, c2 = st.columns(2)
            name = c1.text_input("Parent Name")
            email = c2.text_input("Email")
            phone = c1.text_input("Phone")
            rel = c2.text_input("Relationship", value="guardian")
            if st.form_submit_button("Add Parent"):
                try:
                    pa_repo.create(
                        ParentCreate(
                            school_id=school_id,
                            branch_id=branch_id,
                            full_name=name,
                            email=email,
                            phone=phone or None,
                            relationship=rel,
                        )
                    )
                    st.success("Parent added.")
                    st.rerun()
                except Exception as exc:
                    st.error(str(exc))

    with t3:
        all_parents = pa_repo.list(filters={"branch_id": branch_id}, order_by="full_name")
        all_students = st_repo.list(filters={"branch_id": branch_id}, order_by="full_name")
        links = ps_repo.list(filters={"branch_id": branch_id})
        if links:
            st.dataframe(pd.DataFrame(links), use_container_width=True)
        if all_parents and all_students:
            p_map = {f"{p['full_name']} ({p['email']})": p["id"] for p in all_parents}
            st_map = {f"{s['full_name']} ({s['admission_number']})": s["id"] for s in all_students}
            with st.form("link_parent_student_form"):
                p_sel = st.selectbox("Parent", list(p_map.keys()))
                s_sel = st.selectbox("Student", list(st_map.keys()))
                is_primary = st.checkbox("Primary Contact", value=True)
                if st.form_submit_button("Link Parent & Student"):
                    try:
                        ps_repo.create(
                            ParentStudentCreate(
                                school_id=school_id,
                                branch_id=branch_id,
                                parent_id=p_map[p_sel],
                                student_id=st_map[s_sel],
                                is_primary_contact=is_primary,
                            )
                        )
                        st.success("Parent linked to student.")
                        st.rerun()
                    except Exception as exc:
                        st.error(str(exc))
        else:
            st.info("Add at least one parent and one student first.")

    with t4:
        with st.form("provision_user_form"):
            u_name = st.text_input("Full Name")
            u_email = st.text_input("Login Email")
            u_pass = st.text_input("Initial Password", type="password")
            allowed_roles = [
                r.value
                for r in UserRole
                if (
                    auth.role == UserRole.SUPER_ADMIN
                    or (auth.role == UserRole.ADMIN and r != UserRole.SUPER_ADMIN)
                    or (auth.role == UserRole.PRINCIPAL and r not in {UserRole.SUPER_ADMIN, UserRole.ADMIN})
                )
            ]
            u_role = st.selectbox("Role", allowed_roles)
            if st.form_submit_button("Create User Account"):
                try:
                    AuthService().create_user_with_role(
                        actor_role=auth.role,
                        email=u_email,
                        password=u_pass,
                        full_name=u_name,
                        role=UserRole(u_role),
                        school_id=school_id,
                        branch_id=branch_id,
                    )
                    st.success(f"User '{u_email}' provisioned with role '{u_role}'.")
                except Exception as exc:
                    st.error(str(exc))
