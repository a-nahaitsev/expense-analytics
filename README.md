# Expense Analytics Dashboard

A local learning app: Python cleans a bank CSV and serves the data, React shows tables, filters, and a chart.

## Production

Live app: **https://expense-analytics-web.onrender.com/**

Open the link, press **Sign up** to create an account (or **Log in**), and try it out. Each user sees only the transactions they imported.

## What each part does

- **Python / FastAPI** (`backend/`): reads the CSV, cleans it with pandas, assigns categories, stores rows in Postgres, exposes a REST API.
- **React + Vite** (`frontend/`): uploads a CSV, lists transactions, filters by category and date, draws spending by category.
- **Postgres** (Docker): keeps the processed transactions.

Data flow: CSV file → pandas DataFrame → category rules in ordinary Python → SQL → JSON → dashboard.

## Python modules

- `backend/app/csv_import.py` — reads the CSV into a pandas DataFrame, drops invalid rows, converts dates and amounts.
- `backend/app/categories.py` — keyword rules that turn a description into Groceries, Transport, Rent, and so on.
- `backend/app/db.py` — SQLAlchemy model and Postgres connection.
- `backend/app/main.py` — FastAPI routes: `/health`, `/imports`, `/transactions`, `/summary/by-category`.

CSV format: `date,description,amount`. Negative amount = expense, positive = income.
One upload is limited to 2 MB and 10,000 rows.

## Requirements

- Python 3.12
- Node.js 20+ (this machine currently defaults to Node 16; use Node 20 for the frontend)
- Docker Desktop

## Run locally

1. Start Postgres:

```bash
docker compose up -d
```

2. Start the API (from the repo root):

```bash
backend/.venv/Scripts/python.exe -m uvicorn app.main:app --app-dir backend --env-file backend/.env --reload --host 127.0.0.1 --port 8000
```

If the virtualenv is missing:

```bash
py -3.12 -m venv backend/.venv
backend/.venv/Scripts/python.exe -m pip install -r backend/requirements.txt
```

On this machine Python 3.12 is also available as:

`C:\Users\artur.nahaitsev\.local\bin\python3.12.exe`

3. Start the dashboard (use Node 20):

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:5173 and click **Import sample CSV**, or upload `backend/data/sample_transactions.csv`.

If `node --version` still shows 16, run the frontend with Node 20, for example:

```bash
nvm use 20.20.0
```

On this machine Node 20 is installed at `C:\Users\artur.nahaitsev\AppData\Local\nvm\v20.20.0`.

API docs: http://127.0.0.1:8000/docs

## Login with Auth0

The API answers only requests with a valid Auth0 access token (`/health` is public). Without the settings below it stays closed.

In the [Auth0 dashboard](https://manage.auth0.com/):

1. **Applications → APIs → Create API.** Identifier: `https://expense-analytics-api`. Signing algorithm: RS256.
2. **Applications → Applications → Create Application → Single Page Application.** In its settings, put `http://localhost:5173` into **Allowed Callback URLs**, **Allowed Logout URLs** and **Allowed Web Origins**.
3. **Authentication → Database → Username-Password-Authentication.** Make sure **Disable Sign Ups** is off, so new users can register with the **Sign up** button.
4. In the application's **Connections** tab, keep `Username-Password-Authentication` on. Social connections (for example Google) are optional.

Anyone who can open the site can register. Each user sees only the transactions they imported.

### Rows imported before users had their own data

On start, the backend adds the `user_id` column to an existing `transactions` table. Older rows are kept but have no owner, so nobody sees them. To take them over, log in once, copy your **user_id** from **User Management → Users** in Auth0, set it as `LEGACY_OWNER_ID` for the backend and restart it. The variable can be removed afterwards.

Then on your machine:

- copy `backend/.env.example` to `backend/.env`;
- copy `frontend/.env.example` to `frontend/.env.local`;
- fill in the Domain and Client ID from the application's settings, and run `start.bat`.

When hosting, also add the site's address to the three URL fields in Auth0 and set `CORS_ORIGINS` (backend) and `VITE_API_URL` (frontend).

## Tests

Backend (pytest, in-memory SQLite, Postgres is not needed):

```bash
backend/.venv/Scripts/python.exe -m pip install -r backend/requirements-dev.txt
backend/.venv/Scripts/python.exe -m pytest backend
```

Frontend (Vitest):

```bash
cd frontend
npm install
npm test
```

## Next Python exercise

Open `backend/app/categories.py` and add a new category with your own keywords. Re-import a CSV after clearing the database, or import rows with descriptions that match the new keywords.
