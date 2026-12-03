$base = '\\100.114.154.50\NexusTrader'
$log = Get-Content "$base\logs\nexus-services.log" -Tail 1500 -ErrorAction SilentlyContinue
"=== nexus-data startup markers (last boot) ==="
$log | Where-Object { $_ -match 'nexus-data' -and $_ -match 'startup|started|connected|mt5' } | Select-Object -Last 40
"=== any mt5.* events ==="
$log | Where-Object { $_ -match '"logger": "nexus_data' } | Select-Object -Last 30
