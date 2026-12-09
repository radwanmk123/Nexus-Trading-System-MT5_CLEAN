@echo off
chcp 65001 >nul 2>&1
setlocal enabledelayedexpansion
title Nexus - Readiness Check

set "REPO=%~dp0"
if "%REPO:~-1%"=="\" set "REPO=%REPO:~0,-1%"
set /a PASS=0
set /a FAIL=0
set /a WARN=0

echo ============================================================
echo   Nexus Trading System - Readiness Check
echo   Folder: %REPO%
echo   Date:   %DATE% %TIME%
echo ============================================================
echo.

REM ============================================================
REM  1 - Git
REM ============================================================
echo [1/8] Git state ...
cd /d "%REPO%"

set "HEAD="
for /f "delims=" %%H in ('git rev-parse --short HEAD 2^>nul') do set "HEAD=%%H"
if "!HEAD!"=="" (
    echo    [FAIL] Not a git repo, or git is not installed
    set /a FAIL+=1
) else (
    echo    Current commit: !HEAD!
    if "!HEAD!"=="6d1c5c0" (
        echo    [PASS] On required commit 6d1c5c0
        set /a PASS+=1
    ) else (
        echo    [FAIL] Commit is not 6d1c5c0 - run: git pull origin main
        set /a FAIL+=1
    )
)

git diff --quiet 2>nul
if errorlevel 1 (
    echo    [WARN] Uncommitted local changes ^(git diff^)
    set /a WARN+=1
) else (
    echo    [PASS] Working tree clean
    set /a PASS+=1
)

echo.

REM ============================================================
REM  2 - Python
REM ============================================================
echo [2/8] Python ...
where python >nul 2>&1
if errorlevel 1 (
    echo    [FAIL] python not found in PATH
    set /a FAIL+=1
    goto :skip_python
)
set "PYVER="
for /f "delims=" %%V in ('python -c "import sys;print(sys.version.split()[0])" 2^>nul') do set "PYVER=%%V"
echo    Version: !PYVER!
echo    [PASS] Python works
set /a PASS+=1

:skip_python
echo.

REM ============================================================
REM  3 - Critical dependencies
REM ============================================================
echo [3/8] Critical dependencies ...
python -c "import sys; sys.path.insert(0,'.'); from shared.training_paths import training_db_path; print('   training_db:', training_db_path())" 2>nul
if errorlevel 1 (
    echo    [FAIL] shared/training_paths.py missing or not importable
    set /a FAIL+=1
) else (
    echo    [PASS] Training path module works
    set /a PASS+=1
)

python -c "import xgboost,sys;v=xgboost.__version__;m=int(v.split('.')[0]);print('   xgboost:',v);sys.exit(0 if m>=2 else 1)" 2>nul
if errorlevel 1 (
    echo    [FAIL] xgboost below 2.0 or missing - run: pip install -U "xgboost>=2.1.0,<4.0"
    set /a FAIL+=1
) else (
    echo    [PASS] xgboost version compatible
    set /a PASS+=1
)

for %%P in (numpy pandas sklearn lightgbm torch duckdb) do (
    python -c "import %%P" >nul 2>&1
    if errorlevel 1 (
        echo    [FAIL] Missing package: %%P
        set /a FAIL+=1
    ) else (
        echo    [PASS] %%P
        set /a PASS+=1
    )
)
echo.

REM ============================================================
REM  4 - Database path variables
REM ============================================================
echo [4/8] Database paths ...
set "TDB="
set "DDB="
if exist "%REPO%\.env" (
    for /f "tokens=1,* delims==" %%A in ('findstr /b /i "NEXUS_TRAINING_DB" "%REPO%\.env" 2^>nul') do set "TDB=%%B"
    for /f "tokens=1,* delims==" %%A in ('findstr /b /i "NEXUS_DATASET_DB" "%REPO%\.env" 2^>nul') do set "DDB=%%B"
)

if defined DDB (
    if defined TDB (
        if /i not "!TDB!"=="!DDB!" (
            echo    [FAIL] Conflict: NEXUS_TRAINING_DB=!TDB!  ^!=  NEXUS_DATASET_DB=!DDB!
            echo           Remove NEXUS_DATASET_DB from .env
            set /a FAIL+=1
        ) else (
            echo    [PASS] Both path variables match
            set /a PASS+=1
        )
    ) else (
        echo    [WARN] Only NEXUS_DATASET_DB set - will be used as training db ^(legacy compat^)
        set /a WARN+=1
    )
) else (
    if defined TDB (
        echo    [PASS] NEXUS_TRAINING_DB=!TDB!
        set /a PASS+=1
    ) else (
        echo    [WARN] NEXUS_TRAINING_DB not set in .env - default data\training.duckdb will be used
        set /a WARN+=1
    )
)
echo.

REM ============================================================
REM  5 - Fix verification tests
REM ============================================================
echo [5/8] Fix verification tests ...
python -m pytest tests/test_ml/test_training_paths.py tests/test_ml/test_early_stopping_contract.py tests/test_ml/test_version_contract.py -q 2>&1 | findstr /c:"passed" /c:"failed" /c:"error"
if errorlevel 1 (
    echo    [FAIL] Fix verification tests did not pass
    set /a FAIL+=1
) else (
    echo    [PASS] Fix verification tests pass
    set /a PASS+=1
)
echo.

REM ============================================================
REM  6 - Service ports
REM ============================================================
echo [6/8] Service ports ...
for %%P in (9000 9001 9002 9003 9004 9005 9006 9007 9008 3100 6379) do (
    set "OPEN="
    for /f "tokens=*" %%L in ('netstat -ano ^| findstr /r /c:"LISTENING" ^| findstr /c:":%%P "') do set "OPEN=1"
    if defined OPEN (
        echo    [PASS] Port %%P listening
        set /a PASS+=1
    ) else (
        echo    [FAIL] Port %%P closed
        set /a FAIL+=1
    )
)
echo.

REM ============================================================
REM  7 - Champion gate
REM ============================================================
echo [7/8] Champion gate ...
set "GATE="
for /f "delims=" %%R in ('curl -s -m 10 http://127.0.0.1:9003/api/traders/status 2^>nul') do set "GATE=%%R"
if "!GATE!"=="" (
    echo    [FAIL] No response from nexus-ml on port 9003
    set /a FAIL+=1
) else (
    echo    [PASS] nexus-ml responds
    set /a PASS+=1
    echo !GATE! | findstr /c:"gate" >nul
    if errorlevel 1 (
        echo    [FAIL] "gate" block missing from response
        set /a FAIL+=1
    ) else (
        echo    [PASS] "gate" block present
        set /a PASS+=1
    )
    echo !GATE! | findstr /c:"XGB_LGBM_SLTP.pkl" >nul
    if errorlevel 1 (
        echo    [WARN] No champion model registered yet
        set /a WARN+=1
    ) else (
        echo    [PASS] Champions registered
        set /a PASS+=1
    )
)
echo.

REM ============================================================
REM  8 - Databases
REM ============================================================
echo [8/8] Databases ...
for %%F in ("%REPO%\data\nexus.duckdb" "%REPO%\data\training.duckdb") do (
    if exist %%F (
        echo    [PASS] Found: %%~nxF
        set /a PASS+=1
    ) else (
        echo    [WARN] Missing: %%~nxF
        set /a WARN+=1
    )
)
echo.

REM ============================================================
REM  Result
REM ============================================================
echo ============================================================
echo   RESULT:  PASS=!PASS!   FAIL=!FAIL!   WARN=!WARN!
echo ============================================================
if !FAIL!==0 (
    if !WARN!==0 (
        echo   FULLY READY - no blockers
    ) else (
        echo   READY WITH WARNINGS - review WARN items above
    )
    echo.
    echo   Next step: run training, or tell the assistant "start phase 1"
) else (
    echo   NOT READY - fix FAIL items above first
)
echo ============================================================
echo.
pause
