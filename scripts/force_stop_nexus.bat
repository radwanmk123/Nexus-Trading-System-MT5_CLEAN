@echo off
rem ================================================================
rem   NEXUS FORCE STOP  -  stop services started manually
rem
rem   The bundled STOP-NEXUS.bat only stops a stack launched by
rem   START-NEXUS.bat (it needs .nexus-runtime\manager.pid).
rem   If you started the services from separate terminal windows or
rem   with run.py, STOP-NEXUS.bat cannot see them and exits with
rem   exit 1 while the eight python services keep the ports open.
rem
rem   This script kills ONLY python processes that LISTEN on the
rem   nine NEXUS application ports. It never touches python.exe
rem   processes that hold other ports, and it never touches Redis.
rem ================================================================
setlocal enabledelayedexpansion
chcp 65001 >nul

set PORTS=3100 9000 9001 9002 9003 9004 9005 9006 9007 9008

echo ================================================================
echo    NEXUS - FORCE STOP (manually launched services)
echo ================================================================
echo.

echo [1/3] Python PIDs listening on NEXUS ports
set FOUND=0
for %%P in (%PORTS%) do (
  for /f "tokens=5" %%X in ('netstat -ano ^| findstr /R /C:":%%P .*LISTENING"') do (
    set PID=%%X
    set PROC=
    for /f "tokens=1" %%N in ('tasklist /FI "PID eq !PID!" /NH /FO TABLE 2^>nul') do (
      if "!PROC!"=="" set PROC=%%N
    )
    if /I "!PROC!"=="python.exe" (
      echo       port %%P  -^>  python.exe  PID !PID!
      set FOUND=1
      taskkill /F /PID !PID! >nul 2>&1
      if errorlevel 1 (
        echo            could not kill PID !PID!
      ) else (
        echo            killed
      )
    ) else (
      echo       port %%P  -^>  !PROC!  PID !PID!  ^(NOT python - left alone^)
    )
  )
)

if "!FOUND!"=="0" (
  echo       nothing to stop - no python process is holding a NEXUS port
)
echo.

echo [2/3] Waiting for ports to be released
timeout /t 3 /nobreak >nul
set STILL=0
for %%P in (%PORTS%) do (
  netstat -ano | findstr /R /C:":%%P .*LISTENING" >nul && set STILL=1
)
if "!STILL!"=="1" (
  echo       WARNING: some ports are still occupied
  echo       run: netstat -ano ^| findstr /R /C:":9003 .*LISTENING"
) else (
  echo       all NEXUS ports are free
)
echo.

echo [3/3] Removing the stale manager marker
if exist .nexus-runtime\manager.pid (
  del /q .nexus-runtime\manager.pid
  echo       removed .nexus-runtime\manager.pid
) else (
  echo       no manager.pid present
)
echo.

echo ================================================================
echo    DONE. Now start the stack with:
echo      START-NEXUS.bat
echo.
echo    Starting the stack THIS WAY is what makes STOP-NEXUS.bat
echo    work next time - it writes the manager PID file.
echo ================================================================
echo.
pause
