$base = '\\100.114.154.50\NexusTrader'
$log = Get-Content "$base\logs\nexus-services.log" -Tail 800 -ErrorAction SilentlyContinue
"=== tick session / streaming markers ==="
$log | Where-Object { $_ -match 'tick_session|mt5_streaming|stream_tick|startup\.mt5|tick_stream|subscribe' } | Select-Object -Last 40
"=== redis timeout / publish errors ==="
$log | Where-Object { $_ -match 'TimeoutError|timeout reading|publish|TickStream|cache_tick' } | Select-Object -Last 25
