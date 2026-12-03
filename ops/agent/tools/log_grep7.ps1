$base = '\\100.114.154.50\NexusTrader'
$log = Get-Content "$base\logs\nexus-services.log" -Tail 7580 -ErrorAction SilentlyContinue
"=== stream_tick_error / timeout / session events (all) ==="
$log | Where-Object { $_ -match 'stream_tick_error|tick_session_timeout|tick_session_died|tick_session_started|session_bad|mt5\.stream' } | Select-Object -First 40
"=== nexus_data.mt5 logger events ==="
$log | Where-Object { $_ -match '"logger": "nexus_data\.mt5"' } | Select-Object -First 30
"=== _on_tick / cache errors ==="
$log | Where-Object { $_ -match 'on_tick|cache_tick|tick_cache|TICK_STREAM|tick_stream' } | Select-Object -First 20
