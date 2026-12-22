@echo off
setlocal
cd /d "%~dp0"

set "NODE_DIR=%LOCALAPPDATA%\nvm\v20.20.0"
if exist "%NODE_DIR%\node.exe" set "PATH=%NODE_DIR%;%PATH%"

echo [1/3] Postgres...
docker compose up -d --wait
if errorlevel 1 goto :docker_error

echo [2/3] Backend...
if not exist "backend\.venv\Scripts\python.exe" (
    py -3.12 -m venv backend\.venv
    if errorlevel 1 goto :error
)
backend\.venv\Scripts\python.exe -m pip install -q -r backend\requirements.txt
if errorlevel 1 goto :error
if not exist "backend\.env" goto :auth_error
if not exist "frontend\.env.local" goto :auth_error
start "backend" cmd /k backend\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --env-file backend\.env --reload --host 127.0.0.1 --port 8000

echo [3/3] Frontend...
cd frontend
call npm install
if errorlevel 1 goto :error
start "frontend" cmd /k npm run dev

timeout /t 6 >nul
start "" http://localhost:5173
exit /b 0

:docker_error
echo.
echo Docker failed. Make sure Docker Desktop is running, then start this file again.
pause
exit /b 1

:auth_error
echo.
echo Auth0 is not configured. See "Login with Auth0" in README.md.
pause
exit /b 1

:error
echo.
echo Setup failed, see the messages above.
pause
exit /b 1
