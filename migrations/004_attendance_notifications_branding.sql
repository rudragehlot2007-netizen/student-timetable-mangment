-- ============================================================================
-- Migration 004: Attendance, Notifications, and Custom School Branding
-- ============================================================================

-- 1. School Branding
CREATE TABLE IF NOT EXISTS public.school_branding (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    school_id UUID NOT NULL UNIQUE REFERENCES public.schools(id) ON DELETE CASCADE,
    primary_color TEXT NOT NULL DEFAULT '#1E3A8A',
    accent_color TEXT NOT NULL DEFAULT '#3B82F6',
    logo_url TEXT,
    tagline TEXT DEFAULT 'Smart Academic Scheduling',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 2. Attendance Records
CREATE TABLE IF NOT EXISTS public.attendance_records (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    school_id UUID NOT NULL REFERENCES public.schools(id) ON DELETE CASCADE,
    branch_id UUID NOT NULL REFERENCES public.branches(id) ON DELETE CASCADE,
    class_id UUID NOT NULL REFERENCES public.classes(id) ON DELETE CASCADE,
    student_id UUID NOT NULL REFERENCES public.students(id) ON DELETE CASCADE,
    timetable_entry_id UUID REFERENCES public.timetable_entries(id) ON DELETE SET NULL,
    attendance_date DATE NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('present', 'absent', 'late', 'excused')),
    marked_by UUID REFERENCES public.user_profiles(id) ON DELETE SET NULL,
    remarks TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (student_id, attendance_date, timetable_entry_id)
);

-- 3. Notifications
CREATE TABLE IF NOT EXISTS public.notifications (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    school_id UUID NOT NULL REFERENCES public.schools(id) ON DELETE CASCADE,
    branch_id UUID REFERENCES public.branches(id) ON DELETE CASCADE,
    recipient_user_id UUID REFERENCES public.user_profiles(id) ON DELETE CASCADE,
    recipient_role TEXT CHECK (recipient_role IS NULL OR recipient_role IN ('super_admin', 'admin', 'principal', 'teacher', 'student', 'parent')),
    title TEXT NOT NULL,
    message TEXT NOT NULL,
    category TEXT NOT NULL DEFAULT 'system' CHECK (category IN ('timetable', 'attendance', 'system', 'alert')),
    is_read BOOLEAN NOT NULL DEFAULT FALSE,
    created_by UUID REFERENCES public.user_profiles(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Indexes
CREATE UNIQUE INDEX IF NOT EXISTS uq_attendance_daily_student
    ON public.attendance_records(student_id, attendance_date)
    WHERE timetable_entry_id IS NULL;
CREATE INDEX IF NOT EXISTS idx_attendance_branch_date ON public.attendance_records(branch_id, attendance_date DESC);
CREATE INDEX IF NOT EXISTS idx_attendance_student ON public.attendance_records(student_id, attendance_date DESC);
CREATE INDEX IF NOT EXISTS idx_notifications_branch_role ON public.notifications(branch_id, recipient_role, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_notifications_user ON public.notifications(recipient_user_id, is_read);

-- Triggers
DROP TRIGGER IF EXISTS trg_school_branding_updated_at ON public.school_branding;
CREATE TRIGGER trg_school_branding_updated_at
    BEFORE UPDATE ON public.school_branding
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

DROP TRIGGER IF EXISTS trg_attendance_records_updated_at ON public.attendance_records;
CREATE TRIGGER trg_attendance_records_updated_at
    BEFORE UPDATE ON public.attendance_records
    FOR EACH ROW EXECUTE FUNCTION public.set_updated_at();

-- Enable RLS
ALTER TABLE public.school_branding ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.attendance_records ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.notifications ENABLE ROW LEVEL SECURITY;

-- Policies: school_branding
DROP POLICY IF EXISTS school_branding_select ON public.school_branding;
CREATE POLICY school_branding_select ON public.school_branding
    FOR SELECT USING (public.is_super_admin() OR school_id = public.current_user_school_id());

DROP POLICY IF EXISTS school_branding_write ON public.school_branding;
CREATE POLICY school_branding_write ON public.school_branding
    FOR ALL USING (
        public.is_super_admin()
        OR (public.current_user_role() IN ('admin', 'principal') AND school_id = public.current_user_school_id())
    )
    WITH CHECK (
        public.is_super_admin()
        OR (public.current_user_role() IN ('admin', 'principal') AND school_id = public.current_user_school_id())
    );

-- Policies: attendance_records
DROP POLICY IF EXISTS attendance_select ON public.attendance_records;
CREATE POLICY attendance_select ON public.attendance_records
    FOR SELECT USING (
        public.is_super_admin()
        OR (public.current_user_role() = 'admin' AND school_id = public.current_user_school_id())
        OR (public.is_branch_manager() AND branch_id = public.current_user_branch_id())
        OR (public.current_user_role() = 'teacher' AND branch_id = public.current_user_branch_id())
        OR EXISTS (SELECT 1 FROM public.students s WHERE s.id = attendance_records.student_id AND s.user_id = auth.uid())
        OR EXISTS (
            SELECT 1 FROM public.parent_students ps
            JOIN public.parents p ON p.id = ps.parent_id
            WHERE ps.student_id = attendance_records.student_id AND p.user_id = auth.uid()
        )
    );

DROP POLICY IF EXISTS attendance_write ON public.attendance_records;
CREATE POLICY attendance_write ON public.attendance_records
    FOR ALL USING (
        public.is_super_admin()
        OR (public.current_user_role() = 'admin' AND school_id = public.current_user_school_id())
        OR (public.current_user_role() IN ('principal', 'teacher') AND branch_id = public.current_user_branch_id())
    )
    WITH CHECK (
        public.is_super_admin()
        OR (public.current_user_role() = 'admin' AND school_id = public.current_user_school_id())
        OR (public.current_user_role() IN ('principal', 'teacher') AND branch_id = public.current_user_branch_id())
    );

-- Policies: notifications
DROP POLICY IF EXISTS notifications_select ON public.notifications;
CREATE POLICY notifications_select ON public.notifications
    FOR SELECT USING (
        public.is_super_admin()
        OR (public.current_user_role() = 'admin' AND school_id = public.current_user_school_id())
        OR recipient_user_id = auth.uid()
        OR (
            branch_id = public.current_user_branch_id()
            AND (recipient_role IS NULL OR recipient_role = public.current_user_role())
        )
    );

DROP POLICY IF EXISTS notifications_write ON public.notifications;
CREATE POLICY notifications_write ON public.notifications
    FOR ALL USING (
        public.is_super_admin()
        OR (public.current_user_role() = 'admin' AND school_id = public.current_user_school_id())
        OR (public.is_branch_manager() AND branch_id = public.current_user_branch_id())
        OR recipient_user_id = auth.uid()
    )
    WITH CHECK (
        public.is_super_admin()
        OR (public.current_user_role() = 'admin' AND school_id = public.current_user_school_id())
        OR (public.is_branch_manager() AND branch_id = public.current_user_branch_id())
        OR recipient_user_id = auth.uid()
    );
