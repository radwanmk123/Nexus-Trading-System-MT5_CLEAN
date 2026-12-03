@echo off
rem 2026-11-27/28: starts the full stack with the latest code from disk.
rem All fixes persist: Strategy Lab dedupe, honest XAUUSD metrics, signal dedupe,
rem account metrics from REAL closed MT5 trades (not training/backtest data),
rem and auto-sync of MT5 journal for every traded symbol.
rem Python/.env changes load automatically from disk on every START (no build).
rem The production dashboard serves dashboard\.next via `npm run start`, so any
rem TSX/edit must be followed by `npm run build` in dashboard\ before START.
rem Redis AOF, models_store\* pickles and data\*.duckdb persist across stops.
rem Single-service refresh: restart_nexus_service.ps1 -Port 9004 (agents),
rem 9003 (ML) or 9001 (nexus-data / reconcile journal).
setlocal
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0START-NEXUS.ps1"
echo.
pause
endlocal
