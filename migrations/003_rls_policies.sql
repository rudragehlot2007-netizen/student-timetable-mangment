-- ============================================================================
-- Migration 003: Supabase Row Level Security (RLS) & Branch Isolation Policies
-- ============================================================================

-- Helper functions in public schema reading current user's profile
CREATE OR REPLACE FUNCTION public.current_user_role()
RETURNS TEXT AS $$
    SELECT role FROM public.user_profiles WHERE id = auth.uid();
$$ LANGUAGE sql STABLE SECURITY DEFINER;

CREATE OR REPLACE FUNCTION public.current_user_school_id()
RETURNS UUID AS $$
    SELECT school_id FROM public.user_profiles WHERE id = auth.uid();
$$ LANGUAGE sql STABLE SECURITY DEFINER;

CREATE OR REPLACE FUNCTION public.current_user_branch_id()
RETURNS UUID AS $$
    SELECT branch_id FROM public.user_profiles WHERE id = auth.uid();
$$ LANGUAGE sql STABLE SECURITY DEFINER;

CREATE OR REPLACE FUNCTION public.is_super_admin()
RETURNS BOOLEAN AS $$
    SELECT COALESCE(public.current_user_role() = 'super_admin', FALSE);
$$ LANGUAGE sql STABLE SECURITY DEFINER;

CREATE OR REPLACE FUNCTION public.is_branch_manager()
RETURNS BOOLEAN AS $$
    SELECT COALESCE(public.current_user_role() IN ('super_admin', 'admin', 'principal'), FALSE);
$$ LANGUAGE sql STABLE SECURITY DEFINER;

-- Enable RLS on all tables
DO $$
DECLARE
    tbl TEXT;
BEGIN
    FOREACH tbl IN ARRAY ARRAY[
        'schools', 'branches', 'user_profiles', 'academic_sessions', 'teachers',
        'subjects', 'teacher_subjects', 'teacher_availability', 'classrooms',
        'classes', 'class_subject_requirements', 'periods', 'students',
        'parents', 'parent_students', 'timetable_versions', 'timetable_entries',
        'audit_logs'
    ]
    LOOP
        EXECUTE format('ALTER TABLE public.%I ENABLE ROW LEVEL SECURITY;', tbl);
    END LOOP;
END $$;

-- 1. Schools
DROP POLICY IF EXISTS schools_select_policy ON public.schools;
CREATE POLICY schools_select_policy ON public.schools
    FOR SELECT USING (
        public.is_super_admin() OR id = public.current_user_school_id()
    );

DROP POLICY IF EXISTS schools_write_policy ON public.schools;
CREATE POLICY schools_write_policy ON public.schools
    FOR ALL USING (public.is_super_admin())
    WITH CHECK (public.is_super_admin());

-- 2. Branches
DROP POLICY IF EXISTS branches_select_policy ON public.branches;
CREATE POLICY branches_select_policy ON public.branches
    FOR SELECT USING (
        public.is_super_admin()
        OR (public.current_user_role() = 'admin' AND school_id = public.current_user_school_id())
        OR id = public.current_user_branch_id()
    );

DROP POLICY IF EXISTS branches_write_policy ON public.branches;
CREATE POLICY branches_write_policy ON public.branches
    FOR ALL USING (
        public.is_super_admin()
        OR (public.current_user_role() = 'admin' AND school_id = public.current_user_school_id())
    )
    WITH CHECK (
        public.is_super_admin()
        OR (public.current_user_role() = 'admin' AND school_id = public.current_user_school_id())
    );

-- 3. User Profiles
DROP POLICY IF EXISTS user_profiles_select_policy ON public.user_profiles;
CREATE POLICY user_profiles_select_policy ON public.user_profiles
    FOR SELECT USING (
        id = auth.uid()
        OR public.is_super_admin()
        OR (public.current_user_role() = 'admin' AND school_id = public.current_user_school_id())
        OR (public.is_branch_manager() AND branch_id = public.current_user_branch_id())
    );

DROP POLICY IF EXISTS user_profiles_write_policy ON public.user_profiles;
CREATE POLICY user_profiles_write_policy ON public.user_profiles
    FOR ALL USING (
        public.is_super_admin()
        OR (public.current_user_role() = 'admin' AND school_id = public.current_user_school_id())
        OR (public.is_branch_manager() AND branch_id = public.current_user_branch_id())
    )
    WITH CHECK (
        public.is_super_admin()
        OR (public.current_user_role() = 'admin' AND school_id = public.current_user_school_id())
        OR (public.is_branch_manager() AND branch_id = public.current_user_branch_id())
    );

-- 4. Branch-scoped operational tables (read for branch/school members, write for managers)
DO $$
DECLARE
    tbl TEXT;
BEGIN
    FOREACH tbl IN ARRAY ARRAY[
        'academic_sessions', 'teachers', 'subjects', 'teacher_subjects',
        'classrooms', 'classes', 'class_subject_requirements', 'periods',
        'students', 'parents', 'parent_students'
    ]
    LOOP
        EXECUTE format('DROP POLICY IF EXISTS %s_select_policy ON public.%I;', tbl, tbl);
        EXECUTE format(
            'CREATE POLICY %s_select_policy ON public.%I FOR SELECT USING (
                public.is_super_admin()
                OR (public.current_user_role() = ''admin'' AND school_id = public.current_user_school_id())
                OR branch_id = public.current_user_branch_id()
            );',
            tbl, tbl
        );

        EXECUTE format('DROP POLICY IF EXISTS %s_write_policy ON public.%I;', tbl, tbl);
        EXECUTE format(
            'CREATE POLICY %s_write_policy ON public.%I FOR ALL USING (
                public.is_super_admin()
                OR (public.current_user_role() = ''admin'' AND school_id = public.current_user_school_id())
                OR (public.is_branch_manager() AND branch_id = public.current_user_branch_id())
            ) WITH CHECK (
                public.is_super_admin()
                OR (public.current_user_role() = ''admin'' AND school_id = public.current_user_school_id())
                OR (public.is_branch_manager() AND branch_id = public.current_user_branch_id())
            );',
            tbl, tbl
        );
    END LOOP;
END $$;

-- 5. Teacher Availability (teachers can also update their own availability)
DROP POLICY IF EXISTS teacher_availability_select_policy ON public.teacher_availability;
CREATE POLICY teacher_availability_select_policy ON public.teacher_availability
    FOR SELECT USING (
        public.is_super_admin()
        OR (public.current_user_role() = 'admin' AND school_id = public.current_user_school_id())
        OR branch_id = public.current_user_branch_id()
    );

DROP POLICY IF EXISTS teacher_availability_write_policy ON public.teacher_availability;
CREATE POLICY teacher_availability_write_policy ON public.teacher_availability
    FOR ALL USING (
        public.is_super_admin()
        OR (public.current_user_role() = 'admin' AND school_id = public.current_user_school_id())
        OR (public.is_branch_manager() AND branch_id = public.current_user_branch_id())
        OR EXISTS (
            SELECT 1 FROM public.teachers t
            WHERE t.id = teacher_availability.teacher_id AND t.user_id = auth.uid()
        )
    )
    WITH CHECK (
        public.is_super_admin()
        OR (public.current_user_role() = 'admin' AND school_id = public.current_user_school_id())
        OR (public.is_branch_manager() AND branch_id = public.current_user_branch_id())
        OR EXISTS (
            SELECT 1 FROM public.teachers t
            WHERE t.id = teacher_availability.teacher_id AND t.user_id = auth.uid()
        )
    );

-- 6. Timetable Versions (managers see all in branch/school; teachers/students/parents see published only)
DROP POLICY IF EXISTS tt_versions_select_policy ON public.timetable_versions;
CREATE POLICY tt_versions_select_policy ON public.timetable_versions
    FOR SELECT USING (
        public.is_super_admin()
        OR (public.current_user_role() = 'admin' AND school_id = public.current_user_school_id())
        OR (public.is_branch_manager() AND branch_id = public.current_user_branch_id())
        OR (branch_id = public.current_user_branch_id() AND status = 'published')
    );

DROP POLICY IF EXISTS tt_versions_write_policy ON public.timetable_versions;
CREATE POLICY tt_versions_write_policy ON public.timetable_versions
    FOR ALL USING (
        public.is_super_admin()
        OR (public.current_user_role() = 'admin' AND school_id = public.current_user_school_id())
        OR (public.is_branch_manager() AND branch_id = public.current_user_branch_id())
    )
    WITH CHECK (
        public.is_super_admin()
        OR (public.current_user_role() = 'admin' AND school_id = public.current_user_school_id())
        OR (public.is_branch_manager() AND branch_id = public.current_user_branch_id())
    );

-- 7. Timetable Entries
DROP POLICY IF EXISTS tt_entries_select_policy ON public.timetable_entries;
CREATE POLICY tt_entries_select_policy ON public.timetable_entries
    FOR SELECT USING (
        public.is_super_admin()
        OR (public.current_user_role() = 'admin' AND school_id = public.current_user_school_id())
        OR (public.is_branch_manager() AND branch_id = public.current_user_branch_id())
        OR (
            branch_id = public.current_user_branch_id()
            AND EXISTS (
                SELECT 1 FROM public.timetable_versions v
                WHERE v.id = timetable_entries.version_id AND v.status = 'published'
            )
        )
    );

DROP POLICY IF EXISTS tt_entries_write_policy ON public.timetable_entries;
CREATE POLICY tt_entries_write_policy ON public.timetable_entries
    FOR ALL USING (
        public.is_super_admin()
        OR (public.current_user_role() = 'admin' AND school_id = public.current_user_school_id())
        OR (public.is_branch_manager() AND branch_id = public.current_user_branch_id())
    )
    WITH CHECK (
        public.is_super_admin()
        OR (public.current_user_role() = 'admin' AND school_id = public.current_user_school_id())
        OR (public.is_branch_manager() AND branch_id = public.current_user_branch_id())
    );

-- 8. Audit Logs (insert by any authenticated user; select by managers)
DROP POLICY IF EXISTS audit_logs_select_policy ON public.audit_logs;
CREATE POLICY audit_logs_select_policy ON public.audit_logs
    FOR SELECT USING (
        public.is_super_admin()
        OR (public.current_user_role() = 'admin' AND school_id = public.current_user_school_id())
        OR (public.is_branch_manager() AND branch_id = public.current_user_branch_id())
    );

DROP POLICY IF EXISTS audit_logs_insert_policy ON public.audit_logs;
CREATE POLICY audit_logs_insert_policy ON public.audit_logs
    FOR INSERT WITH CHECK (auth.uid() IS NOT NULL);
