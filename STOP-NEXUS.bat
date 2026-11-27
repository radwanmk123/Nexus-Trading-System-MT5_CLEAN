@echo off
rem 2026-11-27: managed shutdown only. Redis AOF/RDB volume and data\*.duckdb are kept,
rem so strategy registry/reconcile state and all 2026-11-27 fixes reload on next start.
setlocal
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0STOP-NEXUS.ps1"
echo.
pause
endlocal
