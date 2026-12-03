$path = "\\100.114.154.50\NexusTrader\services\nexus-data\main.py"
$bak = "$path.bak-test123"
Write-Host "[1] Try read main.py (target)"
try { Get-Content $path -TotalCount 3 -ErrorAction Stop | Out-String } catch { "READ ERR: $($_.Exception.Message)" }

Write-Host "`n[2] Try write a small test file"
try {
    'test' | Set-Content -Path $bak -ErrorAction Stop
    Write-Host "  WRITE OK -> $bak"
    Write-Host "[3] try delete test"
    Remove-Item -Path $bak -Force -ErrorAction Stop
    Write-Host "  DELETE OK"
} catch {
    Write-Host "  WRITE ERR: $($_.Exception.Message)"
}

Write-Host "`n[2b] Try write to logs/ subfolder"
$logTest = "\\100.114.154.50\NexusTrader\logs\health_check.txt"
try {
    'alive' | Set-Content -Path $logTest -ErrorAction Stop
    Write-Host "  WRITE LOG OK -> $logTest"
    Remove-Item -Path $logTest -Force -ErrorAction Stop
    Write-Host "  DELETE LOG OK"
} catch {
    Write-Host "  WRITE LOG ERR: $($_.Exception.Message)"
}

Write-Host "`n[3] List services/ subfolder (top-level)"
Get-ChildItem "\\100.114.154.50\NexusTrader\services" -Directory -ErrorAction SilentlyContinue | Select-Object Name | Format-Table -AutoSize | Out-Host

Write-Host "`n[4] Read 5 lines of nexus-services.log (if present)"
$log = "\\100.114.154.50\NexusTrader\logs\nexus-services.log"
if (Test-Path $log) {
    Get-Content $log -Tail 5 -ErrorAction SilentlyContinue | Out-String
    Write-Host "  and total lines"
    (Get-Content $log -ErrorAction SilentlyContinue | Measure-Object).Count
} else {
    Write-Host "  log file NOT present at expected path"
    Write-Host "  search for log files:"
    Get-ChildItem "\\100.114.154.50\NexusTrader\logs" -ErrorAction SilentlyContinue | Select-Object Name | Format-Table -AutoSize | Out-Host
}

Write-Host "`n[5] List services/nexus_data files"
Get-ChildItem "\\100.114.154.50\NexusTrader\services\nexus_data" -ErrorAction SilentlyContinue | Select-Object Name | Format-Table -AutoSize | Out-Host

Write-Host "`nDONE"
