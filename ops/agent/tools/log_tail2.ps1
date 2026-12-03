$base = '\\100.114.154.50\NexusTrader'
Get-ChildItem "$base\logs" | Select-Object Name,Length,LastWriteTime | Format-Table -AutoSize | Out-String
$log = Get-Content "$base\logs\nexus-services.log" -Tail 60 -ErrorAction SilentlyContinue
"=== LOG TAIL ==="
$log
