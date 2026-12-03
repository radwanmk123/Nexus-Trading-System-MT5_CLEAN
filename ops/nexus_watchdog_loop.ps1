# حلقة مراقبة دائمة: تفحص كل 60 ثانية وتستدعي الحارس لمرة واحدة.
$ErrorActionPreference = 'SilentlyContinue'
$root = 'D:\Nexus-Trading-System-MT5_CLEAN'
$oneShot = Join-Path $root 'ops\nexus_watchdog.ps1'
while ($true) {
    try { & powershell.exe -NoProfile -ExecutionPolicy Bypass -File $oneShot | Out-Null } catch {}
    Start-Sleep -Seconds 60
}
