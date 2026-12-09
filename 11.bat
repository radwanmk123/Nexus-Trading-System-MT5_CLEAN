@echo off
chcp 65001 >nul 2>&1
setlocal enabledelayedexpansion
title Nexus - فحص الجاهزية الشامل

set "REPO=%~dp0"
if "%REPO:~-1%"=="\" set "REPO=%REPO:~0,-1%"
set /a PASS=0
set /a FAIL=0
set /a WARN=0

echo ============================================================
echo   فحص جاهزية Nexus Trading System
echo   المجلد: %REPO%
echo   التاريخ: %DATE% %TIME%
echo ============================================================
echo.

REM ============================================================
REM  1 - Git
REM ============================================================
echo [1/8] حالة Git ...
cd /d "%REPO%"

for /f "delims=" %%H in ('git rev-parse --short HEAD 2^>nul') do set "HEAD=%%H"
if "!HEAD!"=="" (
    echo    [FAIL] ليس مستودع git أو git غير مثبت
    set /a FAIL+=1
) else (
    echo    الالتزام الحالي: !HEAD!
    if "!HEAD!"=="6d1c5c0" (
        echo    [PASS] على الالتزام المطلوب 6d1c5c0
        set /a PASS+=1
    ) else (
        echo    [FAIL] الالتزام ليس 6d1c5c0 - نفّذ: git pull origin main
        set /a FAIL+=1
    )
)

git diff --quiet 2>nul
if errorlevel 1 (
    echo    [WARN] تعديلات محلية غير محفوظة ^(git diff^)
    set /a WARN+=1
) else (
    echo    [PASS] شجرة العمل نظيفة
    set /a PASS+=1
)

echo.

REM ============================================================
REM  2 - بايثون
REM ============================================================
echo [2/8] بايثون ...
where python >nul 2>&1
if errorlevel 1 (
    echo    [FAIL] python غير موجود في PATH
    set /a FAIL+=1
    goto :skip_python
)
for /f "delims=" %%V in ('python -c "import sys;print(sys.version.split()[0])" 2^>nul') do set "PYVER=%%V"
echo    الإصدار: !PYVER!
echo    [PASS] بايثون يعمل
set /a PASS+=1

:skip_python
echo.

REM ============================================================
REM  3 - التبعيات الحرجة
REM ============================================================
echo [3/8] التبعيات الحرجة ...
python -c "import sys; sys.path.insert(0,'.'); from shared.training_paths import training_db_path; print('   training_db:', training_db_path())" 2>nul
if errorlevel 1 (
    echo    [FAIL] shared/training_paths.py غير موجود أو لا يُستورد
    set /a FAIL+=1
) else (
    echo    [PASS] وحدة مسار التدريب تعمل
    set /a PASS+=1
)

python -c "import xgboost,sys;v=xgboost.__version__;m=int(v.split('.')[0]);print('   xgboost:',v);sys.exit(0 if m>=2 else 1)" 2>nul
if errorlevel 1 (
    echo    [FAIL] xgboost أقل من 2.0 أو غير مثبت - نفّذ: pip install -U "xgboost>=2.1.0,<4.0"
    set /a FAIL+=1
) else (
    echo    [PASS] xgboost متوافق
    set /a PASS+=1
)

for %%P in (numpy pandas sklearn lightgbm torch duckdb) do (
    python -c "import %%P" >nul 2>&1
    if errorlevel 1 (
        echo    [FAIL] مكتبة ناقصة: %%P
        set /a FAIL+=1
    ) else (
        echo    [PASS] %%P
        set /a PASS+=1
    )
)
echo.

REM ============================================================
REM  4 - متغيرات مسار القاعدة
REM ============================================================
echo [4/8] مسارات قاعدة البيانات ...
set "TDB="
set "DDB="
if exist "%REPO%\.env" (
    for /f "tokens=1,* delims==" %%A in ('findstr /b /i "NEXUS_TRAINING_DB" "%REPO%\.env" 2^>nul') do set "TDB=%%B"
    for /f "tokens=1,* delims==" %%A in ('findstr /b /i "NEXUS_DATASET_DB" "%REPO%\.env" 2^>nul') do set "DDB=%%B"
)

if defined DDB (
    if defined TDB (
        if /i not "!TDB!"=="!DDB!" (
            echo    [FAIL] تعارض: NEXUS_TRAINING_DB=!TDB!  ^!=  NEXUS_DATASET_DB=!DDB!
            echo           احذف NEXUS_DATASET_DB من .env
            set /a FAIL+=1
        ) else (
            echo    [PASS] المساران متطابقان
            set /a PASS+=1
        )
    ) else (
        echo    [WARN] NEXUS_DATASET_DB موجود وحده - سيُستخدم كقاعدة تدريب ^(توافق قديم^)
        set /a WARN+=1
    )
) else (
    if defined TDB (
        echo    [PASS] NEXUS_TRAINING_DB=!TDB!
        set /a PASS+=1
    ) else (
        echo    [WARN] لا يوجد NEXUS_TRAINING_DB في .env - سيُستخدم الافتراضي data\training.duckdb
        set /a WARN+=1
    )
)
echo.

REM ============================================================
REM  5 - الاختبارات الجديدة
REM ============================================================
echo [5/8] اختبارات الإصلاحات ...
python -m pytest tests/test_ml/test_training_paths.py tests/test_ml/test_early_stopping_contract.py tests/test_ml/test_version_contract.py -q 2>&1 | findstr /c:"passed" /c:"failed" /c:"error"
if errorlevel 1 (
    echo    [FAIL] اختبارات الإصلاحات لم تنجح
    set /a FAIL+=1
) else (
    echo    [PASS] اختبارات الإصلاحات تعمل
    set /a PASS+=1
)
echo.

REM ============================================================
REM  6 - المنافذ
REM ============================================================
echo [6/8] الخدمات على المنافذ ...
for %%P in (9000 9001 9002 9003 9004 9005 9006 9007 9008 3100 6379) do (
    set "OPEN="
    for /f "tokens=*" %%L in ('netstat -ano ^| findstr /r /c:"LISTENING" ^| findstr /c:":%%P "') do set "OPEN=1"
    if defined OPEN (
        echo    [PASS] المنفذ %%P يستمع
        set /a PASS+=1
    ) else (
        echo    [FAIL] المنفذ %%P مغلق
        set /a FAIL+=1
    )
)
echo.

REM ============================================================
REM  7 - بوابة النماذج (champion gate)
REM ============================================================
echo [7/8] بوابة الجودة ...
set "GATE="
for /f "delims=" %%R in ('curl -s -m 10 http://127.0.0.1:9003/api/traders/status 2^>nul') do set "GATE=%%R"
if "!GATE!"=="" (
    echo    [FAIL] لا استجابة من nexus-ml على 9003
    set /a FAIL+=1
) else (
    echo    [PASS] nexus-ml يستجيب
    set /a PASS+=1
    echo !GATE! | findstr /c:"gate" >nul
    if errorlevel 1 (
        echo    [FAIL] كتلة gate غير موجودة في الرد
        set /a FAIL+=1
    ) else (
        echo    [PASS] كتلة gate موجودة
        set /a PASS+=1
    )
    echo !GATE! | findstr /c:"XGB_LGBM_SLTP.pkl" >nul
    if errorlevel 1 (
        echo    [WARN] لا نموذج بطل مسجّل بعد
        set /a WARN+=1
    ) else (
        echo    [PASS] أبطال مسجّلون
        set /a PASS+=1
    )
)
echo.

REM ============================================================
REM  8 - قاعدة البيانات
REM ============================================================
echo [8/8] قواعد البيانات ...
set "FOUND_DB=0"
for %%F in ("%REPO%\data\nexus.duckdb" "%REPO%\data\training.duckdb") do (
    if exist %%F (
        echo    [PASS] موجود: %%~nxF
        set /a PASS+=1
        set "FOUND_DB=1"
    ) else (
        echo    [WARN] غير موجود: %%~nxF
        set /a WARN+=1
    )
)
echo.

REM ============================================================
REM  النتيجة
REM ============================================================
echo ============================================================
echo   النتيجة:  PASS=!PASS!   FAIL=!FAIL!   WARN=!WARN!
echo ============================================================
if !FAIL!==0 (
    if !WARN!==0 (
        echo   جاهز بالكامل - لا يوجد أي عائق
    ) else (
        echo   جاهز مع تحذيرات - راجع بنود WARN أعلاه
    )
    echo.
    echo   الخطوة التالية: شغّل التدريب أو قل للمساعد "ابدأ المرحلة 1"
) else (
    echo   غير جاهز - عالج بنود FAIL أعلاه أولاً
)
echo ============================================================
echo.
pause
