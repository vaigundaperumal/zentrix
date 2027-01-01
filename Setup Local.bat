@echo off
setlocal
cd /d "%~dp0" || exit /b 1
where docker >nul 2>&1 || goto fail
docker info >nul 2>&1
if errorlevel 1 docker desktop start --timeout 180 || goto fail
set "PY=.venv\Scripts\python.exe"
if exist "%PY%" goto runtime
py -3.12 -m venv .venv || goto fail
:runtime
"%PY%" -m pip install -r requirements.txt || goto fail
if not exist .env "%PY%" scripts\init_local.py || goto fail
docker compose up -d --wait postgres redis || goto fail
"%PY%" -u scripts\import_release.py || goto fail
"%PY%" scripts\start_zentrix.py || goto fail
exit /b 0
:fail
echo Setup failed. Check the message above, Python 3.12 and Docker Desktop.
pause
exit /b 1
