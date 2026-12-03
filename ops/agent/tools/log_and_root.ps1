$base = '\\100.114.154.50\NexusTrader'
$log = Get-Content "$base\logs\nexus-services.log" -Tail 7580 -ErrorAction SilentlyContinue
"=== diag markers since last boot ==="
$log | Where-Object { $_ -match 'tick_poll|tick\.ingest|tick_ingest' } | Select-Object -Last 25
"=== project root ==="
Get-ChildItem $base -File | Select-Object Name,Length,LastWriteTime | Format-Table -AutoSize | Out-String -Width 200
