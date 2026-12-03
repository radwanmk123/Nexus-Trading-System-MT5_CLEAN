# ============================================================
# check_smb_speed.ps1  (NEXUS agent tool)
# Purpose : Measure SMB link health to the project share
#           \\100.114.154.50\NexusTrader  (D:\Nexus-Trading-System-MT5_CLEAN on rd66)
#           1) ICMP latency        2) Upload throughput   3) Download throughput
#           4) Small-file round-trip latency (worst case for many small reads)
# Safety  : Writes a temp file ONLY under ops\agent\tools\_smb_speed_test\
#           and deletes it at the end. Never touches project code/data.
# Usage   : powershell -NoProfile -ExecutionPolicy Bypass -File check_smb_speed.ps1 [-SizeMB 8]
# ============================================================
param(
    [int]$SizeMB = 8,
    [string]$Share = '\\100.114.154.50\NexusTrader'
)
$ErrorActionPreference = 'Stop'
$TestDir = Join-Path $Share 'ops\agent\tools\_smb_speed_test'
$Stamp   = (Get-Date).ToString('yyyy-MM-dd HH:mm:ss')
Write-Host "=== NEXUS SMB speed check @ $Stamp ===" -ForegroundColor Cyan
Write-Host "Share: $Share"

# --- 1) ICMP latency (5 pings) --------------------------------------------
try {
    $pings = Test-Connection -ComputerName 100.114.154.50 -Count 5 -ErrorAction Stop |
             ForEach-Object { $_.ResponseTime }
    $avg = [math]::Round(($pings | Measure-Object -Average).Average, 1)
    $min = [math]::Round(($pings | Measure-Object -Minimum).Minimum, 1)
    $max = [math]::Round(($pings | Measure-Object -Maximum).Maximum, 1)
    Write-Host ("[1] ICMP latency : min={0}ms avg={1}ms max={2}ms" -f $min, $avg, $max)
} catch {
    Write-Warning "ICMP test failed: $_"
}

# --- 2/3) Throughput up + down ---------------------------------------------
New-Item -ItemType Directory -Path $TestDir -Force | Out-Null
$localTmp = Join-Path $env:TEMP 'nexus_smb_speed_test.bin'
$bytes = New-Object byte[] ($SizeMB * 1MB)
(New-Object Random).NextBytes($bytes)
[IO.File]::WriteAllBytes($localTmp, $bytes)

$remoteFile = Join-Path $TestDir 'speed_test.bin'

$up = Measure-Command { Copy-Item $localTmp $remoteFile -Force }
$upSec   = [math]::Round($up.TotalSeconds, 3)
$upMBps  = [math]::Round($SizeMB / $upSec, 2)

$down = Measure-Command { Copy-Item $remoteFile $localTmp -Force }
$downSec  = [math]::Round($down.TotalSeconds, 3)
$downMBps = [math]::Round($SizeMB / $downSec, 2)

Write-Host ("[2] Upload   {0} MB in {1}s  -> {2} MB/s ({3} Mbps)" -f $SizeMB, $upSec, $upMBps, [math]::Round($upMBps*8,1))
Write-Host ("[3] Download {0} MB in {1}s  -> {2} MB/s ({3} Mbps)" -f $SizeMB, $downSec, $downMBps, [math]::Round($downMBps*8,1))

# --- 4) Small-file round-trip latency (3 iterations) ------------------------
$smallFile = Join-Path $TestDir 'tiny.txt'
$times = foreach ($i in 1..3) {
    Measure-Command {
        Set-Content -Path $smallFile -Value "ping $i" -Encoding ASCII
        Get-Content $smallFile | Out-Null
    } | ForEach-Object { $_.TotalMilliseconds }
}
$times = $times | ForEach-Object { [math]::Round($_, 1) }
Write-Host ("[4] Small-file round-trip : {0} ms (runs: {1})" -f (($times | Measure-Object -Average).Average), ($times -join ', '))

# --- Verdict -----------------------------------------------------------------
$verdict =
    if ($avg -lt 60 -and $downMBps -ge 20) { 'GOOD   - comfortable for agent work' }
    elseif ($downMBps -ge 5)               { 'FAIR   - usable, expect slow bulk transfers' }
    else                                   { 'POOR   - consider Tailscale/DNS fixes before heavy work' }
Write-Host "Verdict: $verdict" -ForegroundColor Yellow

# --- Cleanup -----------------------------------------------------------------
Remove-Item $TestDir -Recurse -Force
Remove-Item $localTmp -Force
Write-Host "Cleanup done (test dir + temp file removed)." -ForegroundColor Green
