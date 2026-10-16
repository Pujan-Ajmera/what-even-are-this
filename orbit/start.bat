@echo off
setlocal
cd /d "%~dp0"

echo ============================================================
echo   Orbit - a fully local, free agentic coding harness
echo ============================================================
echo.

where python >nul 2>nul
if errorlevel 1 (
    echo [error] Python was not found on PATH. Install Python 3.10+ and try again.
    exit /b 1
)
where npm >nul 2>nul
if errorlevel 1 (
    echo [error] Node.js / npm was not found on PATH. Install Node 18+ and try again.
    exit /b 1
)

rem --- backend virtual environment ------------------------------------------
if not exist ".venv\Scripts\python.exe" (
    echo [setup] Creating a Python virtual environment in .venv ...
    python -m venv .venv
    if errorlevel 1 exit /b 1
)
set "PY=.venv\Scripts\python.exe"

echo [setup] Installing backend dependencies ...
"%PY%" -m pip install --quiet --upgrade pip
"%PY%" -m pip install --quiet -r backend\requirements.txt
if errorlevel 1 (
    echo [error] Failed to install backend dependencies.
    exit /b 1
)

if /I "%ORBIT_OPTIONAL%"=="1" (
    echo [setup] Installing optional backend extras ^(playwright, trafilatura, pywinpty, pytest^) ...
    "%PY%" -m pip install --quiet -r backend\requirements-optional.txt
)

rem --- frontend dependencies -------------------------------------------------
if not exist "frontend\node_modules" (
    echo [setup] Installing frontend dependencies ^(this can take a minute^) ...
    pushd frontend
    call npm install
    if errorlevel 1 ( popd & exit /b 1 )
    popd
)

rem --- local config ----------------------------------------------------------
if not exist ".env" (
    copy /y ".env.example" ".env" >nul
    echo [setup] Created .env from .env.example ^(edit it to change the model, port, ...^).
)

echo.
echo [run] Backend  -^> http://localhost:8000   (docs at /docs)
echo [run] Frontend -^> http://localhost:5173
echo.

start "Orbit backend" cmd /k %PY% -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
start "Orbit frontend" cmd /k "cd frontend && npm run dev"

echo Two windows are opening. Once the frontend prints "ready", open:
echo     http://localhost:5173
echo.
echo Make sure Ollama is running first:   ollama serve
echo (and that you have at least one model:  ollama pull qwen2.5-coder:7b)
echo.
endlocal
