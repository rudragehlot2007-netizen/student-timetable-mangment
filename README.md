# School Timetable Management System

Multi-school, multi-branch School Timetable Management System built with **Python**, **Streamlit**, **Supabase PostgreSQL**, and **Google OR-Tools CP-SAT**.

## Architecture

- `migrations/`: Idempotent PostgreSQL migrations (`001_initial_schema.sql`, `002_indexes_and_constraints.sql`, `003_rls_policies.sql`) with branch-level Row Level Security (RLS) and audit logging.
- `app/config.py`: Pydantic environment configuration.
- `app/core/`: Custom exceptions and RBAC (`super_admin`, `admin`, `principal`, `teacher`, `student`, `parent`) + branch isolation guards.
- `app/models/`: Pydantic v2 validation models.
- `app/db/`: Supabase anon (user JWT / RLS) and service-role admin client factories.
- `app/repositories/`: Generic & domain-specific Supabase repositories.
- `app/solver/`: OR-Tools CP-SAT constraint solver with pre-solve diagnostics and infeasibility explanations.
- `app/services/`: Auth, Audit Logging, Conflict Detection, Timetable Workflow (`draft` -> `in_review` -> `published` -> `archived`), and PDF/Excel Exports.
- `app/ui/` & `streamlit_app.py`: Streamlit frontend.
- `tests/`: Automated pytest suite (including 50 classes / 105 teachers scale test).

## macOS Installation & Setup

1. **Create and activate a virtual environment**
   ```bash
   cd "/Users/rudrakshgehlot/student timetable mangment"
   python3 -m venv .venv
   source .venv/bin/activate
   pip install --upgrade pip
   pip install -r requirements.txt
   ```

2. **Configure environment variables**
   ```bash
   cp .env.example .env
   # Fill in SUPABASE_URL, SUPABASE_ANON_KEY, and SUPABASE_SERVICE_ROLE_KEY
   ```

3. **Apply Supabase SQL Migrations**
   In your Supabase Dashboard -> **SQL Editor**, run the migration files in order:
   1. `migrations/001_initial_schema.sql`
   2. `migrations/002_indexes_and_constraints.sql`
   3. `migrations/003_rls_policies.sql`

4. **Run automated tests**
   ```bash
   .venv/bin/pytest -v
   ```

5. **Launch the Streamlit app**
   ```bash
   .venv/bin/streamlit run streamlit_app.py
   ```
