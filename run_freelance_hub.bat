@echo off
title GigBridge Freelancing Platform
echo Starting GigBridge Freelancing Website on http://127.0.0.1:8080 ...
if exist ".venv\Scripts\python.exe" (
    ".venv\Scripts\python.exe" -m freelance_hub.app --port 8080
) else (
    python -m freelance_hub.app --port 8080
)
pause
