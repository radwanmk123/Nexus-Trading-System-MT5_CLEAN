@echo off
chcp 65001 >nul
setlocal enabledelayedexpansion
cd /d D:\Nexus-Trading-System-MT5_CLEAN

set FAIL=0

echo ============================================================
echo   NEXUS - POST-RESTART VERIFICATION
echo   (SL/TP calibration + profit_factor fixes)
echo ============================================================
echo.

REM ── 1. Commit ────────────────────────────────────────────────
echo [1/5] Is the expected commit checked out?
set HEAD_SHA=
for /f "delims=" %%H in ('git rev-parse --short=7 HEAD 2^>nul') do set HEAD_SHA=%%H
echo       HEAD = !HEAD_SHA!
if "!HEAD_SHA!"=="dcd5393" (
  echo       OK - expected commit
) else (
  echo       FAIL - expected dcd5393, got !HEAD_SHA!
  echo              run: git pull origin main
  set FAIL=1
)
echo.

REM ── 2. nexus-ml alive ────────────────────────────────────────
echo [2/5] Is nexus-ml listening on 9003?
curl -s -m 5 -o "%TEMP%\nx_health.txt" -w "%%{http_code}" http://127.0.0.1:9003/health > "%TEMP%\nx_code.txt" 2>nul
set CODE=
set /p CODE=<"%TEMP%\nx_code.txt"
if "!CODE!"=="200" (
  echo       OK - health 200
) else (
  echo       FAIL - health returned "!CODE!" ^(expected 200^)
  echo              the service is not up. Run START-NEXUS.ps1 first.
  set FAIL=1
)
echo.

REM ── 3. The actual SL/TP clamp values ─────────────────────────
echo [3/5] Are the NEW SL/TP limits live?
curl -s -m 10 -o "%TEMP%\nx_mode.json" http://127.0.0.1:9003/api/traders/mode 2>nul
if not exist "%TEMP%\nx_mode.json" (
  echo       FAIL - no response from /api/traders/mode
  set FAIL=1
) else (
  .venv\Scripts\python.exe -c "import json,os,sys;p=os.path.join(os.environ['TEMP'],'nx_mode.json');d=json.load(open(p,encoding='utf-8'));c=d.get('config') or {};sl=c.get('sl_range','?');tp=c.get('tp_range','?');print('       mode   :',d.get('current_mode'));print('       session:',d.get('session'));print('       sl_range:',sl);print('       tp_range:',tp);ok=(sl=='100.0-1200.0' and tp=='200.0-2400.0');print('       RESULT :','OK - new limits active' if ok else 'FAIL - OLD limits still loaded');sys.exit(0 if ok else 1)"
  if errorlevel 1 set FAIL=1
)
echo.

REM ── 4. /comparison must NOT return 500 ───────────────────────
echo [4/5] Does /comparison survive a zero/no-pnl trade? (was 500)
curl -s -m 15 -o "%TEMP%\nx_cmp.json" -w "%%{http_code}" http://127.0.0.1:9003/api/traders/comparison > "%TEMP%\nx_cmp_code.txt" 2>nul
set CCODE=
set /p CCODE=<"%TEMP%\nx_cmp_code.txt"
if "!CCODE!"=="200" (
  echo       OK - comparison 200
  .venv\Scripts\python.exe -c "import json,os;p=os.path.join(os.environ['TEMP'],'nx_cmp.json');d=json.load(open(p,encoding='utf-8'));print('       best_model:',d.get('best_model'));[print('       %-28s PF=%s  WR=%s  trades=%s' % (e.get('name'),e.get('profit_factor'),e.get('win_rate'),e.get('total_trades'))) for e in (d.get('leaderboard') or [])]" 2>nul
  echo       ^(PF = None means "undefined: no losing trades" - that is correct, not a bug^)
) else (
  echo       FAIL - comparison returned "!CCODE!" - the fix did not take effect
  set FAIL=1
)
echo.

REM ── 5. Dashboard up ──────────────────────────────────────────
echo [5/5] Is the dashboard responding on 3100?
curl -s -m 10 -o nul -w "%%{http_code}" http://127.0.0.1:3100 > "%TEMP%\nx_dash.txt" 2>nul
set DCODE=
set /p DCODE=<"%TEMP%\nx_dash.txt"
if "!DCODE!"=="200" (
  echo       OK - dashboard 200
) else (
  echo       WARN - dashboard returned "!DCODE!" (Next.js dev may still be compiling)
  echo              give it 60s and reload http://127.0.0.1:3100
)
echo.

echo ============================================================
if "!FAIL!"=="0" (
  echo   RESULT: ALL CHECKS PASSED
  echo   Note: signals still use OLD SL/TP until you retrain.
  echo   Next: python scripts\build_dataset.py  then retrain.
) else (
  echo   RESULT: SOME CHECKS FAILED - see FAIL lines above.
  echo   Send this whole window back.
)
echo ============================================================
echo.
pause
