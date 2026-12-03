# kill_nexus_duplicates.ps1 - remove duplicate nexus python processes, keep ONE stack manager
$ErrorActionPreference='SilentlyContinue'

# 1) Find all nexus_stack_manager 'serve' processes (the supervisors)
$managers = Get-CimInstance Win32_Process -Filter "Name='python.exe'" |
    Where-Object { $_.CommandLine -like '*nexus_stack_manager.py serve*' }
Write-Host "Found nexus_stack_manager 'serve' processes: $($managers.Count)" -ForegroundColor Cyan
foreach ($m in $managers) {
    $tag = if ($m.CommandLine -like '*.venv*') {'.venv'} else {'uv'}
    Write-Host "  PID=$($m.ProcessId) [$tag] $($m.CommandLine.Substring(0, [Math]::Min(110, $m.CommandLine.Length)))"
}

# Choose which manager to KEEP (prefer .venv, fallback to first found)
$keepPID = $null
foreach ($m in $managers) {
    if ($m.CommandLine -like '*.venv*') { $keepPID = $m.ProcessId; break }
}
if (-not $keepPID -and $managers.Count -gt 0) { $keepPID = $managers[0].ProcessId }
if (-not $keepPID) {
    Write-Host "No nexus_stack_manager found. Aborting." -ForegroundColor Red; exit 1
}
Write-Host "`nKeeping manager PID=$keepPID" -ForegroundColor Green

# 2) Find all nexus-related python processes to KILL (everything except the keepPID)
$victims = Get-CimInstance Win32_Process -Filter "Name='python.exe'" |
    Where-Object {
        $cl = $_.CommandLine -as [string]
        ($cl -like '*nexus*' -or $cl -like '*XAUUSDS*') -and ($_.ProcessId -ne $keepPID)
    }
Write-Host "Victims to kill: $($victims.Count)" -ForegroundColor Yellow
$byKind = @{ services=0; workers=0; runners=0; others=0 }
foreach ($v in $victims) {
    $cl = $v.CommandLine -as [string]
    $kind = 'others'
    if ($cl -like '*mt5_worker*') { $kind = 'workers' }
    elseif ($cl -like '*uvicorn services.*') { $kind = 'services' }
    elseif ($cl -like '*run.py*') { $kind = 'runners' }
    $byKind[$kind]++
    Write-Host "  [$kind] PID=$($v.ProcessId) $($cl.Substring(0,[Math]::Min(120, $cl.Length)))" -ForegroundColor DarkYellow
}

# Sanity: confirm before killing
Write-Host "`nTypes breakdown:"
foreach ($k in $byKind.Keys) { Write-Host "  $k = $($byKind[$k])" }

Write-Host "`nKilling now..." -ForegroundColor Red
foreach ($v in $victims) {
    try { Stop-Process -Id $v.ProcessId -Force } catch {}
    Write-Host "  STOP -> PID=$($v.ProcessId)"
}

Start-Sleep -Seconds 3

# 3) Verify what's left
Write-Host "`n=== VERIFY (after kill) ===" -ForegroundColor Cyan
$left = Get-CimInstance Win32_Process -Filter "Name='python.exe'" |
    Where-Object {
        $cl = $_.CommandLine -as [string]
        $cl -like '*nexus*' -or $cl -like '*XAUUSDS*'
    }
Write-Host "Remaining nexus/XAUUSDS-related python processes: $($left.Count)"
foreach ($p in $left) {
    $cl = $p.CommandLine -as [string]
    Write-Host "  PID=$($p.ProcessId) $($cl.Substring(0,[Math]::Min(120, $cl.Length)))"
}

Write-Host "`n=== DONE ===" -ForegroundColor Cyan
