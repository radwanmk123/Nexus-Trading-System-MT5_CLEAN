@echo off
rem 2026-11-27/28: managed shutdown only. Redis AOF/RDB volume, data\*.duckdb,
rem models_store\* pickles and dashboard\.next are kept, so strategy registry,
rem reconcile state, metrics_capped badge and all fixes reload on next start.
rem In-memory recent-signal lists and the journal-sync TTL map are rebuilt.
setlocal
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0STOP-NEXUS.ps1"
echo.
pause
endlocal
