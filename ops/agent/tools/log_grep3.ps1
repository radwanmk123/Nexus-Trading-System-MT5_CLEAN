$base = '\\100.114.154.50\NexusTrader'
$log = Get-Content "$base\logs\nexus-services.log" -Tail 150 -ErrorAction SilentlyContinue
$log | Where-Object { $_ -match 'tick|session|stream|redis|duckdb|warn|error|Timeout|startup' } | Select-Object -Last 60
