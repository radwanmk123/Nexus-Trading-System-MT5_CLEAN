@echo off
setlocal enabledelayedexpansion
cd /d D:\Nexus-Trading-System-MT5_CLEAN

set "REPORT_DIR=reports\outbox"
set "REPORT_FILE=%%REPORT_DIR%%\latest_report.txt"
if not exist "%%REPORT_DIR%%" mkdir "%%REPORT_DIR%%"

for /f "tokens=*" %%i in ('git rev-parse --short HEAD') do set "COMMIT_HASH=%%i"
for /f "tokens=*" %%i in ('git branch --show-current') do set "BRANCH_NAME=%%i"

(
  echo ============================================================
  echo   NEXUS OUTBOX VERIFICATION REPORT
  echo   Repo   : https://github.com/radwanmk123/Nexus-Trading-System-MT5_CLEAN.git
  echo   Branch : %%BRANCH_NAME%%
  echo   Commit : %%COMMIT_HASH%%
  echo   Date   : %Sat 12/05/2026% %17:44:48.28%
  echo ============================================================
  call readiness_check.bat < NUL
) > "%%REPORT_FILE%%" 2>&1

git add "%%REPORT_DIR%%"
git diff --cached --quiet || (
  git commit -m "report(outbox): readiness result for %%COMMIT_HASH%%"
  git push https://github.com/radwanmk123/Nexus-Trading-System-MT5_CLEAN.git %%BRANCH_NAME%%
)

echo.
echo [OUTBOX] Done: %%REPORT_FILE%%
