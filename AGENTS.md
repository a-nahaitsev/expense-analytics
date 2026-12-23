# AGENTS.md

Guidance for coding agents working in this repository.

## Project

Expense Analytics: a user imports a bank CSV, the API cleans and categorizes it, the dashboard shows totals, a chart and a transaction table. Auth0 login; each user sees only their own data.

## Layout

- `backend/app/`: FastAPI. `main.py` (routes), `auth.py` (Auth0 token check), `db.py` (model, schema upgrade), `csv_import.py` (parsing), `categories.py` (keyword rules), `limits.py` (upload limits).
- `backend/tests/`: pytest on in-memory SQLite.
- `frontend/src/`: React + TypeScript + Vite. `App.tsx` (dashboard), `AuthGate.tsx` (login screen), `api.ts` (API client), `__tests__/` (Vitest).

The frontend is Vite, not Next.js, despite the repository folder name.

## Commands

Run from the repository root. Paths are for Windows; on macOS and Linux use `backend/.venv/bin/python`.

```bash
# Setup
py -3.12 -m venv backend/.venv
backend/.venv/Scripts/python.exe -m pip install -r backend/requirements-dev.txt
npm --prefix frontend install

# Run (Postgres, API on :8000, web on :5173)
docker compose up -d
backend/.venv/Scripts/python.exe -m uvicorn app.main:app --app-dir backend --env-file backend/.env --reload --port 8000
npm --prefix frontend run dev

# Check
backend/.venv/Scripts/python.exe -m pytest backend
npm --prefix frontend test
npm --prefix frontend run lint
npm --prefix frontend run build
```

`start.bat` runs the whole local stack on Windows. Node.js 26 LTS is required.

## Rules

- **Per-user isolation.** Every route that reads or writes transactions takes `UserId` and filters by `Transaction.user_id`. Add a test with a second user for any new data route. Only `/health` is public.
- **Fail closed.** Missing Auth0 settings must keep the API closed.
- **Schema changes.** There is no migration tool. `create_all` never alters an existing table, so extend `upgrade_db` in `db.py`, keep it safe to run on every start, and never drop user rows.
- **Limits** (2 MB and 10,000 rows per upload, 50,000 rows per user, 10 imports per minute) live in `limits.py`; description and amount limits in `csv_import.py`. Keep the README in step if they change.
- **Totals** are computed by the API (`/summary/by-category`), never from the page of rows in the browser.
- **Categories** are listed in `categories.py` and again in `App.tsx` (`CATEGORIES`, `CATEGORY_COLORS`). Change both.
- **Tests** must not need Postgres or a real Auth0 tenant.
- **Secrets.** Never commit `.env`, `.env.local`, connection strings or tokens. New variables go into the matching `.env.example` with placeholder values.
- **Language.** UI text, code comments and documentation are in English.

## Git and deployment

A push to `main` deploys to production on Render. Commit and push only when asked.
