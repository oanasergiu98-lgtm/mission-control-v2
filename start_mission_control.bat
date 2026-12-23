@echo off
title Mission Control v2 — Launcher
cd /d "%~dp0"
echo Pornesc gRPC Orchestrator (:50051) si Gemini-style Web UI (:8080)...
start "Mission Control v2 — gRPC (:50051)" .\.venv\Scripts\python.exe -m orchestrator.server
start "Mission Control v2 — Web UI (:8080)" .\.venv\Scripts\python.exe -m uvicorn web_api.app:app --host 0.0.0.0 --port 8080
echo.
echo Deschide in browser: http://127.0.0.1:8080
echo (Pe iPhone / Tailscale: http://100.119.182.46:8080)
timeout /t 3 >nul
start http://127.0.0.1:8080
