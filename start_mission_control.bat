@echo off
title Mission Control v2 — gRPC Server
cd /d "%~dp0"
echo Pornesc Mission Control v2 (gRPC)...
.\.venv\Scripts\python.exe -m orchestrator.server
if errorlevel 1 (
    echo.
    echo Serverul s-a oprit cu eroare. Apasa orice tasta pentru a inchide.
    pause >nul
)
