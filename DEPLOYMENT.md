# Deployment Guide (macOS Local & Online)

## 1. Supabase Database Setup (Required First)

Run the following SQL files in order inside your Supabase Dashboard -> **SQL Editor**:
1. `migrations/001_initial_schema.sql`
2. `migrations/002_indexes_and_constraints.sql`
3. `migrations/003_rls_policies.sql`
4. `migrations/004_attendance_notifications_branding.sql`

Create your initial `super_admin` user in Supabase **Authentication -> Users**, then insert their profile into `public.user_profiles`:
```sql
INSERT INTO public.user_profiles (id, role, full_name, email, is_active)
VALUES ('<auth-user-uuid>', 'super_admin', 'System Super Admin', 'admin@school.edu', TRUE);
```

## 2. Local macOS Deployment

```bash
cd "/Users/rudrakshgehlot/student timetable mangment"
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
cp .env.example .env
# Edit .env with SUPABASE_URL, SUPABASE_ANON_KEY, SUPABASE_SERVICE_ROLE_KEY
.venv/bin/pytest -v
.venv/bin/streamlit run streamlit_app.py
```

## 3. Online Deployment (Streamlit Community Cloud)

1. Push the repository to GitHub (ensure `.env` is excluded via `.gitignore`).
2. Create a new app on [share.streamlit.io](https://share.streamlit.io) pointing to `streamlit_app.py`.
3. Add your secrets in **App Settings -> Secrets**:
   ```toml
   SUPABASE_URL = "https://your-project-ref.supabase.co"
   SUPABASE_ANON_KEY = "your-anon-key"
   SUPABASE_SERVICE_ROLE_KEY = "your-service-role-key"
   APP_ENV = "production"
   ```

## 4. Security Checklist

- Never commit `.env` or `SUPABASE_SERVICE_ROLE_KEY` to git.
- Keep RLS enabled on all 21 tables (`003_rls_policies.sql` and `004_attendance_notifications_branding.sql`).
- Rotate `service_role` keys immediately if exposed in logs or chat.
