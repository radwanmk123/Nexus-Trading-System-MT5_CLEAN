# check_mt5_worker.ps1 — فحص عمليات mt5_worker النشطة
# الاستخدام: powershell -NoProfile -ExecutionPolicy Bypass -File C:\check_mt5_worker.ps1

Write-Host "`n========== [1] كل عمليات Python النشطة ==========" -ForegroundColor Cyan
Get-Process python* -ErrorAction SilentlyContinue |
    Select-Object Id, ProcessName, StartTime, @{N='Uptime';E={(Get-Date) - $_.StartTime}}, CPU, WS |
    Sort-Object StartTime |
    Format-Table -AutoSize

Write-Host "`n========== [2] عمليات mt5_worker عبر WMI ==========" -ForegroundColor Cyan
try {
    # WMI للوصول لـ CommandLine (Get-Process لا يعطيها في Win10)
    Get-CimInstance Win32_Process -Filter "Name like 'python%'" -ErrorAction Stop |
        Where-Object { $_.CommandLine -and $_.CommandLine -like '*mt5_worker*' } |
        Select-Object ProcessId, ParentProcessId, CreationDate, CommandLine |
        Format-Table -AutoSize -Wrap
} catch {
    Write-Host "ERR WMI: $($_.Exception.Message)" -ForegroundColor Red
}

Write-Host "`n========== [3] عمليات nexus* (python/RUN/...) عبر WMI ==========" -ForegroundColor Cyan
try {
    $all = Get-CimInstance Win32_Process -ErrorAction Stop
    $nexus = $all | Where-Object {
        $cmd = ($_.CommandLine -as [string])
        ($cmd -like '*nexus*') -or ($cmd -like '*mt5_worker*')
    }
    if ($nexus) {
        $nexus | Select-Object ProcessId, ParentProcessId, Name, CreationDate, @{N='CmdPrefix';E={($_.CommandLine -as [string]).Substring(0,[Math]::Min(120, ($_.CommandLine -as [string]).Length))}} |
            Format-Table -AutoSize -Wrap
    } else {
        Write-Host "لا عمليات nexus* نشطة (WMI لا ترى عبر غير python؟)" -ForegroundColor Yellow
    }
} catch {
    Write-Host "ERR: $($_.Exception.Message)" -ForegroundColor Red
}

Write-Host "`n========== [4] الذيل الأخير للـ nexus-services.log لاكتشاف بقايا 'empty cache' ==========" -ForegroundColor Cyan
$logPaths = @(
    "D:\Nexus-Trading-System-MT5_CLEAN\logs\nexus-services.log",
    "D:\Nexus-Trading-System-MT5_CLEAN\nexus-services.log",
    "D:\Nexus-Trading-System-MT5_CLEAN\logs\nexus-data.log",
    "D:\Nexus-Trading-System-MT5_CLEAN\logs\services.log"
)
$found = $false
foreach ($lp in $logPaths) {
    if (Test-Path $lp) {
        Write-Host "FOUND log: $lp" -ForegroundColor Green
        $found = $true
        Get-Content $lp -Tail 60 -ErrorAction SilentlyContinue
        break
    }
}
if (-not $found) {
    Write-Host "لم أجد السجلات في المسارات المتوقعة. أدرج أدناه ما هو موجود:" -ForegroundColor Yellow
    if (Test-Path 'D:\Nexus-Trading-System-MT5_CLEAN\logs') {
        Get-ChildItem 'D:\Nexus-Trading-System-MT5_CLEAN\logs' -ErrorAction SilentlyContinue |
            Select-Object Name, Length, LastWriteTime |
            Format-Table -AutoSize
    } else {
        Write-Host "D:\Nexus-Trading-System-MT5_CLEAN\logs غير موجود."
    }
}

Write-Host "`n========== [5] grep في الكود عن 'empty cache' ==========" -ForegroundColor Cyan
try {
    Get-ChildItem 'D:\Nexus-Trading-System-MT5_CLEAN' -Recurse -Filter *.py -ErrorAction SilentlyContinue |
        Select-String -Pattern 'empty cache' -List |
        Select-Object Path, LineNumber, @{N='Snippet';E={$_.Line.Trim()}} |
        Format-Table -AutoSize -Wrap
} catch {
    Write-Host "ERR: $($_.Exception.Message)" -ForegroundColor Red
}

Write-Host "`n========== [6] أي orphan mt5_worker --session (سكربت START/STOP لما يُنظّف) ==========" -ForegroundColor Cyan
try {
    Get-CimInstance Win32_Process -Filter "Name like 'python%'" -ErrorAction Stop |
        Where-Object { $_.CommandLine -and $_.CommandLine -like '*mt5_worker*' -and $_.CommandLine -notlike '*--session*' } |
        ForEach-Object { Write-Host "ORPHAN (بدون --session): PID=$($_.ProcessId)  $($_.CommandLine)" -ForegroundColor Yellow }
    if (-not (Get-CimInstance Win32_Process -Filter "Name like 'python%'" -ErrorAction SilentlyContinue | Where-Object { $_.CommandLine -like '*mt5_worker*' -and $_.CommandLine -notlike '*--session*' })) {
        Write-Host "لا أيتام ظاهرة." -ForegroundColor Green
    }
} catch {
    Write-Host "ERR: $($_.Exception.Message)" -ForegroundColor Red
}

Write-Host "`n========== DONE ==========" -ForegroundColor Cyan
