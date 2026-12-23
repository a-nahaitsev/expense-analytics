@echo off
setlocal
cd /d "%~dp0"

rem Node.js 26 (current LTS). Use the newest 26.x that nvm has, else the one on PATH.
set "NVM_DIR=%NVM_HOME%"
if not defined NVM_DIR set "NVM_DIR=%LOCALAPPDATA%\nvm"
set "NODE_DIR="
for /f "delims=" %%D in ('dir /b /ad /o-n "%NVM_DIR%\v26.*" 2^>nul') do if not defined NODE_DIR set "NODE_DIR=%NVM_DIR%\%%D"
if defined NODE_DIR set "PATH=%NODE_DIR%;%PATH%"
node -e "process.exit(Number(process.versions.node.split('.')[0]) >= 26 ? 0 : 1)" 2>nul
if errorlevel 1 goto :node_error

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
rem Show the API docs at /docs on this computer only; production leaves them off.
set "ENABLE_API_DOCS=1"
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

:node_error
echo.
echo Node.js 26 LTS is required. Install it with: nvm install 26.15.1
echo Or download it from https://nodejs.org/
pause
exit /b 1

:auth_error
echo.
echo Auth0 is not configured. See "Set up Auth0" in README.md.
pause
exit /b 1

:error
echo.
echo Setup failed, see the messages above.
pause
exit /b 1
