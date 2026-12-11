# ops\start_ollama_hidden.ps1 — start the portable Ollama server at logon.
#
# Why this file exists
# --------------------
# The LLM debate layer (nexus-agents) needs the local Ollama server on
# 127.0.0.1:11434. 2026-12-10: the scheduled task `OllamaServe` was found
# **Disabled**, so after every reboot / logon the server stayed down and every
# agent logged `Connection error` / `[LLM unavailable]` while silently falling
# back to heuristics.
#
# `schtasks /Change /ENABLE` needs elevation on this box (exit 1, no message),
# so the fix uses the same mechanism as the Nexus watchdog: an HKCU Run entry
# pointing at this hidden launcher.
#
# It never starts a second copy — D:\Ollama\start_ollama.cmd checks the port
# first and exits 0 when 11434 is already listening.

$ErrorActionPreference = 'SilentlyContinue'
$launcher = 'D:\Ollama\start_ollama.cmd'
$log      = 'D:\Ollama\ollama_autostart.log'

if (-not (Test-Path -LiteralPath $launcher)) {
    Add-Content -Path $log -Value "[$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')] [ERROR] launcher missing: $launcher"
    exit 1
}

# Already up? Nothing to do.
$up = Get-NetTCPConnection -State Listen -LocalPort 11434 -ErrorAction SilentlyContinue
if ($up) {
    Add-Content -Path $log -Value "[$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')] [SKIP] 11434 already listening"
    exit 0
}

Add-Content -Path $log -Value "[$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')] [START] $launcher"
Start-Process -FilePath 'cmd.exe' -ArgumentList '/c', "`"$launcher`"" -WindowStyle Hidden
exit 0
