# Nexus watchdog — Task-Scheduler/WMI independent of the OpenCode shell.
# Checks trading-critical services over HTTP; performs a managed STOP->START
# only after positive confirmation that the old stack is gone.
# PAPER/demo only; no data is deleted.
$ErrorActionPreference = 'SilentlyContinue'
$Root        = 'D:\Nexus-Trading-System-MT5_CLEAN'
$Runtime     = Join-Path $Root '.nexus-runtime'
$State       = Join-Path $Runtime 'state.json'
$Lock        = Join-Path $Runtime 'watchdog.lock'
$Maintenance = Join-Path $Runtime 'maintenance.flag'
$StartMarker = Join-Path $Runtime 'start-in-progress.flag'
$HealthState = Join-Path $Runtime 'watchdog-downset.txt'
$FailLog     = Join-Path $Runtime 'watchdog-failures.log'

if (Test-Path $Maintenance) { exit 0 }

# 2026-12-01: a cold START-NEXUS.ps1 can need >10 minutes before port 3100
# and the nine service ports answer. The old watchdog released its short lock
# immediately after Start-Process, so the next 60s tick launched a SECOND
# manager while the first one was still booting. Two nexus-data processes then
# fought over the DuckDB write lock and both hung. A fresh start marker blocks
# duplicate launches for 15 minutes; a stale one is discarded so recovery is
# still possible if the first attempt truly failed.
if (Test-Path $StartMarker) {
    $markerAge = (Get-Date) - (Get-Item $StartMarker).LastWriteTime
    if ($markerAge -lt [timespan]::FromMinutes(15)) { exit 0 }
    Remove-Item $StartMarker -Force -ErrorAction SilentlyContinue
}

# Short lock only for one recovery attempt; released in finally.
New-Item -ItemType Directory -Force -Path $Runtime | Out-Null
if (Test-Path $Lock) {
    if ((Get-Date) - (Get-Item $Lock).LastWriteTime -lt [timespan]::FromMinutes(6)) { exit 0 }
}

function Test-Health([int]$Port) {
    try {
        # The Next.js production dashboard has no /health route; it returns
        # 307 on /. Checking :3100/health always yielded 404 -> "down".
        $uri = if ($Port -eq 3100) { "http://127.0.0.1:$Port/" } else { "http://127.0.0.1:$Port/health" }
        $r = Invoke-WebRequest -Uri $uri -TimeoutSec 5 -UseBasicParsing -MaximumRedirection 0
        return ($r.StatusCode -ge 200 -and $r.StatusCode -lt 400)
    } catch { return $false }
}

# A recently starting/degraded stack gets >10 min to finish (ML/agents load slowly).
if (Test-Path $State) {
    try {
        $s = Get-Content $State -Raw | ConvertFrom-Json
        if ($s.status -in @('starting','degraded','stopping') -and $s.updated_at) {
            $t = [datetime]::Parse($s.updated_at)
            if ((Get-Date) - $t -lt [timespan]::FromMinutes(11)) { exit 0 }
        }
    } catch {}
}

$critical = @(9000,9001,9002,9003,9004,9005,9006,9007,9008,3100)
$down = @($critical | Where-Object { -not (Test-Health $_) })
$currentDown = ($down -join ',')
$prevDown = ''
if (Test-Path $HealthState) { $prevDown = (Get-Content $HealthState -Raw -ErrorAction SilentlyContinue).Trim() }
Set-Content -Path $HealthState -Value $currentDown -Encoding ASCII

if ($down.Count -eq 0) {
    # Stack is healthy: clear any marker left by the successful launch.
    Remove-Item $StartMarker -Force -ErrorAction SilentlyContinue
    exit 0
}
# 2026-12-01: under heavy load a single 5s probe can time out and the old
# watchdog tore down a perfectly good stack over one false negative. Require
# the SAME down set on two consecutive 60s ticks before any STOP->START.
if ($currentDown -ne $prevDown) { exit 0 }

Set-Content -Path $Lock -Value (Get-Date -Format o)
$launched = $false
try {
    $mgr = @(Get-CimInstance Win32_Process -Filter "Name='python.exe'" -ErrorAction SilentlyContinue |
        Where-Object { $_.CommandLine -like '*nexus_stack_manager.py*' })
    if ($mgr.Count -gt 0) {
        # A live manager can still recover its own children; avoid racing it.
        & powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $Root 'STOP-NEXUS.ps1') | Out-Null
        Start-Sleep -Seconds 10
        $still = @(Get-CimInstance Win32_Process -Filter "Name='python.exe'" -ErrorAction SilentlyContinue |
            Where-Object { $_.CommandLine -like '*nexus_stack_manager.py*' })
        if ($still.Count -gt 0) {
            Add-Content -Path $FailLog -Value "$(Get-Date -Format o) manager still alive after STOP"
            exit 1
        }
    }
    # Write the marker BEFORE launching so the next 60s tick cannot slip in
    # between Start-Process and the marker write.
    Set-Content -Path $StartMarker -Value (Get-Date -Format o)
    Start-Process -FilePath 'powershell.exe' -ArgumentList @(
        '-NoProfile','-ExecutionPolicy','Bypass','-File',(Join-Path $Root 'START-NEXUS.ps1')
    ) -WorkingDirectory $Root -WindowStyle Hidden | Out-Null
    $launched = $true
    # 'launched' not 'restarted': Start-Process is async; verify health later.
    Add-Content -Path $FailLog -Value "$(Get-Date -Format o) launched; down=$($down -join ',')"
} finally {
    if (-not $launched) {
        # STOP failed or Start-Process threw: do not leave a marker that would
        # suppress a legitimate retry for 15 minutes.
        Remove-Item $StartMarker -Force -ErrorAction SilentlyContinue
    }
    Remove-Item $Lock -Force -ErrorAction SilentlyContinue
}
