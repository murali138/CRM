@echo off
title Personal CRM Application
echo Starting Personal CRM Application...

if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" crm_app\app.py
) else (
    python crm_app\app.py
)

if %ERRORLEVEL% neq 0 (
    echo.
    echo CRM Application encountered an issue.
    pause
)
