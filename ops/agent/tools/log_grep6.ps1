$base = '\\100.114.154.50\NexusTrader'
$log = Get-Content "$base\logs\nexus-services.log" -Tail 3000 -ErrorAction SilentlyContinue
"=== startup.* events ==="
$log | Where-Object { $_ -match '"event": "startup' } | Select-Object -Last 30
"=== mt5 connect/ping events ==="
$log | Where-Object { $_ -match 'mt5_connect|mt5\.ping|mt5\.init|mt5_session|worker' -and $_ -match 'nexus-data' } | Select-Object -Last 20
