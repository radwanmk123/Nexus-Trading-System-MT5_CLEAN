$base = '\\100.114.154.50\NexusTrader'
$log = Get-Content "$base\logs\nexus-services.log" -Tail 7580 -ErrorAction SilentlyContinue
"=== tick_ingest_error events ==="
$log | Where-Object { $_ -match 'tick_ingest' } | Select-Object -First 30
"=== any exc_info errors from nexus-data after boot (14:00+) ==="
$log | Where-Object { $_ -match 'nexus-data' -and $_ -match '"level": "error"' } | Select-Object -Last 30
