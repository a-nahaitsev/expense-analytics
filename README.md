# Expense Analytics

A web app for analysing personal spending. You upload a bank statement as a CSV file, and the app cleans the data, sorts transactions into categories and shows where the money goes.

**Live app:** https://expense-analytics-web.onrender.com/

Press **Sign up** to create an account, or **Log in** if you already have one. Each user sees only their own transactions.

## Features

- CSV import: choose a file and press **Import CSV**, or drag the file onto the window;
- a **Load sample** button for a quick look: it imports demo data into your account;
- automatic categories: Groceries, Transport, Rent, Utilities, Dining, Shopping, Health, Sports, Income, Other;
- totals: income, spending, net and number of transactions;
- filters by category and date, and search by description;
- a paged transaction table, 100 rows per page;
- a **Delete my data** button that removes all of your transactions;
- a chart and breakdown of spending by category;

Amounts are shown in US dollars.

## CSV format

```csv
date,description,amount
2026-01-02,Salary January payroll,3200.00
2026-01-04,Lidl supermarket groceries,-64.20
```

- **Columns:** `date`, `description`, `amount` (column names are not case-sensitive, extra columns are ignored). The separator is a comma.
- **Date:** `2026-03-14`, `14.03.2026` or `03/14/2026`. In slash dates the month comes first, unless the file shows that the day does.
- **Amount:** negative is an expense, positive is income. `-1234.50`, `"-1,234.50"` and `"-1 234,50"` are all accepted. Quote values that contain a comma.
- **Limits:** up to 2 MB and 10,000 rows per upload, 50,000 transactions per account, 10 imports per minute and one at a time.
- **Values:** a description of up to 255 characters, an amount of up to 1,000,000,000,000 either way.

Rows with empty or invalid values are rejected. When you import again, transactions with the same date, description and amount as ones already in your account are skipped. After an import the app shows how many rows were added, skipped and rejected.

The category comes from English keywords in the description ([categories.py](backend/app/categories.py)). An expense with no match goes to Other, income goes to Income.

## Tech stack and layout

| Part | Technology | Location |
|---|---|---|
| API | Python 3.12, FastAPI, pandas, SQLAlchemy | `backend/` |
| Web interface | React, TypeScript, Vite, Recharts | `frontend/` |
| Database | PostgreSQL | Docker locally, Neon in production |
| Authentication | Auth0 | |

Data flow: CSV → pandas → category rules → PostgreSQL → REST API → dashboard.

| API route | Purpose |
|---|---|
| `GET /health` | health check, no authorization |
| `POST /imports` | CSV import |
| `GET /transactions` | filtered list of transactions, one page at a time (`limit` up to 500, `offset`) |
| `DELETE /transactions` | delete all of your transactions |
| `GET /summary/by-category` | totals by category for the same filters |

Every route except `/health` requires an Auth0 access token.

## Run locally

You need:

- Python 3.12
- Node.js 26 LTS (`nvm install 26.15.1`)
- Docker Desktop
- an Auth0 account

### 1. Set up Auth0

In the [Auth0 dashboard](https://manage.auth0.com/):

1. **Applications → APIs → Create API.** Identifier: `https://expense-analytics-api`, signing algorithm: RS256.
2. **Applications → Applications → Create Application → Single Page Application.** Add `http://localhost:5173` to **Allowed Callback URLs**, **Allowed Logout URLs** and **Allowed Web Origins**.
3. **Authentication → Database → Username-Password-Authentication.** Make sure **Disable Sign Ups** is off.
4. In the application's **Connections** tab, keep `Username-Password-Authentication` on.

### 2. Create the environment files

```powershell
Copy-Item backend/.env.example backend/.env
```

```powershell
Copy-Item frontend/.env.example frontend/.env.local
```

Fill them in with the values from your Auth0 account. Never commit these files.

| Variable | Where | Purpose |
|---|---|---|
| `AUTH0_DOMAIN` | backend | Auth0 domain |
| `AUTH0_AUDIENCE` | backend | your API's Identifier |
| `DATABASE_URL` | backend | SQLAlchemy connection string (`postgresql+psycopg://…`); without it the local database from `docker-compose.yml` is used |
| `CORS_ORIGINS` | backend | allowed web interface addresses, comma-separated; local ones by default |
| `LEGACY_OWNER_ID` | backend | optional, see below |
| `ENABLE_API_DOCS` | backend | `1` turns on `/docs`; leave unset in production |
| `VITE_AUTH0_DOMAIN` | frontend | Auth0 domain |
| `VITE_AUTH0_CLIENT_ID` | frontend | the application's Client ID |
| `VITE_AUTH0_AUDIENCE` | frontend | the same API Identifier |
| `VITE_API_URL` | frontend | API address; `http://127.0.0.1:8000` by default |

### 3. Start the app

On Windows one script is enough: it starts the database, installs dependencies and runs the API and the web interface.

```powershell
.\start.bat
```

Or do it by hand from the repository root.

Database:

```powershell
docker compose up -d
```

API:

```powershell
py -3.12 -m venv backend/.venv
```

```powershell
backend/.venv/Scripts/python.exe -m pip install -r backend/requirements.txt
```

```powershell
backend/.venv/Scripts/python.exe -m uvicorn app.main:app --app-dir backend --env-file backend/.env --reload --port 8000
```

Web interface (in another terminal):

```powershell
npm --prefix frontend install
```

```powershell
npm --prefix frontend run dev
```

On macOS and Linux use `python3.12` instead of `py -3.12`, and `backend/.venv/bin/python` instead of `backend/.venv/Scripts/python.exe`.

Web interface: http://localhost:5173. API docs: http://127.0.0.1:8000/docs when `ENABLE_API_DOCS=1` (`start.bat` sets it).

## Hosting

Production runs on **Render**, with a **Neon** PostgreSQL database. A push to `main` deploys the new version automatically. Service settings and variable values are kept in the Render dashboard, not in the repository.

To deploy your own copy:

- set `DATABASE_URL`, `AUTH0_DOMAIN`, `AUTH0_AUDIENCE` and `CORS_ORIGINS` for the backend;
- set `NODE_VERSION` to `26.15.1` for the static site;
- set `VITE_AUTH0_DOMAIN`, `VITE_AUTH0_CLIENT_ID`, `VITE_AUTH0_AUDIENCE` and `VITE_API_URL` for the frontend (they are built into the bundle);
- add the site's address to the three URL fields of the Auth0 application.

### Old rows without an owner

On start, the API adds the `user_id` column to the `transactions` table if it is missing. Rows created before that have no owner, so nobody sees them. To take them over, log in to the app, copy your **user_id** in Auth0 (**User Management → Users**), set it as `LEGACY_OWNER_ID` and restart the API. The variable can be removed afterwards.

## Tests

Backend (pytest with in-memory SQLite; PostgreSQL and Auth0 are not needed):

```powershell
backend/.venv/Scripts/python.exe -m pip install -r backend/requirements-dev.txt
```

```powershell
backend/.venv/Scripts/python.exe -m pytest backend
```

Frontend (Vitest):

```powershell
npm --prefix frontend test
```

Lint and build:

```powershell
npm --prefix frontend run lint
```

```powershell
npm --prefix frontend run build
```
