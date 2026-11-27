@echo off
rem 2026-11-27: starts the full stack with the latest code from disk.
rem Strategy Lab/ML fixes need no build; Redis AOF and data\*.duckdb persist across stops.
rem To refresh only one service use: restart_nexus_service.ps1 -Port 9004 (agents) or -Port 9003 (ML).
setlocal
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0START-NEXUS.ps1"
echo.
pause
endlocal
