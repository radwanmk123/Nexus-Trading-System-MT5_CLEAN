# quick_i023_safe_recover.ps1
# 1) اقتل أي orphan mt5_worker (بدون --session)
# 2) أعد تشغيل nexus-data (:9001) عبر السكربت الرسمي
# 3) تحقق ذاتيًا عبر HTTP إن الخدمة عادت

Write-Host "=== [1] قتل أيتام mt5_worker بدون --session ===" -ForegroundColor Yellow
Get-CimInstance Win32_Process -Filter "Name like 'python%'" -ErrorAction SilentlyContinue | Where-Object {
    $_.CommandLine -like '*mt5_worker*' -and $_.CommandLine -notlike '*--session*'
} | ForEach-Object {
    Write-Host "Killing ORPHAN PID=$($_.ProcessId)  $($_.CommandLine)" -ForegroundColor Red
    Stop-Process -Id $_.ProcessId -Force
}

Write-Host "`n=== [2] إعادة تشغيل nexus-data (:9001) ===" -ForegroundColor Yellow
$ps1 = "D:\Nexus-Trading-System-MT5_CLEAN\restart_nexus_service.ps1"
if (Test-Path $ps1) {
    powershell -NoProfile -ExecutionPolicy Bypass -File $ps1 -Port 9001
} else {
    Write-Host "SKRIP غير موجود في $ps1" -ForegroundColor Red
    exit 1
}

Write-Host "`n=== [3] انتظار 45s للتحقق ===" -ForegroundColor Yellow
Start-Sleep -Seconds 45

Write-Host "`n=== [4] تحقق HTTP من rd66 جهة المستخدم ===" -ForegroundColor Cyan
try {
    $h = Invoke-RestMethod -Uri 'http://localhost:9001/health' -TimeoutSec 10
    Write-Host "  /health => $($h | ConvertTo-Json -Compress)"
} catch {
    Write-Host "  /health ERR: $($_.Exception.Message)" -ForegroundColor Red
}
try {
    $t = Invoke-RestMethod -Uri 'http://localhost:9001/api/data/ticks/XAUUSDs' -TimeoutSec 10
    Write-Host "  ticks count => $($t.Count)"
} catch {
    Write-Host "  ticks ERR: $($_.Exception.Message)" -ForegroundColor Red
}
try {
    $s = Invoke-RestMethod -Uri 'http://localhost:9001/api/data/symbol-spec/XAUUSDs' -TimeoutSec 10
    Write-Host "  bid=$($s.bid)  ask=$($s.ask)  spread=$($s.spread)"
} catch {
    Write-Host "  symbol-spec ERR: $($_.Exception.Message)" -ForegroundColor Red
}

Write-Host "`n=== DONE ===" -ForegroundColor Cyan
