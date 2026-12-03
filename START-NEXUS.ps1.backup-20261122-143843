[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$Runtime = Join-Path $Root '.nexus-runtime'
$Logs = Join-Path $Root 'logs'
$Python = Join-Path $Root '.venv\Scripts\python.exe'
$ManagerScript = Join-Path $Root 'nexus_stack_manager.py'
$EnvFile = Join-Path $Root '.env'
$DashboardBuild = Join-Path $Root 'dashboard\.next\BUILD_ID'
$BootstrapKeepAlive = $null

function Stop-WithMessage([string]$Message) {
    if ($BootstrapKeepAlive -and -not $BootstrapKeepAlive.HasExited) {
        Stop-Process -Id $BootstrapKeepAlive.Id -Force -ErrorAction SilentlyContinue
    }
    Write-Host "`nSTART-NEXUS: $Message" -ForegroundColor Red
    exit 1
}

Write-Host '========================================' -ForegroundColor Cyan
Write-Host '       NEXUS TRADER - START' -ForegroundColor Cyan
Write-Host '========================================' -ForegroundColor Cyan

foreach ($path in @($Python, $ManagerScript, $EnvFile, $DashboardBuild, (Join-Path $Root 'run.py'))) {
    if (-not (Test-Path $path)) { Stop-WithMessage "Required file not found: $path" }
}

$modeLine = Get-Content $EnvFile | Where-Object { $_ -match '^\s*NEXUS_TRADING_MODE\s*=' } | Select-Object -Last 1
if (-not $modeLine -or $modeLine -notmatch '^\s*NEXUS_TRADING_MODE\s*=\s*paper\s*(#.*)?$') {
    Stop-WithMessage 'The .env file must explicitly contain NEXUS_TRADING_MODE=paper. No services were started.'
}

New-Item -ItemType Directory -Force -Path $Runtime, $Logs | Out-Null

$pidFile = Join-Path $Runtime 'manager.pid'
if (Test-Path $pidFile) {
    $oldPidText = Get-Content $pidFile -ErrorAction SilentlyContinue | Select-Object -First 1
    $oldPid = 0
    if ([int]::TryParse([string]$oldPidText, [ref]$oldPid)) {
        $oldProc = Get-CimInstance Win32_Process -Filter "ProcessId=$oldPid" -ErrorAction SilentlyContinue
        if ($oldProc -and $oldProc.CommandLine -like '*nexus_stack_manager.py*') {
            Stop-WithMessage "NEXUS manager already appears to be running (PID $oldPid). Use STOP-NEXUS.ps1 first."
        }
    }
    Remove-Item $pidFile -Force -ErrorAction SilentlyContinue
}

# Redis is intentionally NOT treated as a port conflict: the managed Redis
# container may already be running with restart-policy=unless-stopped. The
# script verifies that it is Redis 7 before launching application services.
$ports = @(3100, 9000, 9001, 9002, 9003, 9004, 9005, 9006, 9007, 9008)
$occupied = @()
foreach ($port in $ports) {
    $listeners = Get-NetTCPConnection -State Listen -LocalPort $port -ErrorAction SilentlyContinue
    foreach ($listener in $listeners) {
        $proc = Get-Process -Id $listener.OwningProcess -ErrorAction SilentlyContinue
        $occupied += [pscustomobject]@{ Port = $port; PID = $listener.OwningProcess; Process = $proc.ProcessName }
    }
}
if ($occupied.Count -gt 0) {
    Write-Host 'These NEXUS application ports are already occupied:' -ForegroundColor Yellow
    $occupied | Format-Table -AutoSize
    Stop-WithMessage 'To avoid duplicate services, stop manually launched NEXUS service and Dashboard terminals first. Redis on 6379 may remain running.'
}

# Keep WSL alive during the hand-off from the bootstrap command to the manager.
# The Python manager starts its own keepalive before this temporary one is released.
Write-Host "`nStarting Ubuntu-24.04 WSL keepalive..." -ForegroundColor Cyan
try {
    $BootstrapKeepAlive = Start-Process -FilePath 'wsl.exe' -ArgumentList '-d Ubuntu-24.04 --exec sleep infinity' -WindowStyle Hidden -PassThru
    Start-Sleep -Seconds 2
} catch {
    Stop-WithMessage "Could not start WSL keepalive: $($_.Exception.Message)"
}

$drive = $Root.Substring(0, 1).ToLowerInvariant()
$linuxRoot = '/mnt/' + $drive + $Root.Substring(2).Replace('\', '/')
$bashScript = @'
set -e
# Native Redis inside WSL (outside Docker) is supported: if it already
# answers PONG, skip the Docker path entirely.
if redis-cli -h 127.0.0.1 ping 2>/dev/null | grep -q PONG; then
  echo 'PONG (native redis already running)'
  exit 0
fi
sudo systemctl start docker
if sudo docker inspect nexus-redis >/dev/null 2>&1; then
  sudo docker update --restart unless-stopped nexus-redis >/dev/null
  running=$(sudo docker inspect -f '{{.State.Running}}' nexus-redis)
  if [ "$running" != "true" ]; then sudo docker start nexus-redis >/dev/null; fi
else
  cd '__LINUX_ROOT__'
  sudo docker compose up -d redis
  sudo docker update --restart unless-stopped nexus-redis >/dev/null
fi
# docker start returns before Redis finishes loading its AOF (a cold load
# after boot takes ~15s), so wait for readiness instead of racing the ping.
for i in $(seq 1 30); do
  if out=$(sudo docker exec nexus-redis redis-cli ping 2>/dev/null) && [ "$out" = "PONG" ]; then
    echo "$out"
    exit 0
  fi
  sleep 1
done
echo 'Redis did not answer PONG within 30 seconds' >&2
exit 1
'@
# The bootstrap now runs from a file: wsl.exe re-quotes multi-line arguments
# passed inline and strips the inner double quotes, which used to reach bash
# as "[: !=: unary operator expected" and hid real failures.
$bashScript = $bashScript.Replace('__LINUX_ROOT__', $linuxRoot).Replace("`r`n", "`n")
$redisScriptWin = Join-Path $Runtime 'redis-start.sh'
[IO.File]::WriteAllText($redisScriptWin, $bashScript)
$redisScriptLinux = '/mnt/' + $drive + $redisScriptWin.Substring(2).Replace('\', '/')
Write-Host "`nStarting Docker and Redis in Ubuntu-24.04..." -ForegroundColor Cyan
& wsl.exe -d Ubuntu-24.04 --exec bash $redisScriptLinux
if ($LASTEXITCODE -ne 0) { Stop-WithMessage 'Could not start Redis in Ubuntu-24.04. Check the WSL/Docker output above.' }

Write-Host "`nChecking Redis from the Windows Python environment..." -ForegroundColor Cyan
$redisCheck = "import redis; r=redis.Redis.from_url('redis://127.0.0.1:6379', socket_connect_timeout=5, socket_timeout=5); print('REDIS_PING:', r.ping()); v=r.info('server')['redis_version']; print('REDIS_VERSION:', v); assert str(v).split('.')[0] == '7', 'Expected Redis 7'"
& $Python -c $redisCheck
if ($LASTEXITCODE -ne 0) { Stop-WithMessage 'Windows Python could not verify Redis 7 at 127.0.0.1:6379. NEXUS services were not started.' }

$managerStdout = Join-Path $Runtime 'manager-stdout.log'
$managerStderr = Join-Path $Runtime 'manager-stderr.log'
$arguments = '"' + $ManagerScript + '" serve'
try {
    $manager = Start-Process -FilePath $Python -ArgumentList $arguments -WorkingDirectory $Root -WindowStyle Hidden -PassThru -RedirectStandardOutput $managerStdout -RedirectStandardError $managerStderr
    Set-Content -Path $pidFile -Value $manager.Id -Encoding ASCII
} catch {
    Stop-WithMessage "Could not start NEXUS manager: $($_.Exception.Message)"
}

# The manager has now had time to start its own WSL keepalive.
Start-Sleep -Seconds 3
if ($BootstrapKeepAlive -and -not $BootstrapKeepAlive.HasExited) {
    Stop-Process -Id $BootstrapKeepAlive.Id -Force -ErrorAction SilentlyContinue
    $BootstrapKeepAlive = $null
}

Write-Host "`nNEXUS manager started (PID $($manager.Id)). Waiting for all nine NEXUS services and Dashboard..." -ForegroundColor Cyan
# The manager now waits up to 360s for slow services (nexus-agents) plus up
# to 75s for the dashboard; allow that whole window before declaring failure.
$deadline = (Get-Date).AddSeconds(480)
$stateFile = Join-Path $Runtime 'state.json'
$finalState = $null
while ((Get-Date) -lt $deadline) {
    Start-Sleep -Seconds 3
    $p = Get-Process -Id $manager.Id -ErrorAction SilentlyContinue
    if (-not $p) { break }
    if (Test-Path $stateFile) {
        try { $finalState = Get-Content $stateFile -Raw | ConvertFrom-Json } catch { }
        if ($finalState -and $finalState.status -in @('running', 'degraded', 'error')) { break }
    }
}

if (-not $finalState) {
    Write-Host 'Manager has not published a final startup state yet. Check logs in .nexus-runtime and logs.' -ForegroundColor Yellow
    exit 1
}

# The manager's live recheck promotes services that were still loading when
# the first snapshot was written (every 30s). Give it a bounded grace period
# so this report reflects the stack as it is now, not the first measurement.
if ($finalState.status -eq 'degraded') {
    Write-Host 'Some services were still starting at first measurement; watching for up to 150 more seconds...' -ForegroundColor Yellow
    $graceDeadline = (Get-Date).AddSeconds(150)
    while ((Get-Date) -lt $graceDeadline) {
        Start-Sleep -Seconds 5
        try { $newState = Get-Content $stateFile -Raw | ConvertFrom-Json } catch { $newState = $null }
        if ($newState -and $newState.status -in @('running', 'error')) { $finalState = $newState; break }
        if (-not (Get-Process -Id $manager.Id -ErrorAction SilentlyContinue)) { break }
    }
}

$stateColor = if ($finalState.status -eq 'running') { 'Green' } else { 'Yellow' }
Write-Host "`nNEXUS startup state: $($finalState.status)" -ForegroundColor $stateColor
if ($finalState.services) { $finalState.services | Format-List }
Write-Host 'Dashboard: http://127.0.0.1:3100'
Write-Host 'API health: http://127.0.0.1:9000/health'
Write-Host 'ML health: http://127.0.0.1:9003/health'
Write-Host 'Data health: http://127.0.0.1:9001/health'
Write-Host 'Features health: http://127.0.0.1:9002/health'
Write-Host 'ML health: http://127.0.0.1:9003/health'
Write-Host 'Agents health: http://127.0.0.1:9004/health'
Write-Host 'News health: http://127.0.0.1:9005/health'
Write-Host 'Risk health: http://127.0.0.1:9006/health'
Write-Host 'Executor health: http://127.0.0.1:9007/health'
Write-Host 'Monitor health: http://127.0.0.1:9008/health'
Write-Host "Logs: $Logs"
Write-Host "`nTrading mode is PAPER. Use STOP-NEXUS.bat for a managed shutdown." -ForegroundColor Green
try { Start-Process 'http://127.0.0.1:3100' } catch { Write-Host 'Open http://127.0.0.1:3100 in your browser.' -ForegroundColor Yellow }
