# who_respawns.ps1 -- identifies what keeps respawning NEXUS services.
#
# Run from the project root:
#   powershell -NoProfile -ExecutionPolicy Bypass -File scripts\who_respawns.ps1
#
# It does not stop or kill anything. Read-only diagnostics.

$ErrorActionPreference = 'SilentlyContinue'
$ports = @(3100,9000,9001,9002,9003,9004,9005,9006,9007,9008)

Write-Host '=============================================================='
Write-Host '  NEXUS - WHO IS HOLDING THE PORTS?'
Write-Host '=============================================================='
Write-Host ''

$seen = @()

foreach ($port in $ports) {
    $conns = @(Get-NetTCPConnection -State Listen -LocalPort $port)
    if ($conns.Count -eq 0) {
        Write-Host ("Port {0,-5} : free" -f $port) -ForegroundColor DarkGray
        continue
    }
    foreach ($c in $conns) {
        $proc = Get-CimInstance Win32_Process -Filter "ProcessId=$($c.OwningProcess)"
        if (-not $proc) { continue }
        $parent = Get-CimInstance Win32_Process -Filter "ProcessId=$($proc.ParentProcessId)"
        $grand = $null
        if ($parent) { $grand = Get-CimInstance Win32_Process -Filter "ProcessId=$($parent.ParentProcessId)" }

        Write-Host ("Port {0,-5} : PID {1,-6} {2}" -f $port, $c.OwningProcess, $proc.Name) -ForegroundColor Cyan
        Write-Host ("              cmd    : {0}" -f $proc.CommandLine)
        if ($parent) {
            Write-Host ("              parent : PID {0,-6} {1}" -f $parent.ProcessId, $parent.Name)
            Write-Host ("                       {0}" -f $parent.CommandLine)
        }
        if ($grand) {
            Write-Host ("              grand  : PID {0,-6} {1}" -f $grand.ProcessId, $grand.Name)
            Write-Host ("                       {0}" -f $grand.CommandLine)
        }
        Write-Host ''
        $seen += $proc.ProcessId
    }
}

Write-Host '=============================================================='
Write-Host '  SUPERVISORS RUNNING?'
Write-Host '=============================================================='
Write-Host ''

$sup = @(Get-CimInstance Win32_Process -Filter "Name='python.exe' OR Name='powershell.exe' OR Name='pwsh.exe' OR Name='cmd.exe'" |
    Where-Object {
        $_.CommandLine -match 'nexus_stack_manager|nexus_watchdog|run\.py|START-NEXUS'
    })

if ($sup.Count -eq 0) {
    Write-Host '  no supervisor-like process found' -ForegroundColor Yellow
} else {
    foreach ($s in $sup) {
        Write-Host ("  PID {0,-6} {1}" -f $s.ProcessId, $s.Name) -ForegroundColor Yellow
        Write-Host ("     {0}" -f $s.CommandLine)
        $pp = Get-CimInstance Win32_Process -Filter "ProcessId=$($s.ParentProcessId)"
        if ($pp) { Write-Host ("     parent: PID {0} {1}" -f $pp.ProcessId, $pp.Name) }
    }
}

Write-Host ''
Write-Host '=============================================================='
Write-Host '  WATCHDOG GATE FILES'
Write-Host '=============================================================='
Write-Host ''

$rt = Join-Path (Get-Location) '.nexus-runtime'
if (-not (Test-Path $rt)) {
    Write-Host '  .nexus-runtime does not exist - no managed stack has run' -ForegroundColor DarkGray
} else {
    foreach ($f in @('manager.pid','maintenance.flag','watchdog.lock','start-in-progress.flag','stop.request')) {
        $p = Join-Path $rt $f
        if (Test-Path $p) {
            $age = [int]((Get-Date) - (Get-Item $p).LastWriteTime).TotalMinutes
            Write-Host ("  PRESENT  {0,-24} age {1} min" -f $f, $age) -ForegroundColor Yellow
            if ($f -in @('manager.pid','watchdog.lock')) {
                Write-Host ("           content: {0}" -f ((Get-Content $p -Raw) -replace "`r`n",' '))
            }
        } else {
            Write-Host ("  absent   {0}" -f $f) -ForegroundColor DarkGray
        }
    }
}

Write-Host ''
Write-Host '=============================================================='
Write-Host '  HOW TO READ THIS'
Write-Host '=============================================================='
Write-Host ''
Write-Host '  * If a parent or grand parent mentions nexus_watchdog, the'
Write-Host '    watchdog loop is respawning services. Disable it by creating'
Write-Host '    the gate file, then restart by hand:'
Write-Host ''
Write-Host '        if not exist .nexus-runtime mkdir .nexus-runtime'
Write-Host '        type nul > .nexus-runtime\maintenance.flag'
Write-Host ''
Write-Host '  * If parent is a cmd.exe with START-NEXUS or run.py, you have'
Write-Host '    a leftover manual launcher window. Close that window.'
Write-Host ''
Write-Host '  * If parent is explorer.exe or a terminal, the process was'
Write-Host '    started by hand - close that terminal window.'
Write-Host ''
