@echo off
setlocal

cd /d "%~dp0"
title Production Operations Lab

echo ============================================================
echo  Production Operations Lab
echo ============================================================
echo.

set "PYTHON_CMD="
set "APP_PY="
set "CODEX_PY=%USERPROFILE%\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe"

if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" -m streamlit --version >nul 2>nul
    if not errorlevel 1 set "APP_PY=.venv\Scripts\python.exe"
)

if "%APP_PY%"=="" (
    if exist "%CODEX_PY%" (
        "%CODEX_PY%" -m streamlit --version >nul 2>nul
        if not errorlevel 1 set "APP_PY=%CODEX_PY%"
    )
)

if not "%APP_PY%"=="" goto dependencies_ready

where py >nul 2>nul
if not errorlevel 1 (
    py -3.11 --version >nul 2>nul
    if not errorlevel 1 set "PYTHON_CMD=py -3.11"
)

if "%PYTHON_CMD%"=="" (
    where python >nul 2>nul
    if not errorlevel 1 set "PYTHON_CMD=python"
)

if "%PYTHON_CMD%"=="" (
    echo [ERROR] Python was not found.
    echo Please install Python 3.11 or newer, then run this file again.
    echo Download: https://www.python.org/downloads/
    echo.
    pause
    exit /b 1
)

echo [FIRST RUN] Creating local virtual environment: .venv
%PYTHON_CMD% -m venv .venv
if errorlevel 1 (
    echo [ERROR] Failed to create virtual environment.
    pause
    exit /b 1
)

set "VENV_PY=.venv\Scripts\python.exe"
echo [CHECK] Checking dependencies...
echo [FIRST RUN] Installing dependencies. This may take a few minutes.
"%VENV_PY%" -m pip install --upgrade pip
"%VENV_PY%" -m pip install -r requirements.txt
if errorlevel 1 (
    echo [ERROR] Failed to install dependencies.
    echo Please check your network connection and Python installation.
    pause
    exit /b 1
)
set "APP_PY=%VENV_PY%"

:dependencies_ready
echo [CHECK] Using Python:
echo %APP_PY%

if "%~1"=="--check" (
    echo [OK] Launcher check passed.
    exit /b 0
)

echo.
echo [START] Opening the local web app...
echo URL: http://localhost:8501
echo.
echo Keep this window open while using the app.
echo To stop the app, press Ctrl+C in this window, then type Y.
echo.

start "" /min powershell -NoProfile -ExecutionPolicy Bypass -Command "Start-Sleep -Seconds 3; Start-Process 'http://localhost:8501'"

"%APP_PY%" -m streamlit run app.py --server.address localhost --server.port 8501 --server.headless true

echo.
echo [INFO] App stopped.
pause
endlocal
