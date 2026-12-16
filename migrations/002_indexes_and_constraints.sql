-- ============================================================================
-- Migration 002: Performance Indexes for Multi-Branch & 100+ Teacher Scale
-- ============================================================================

CREATE INDEX IF NOT EXISTS idx_branches_school_id ON public.branches(school_id);
CREATE INDEX IF NOT EXISTS idx_user_profiles_school_branch ON public.user_profiles(school_id, branch_id);
CREATE INDEX IF NOT EXISTS idx_user_profiles_role ON public.user_profiles(role);

CREATE INDEX IF NOT EXISTS idx_academic_sessions_branch ON public.academic_sessions(branch_id, is_current);
CREATE INDEX IF NOT EXISTS idx_teachers_branch_active ON public.teachers(branch_id, is_active);
CREATE INDEX IF NOT EXISTS idx_subjects_branch ON public.subjects(branch_id);
CREATE INDEX IF NOT EXISTS idx_teacher_subjects_branch_teacher ON public.teacher_subjects(branch_id, teacher_id);
CREATE INDEX IF NOT EXISTS idx_teacher_subjects_subject ON public.teacher_subjects(subject_id);
CREATE INDEX IF NOT EXISTS idx_teacher_availability_teacher_day ON public.teacher_availability(teacher_id, day_of_week, period_number);

CREATE INDEX IF NOT EXISTS idx_classrooms_branch_type ON public.classrooms(branch_id, room_type, is_active);
CREATE INDEX IF NOT EXISTS idx_classes_branch_session ON public.classes(branch_id, academic_session_id);
CREATE INDEX IF NOT EXISTS idx_class_subject_req_class ON public.class_subject_requirements(class_id, academic_session_id);
CREATE INDEX IF NOT EXISTS idx_periods_branch ON public.periods(branch_id, period_number);

CREATE INDEX IF NOT EXISTS idx_students_branch_class ON public.students(branch_id, class_id);
CREATE INDEX IF NOT EXISTS idx_parents_branch ON public.parents(branch_id);
CREATE INDEX IF NOT EXISTS idx_parent_students_parent ON public.parent_students(parent_id);
CREATE INDEX IF NOT EXISTS idx_parent_students_student ON public.parent_students(student_id);

CREATE INDEX IF NOT EXISTS idx_tt_versions_branch_status ON public.timetable_versions(branch_id, academic_session_id, status);
CREATE INDEX IF NOT EXISTS idx_tt_entries_version_slot ON public.timetable_entries(version_id, day_of_week, period_number);
CREATE INDEX IF NOT EXISTS idx_tt_entries_teacher_slot ON public.timetable_entries(version_id, teacher_id, day_of_week, period_number);
CREATE INDEX IF NOT EXISTS idx_tt_entries_class_slot ON public.timetable_entries(version_id, class_id, day_of_week, period_number);
CREATE INDEX IF NOT EXISTS idx_tt_entries_room_slot ON public.timetable_entries(version_id, classroom_id, day_of_week, period_number);

CREATE INDEX IF NOT EXISTS idx_audit_logs_branch_created ON public.audit_logs(branch_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_audit_logs_entity ON public.audit_logs(entity_type, entity_id);
