$path = "\\100.114.154.50\NexusTrader\services\nexus_data\main.py"
$content = Get-Content $path
$total = $content.Count
Write-Host "Total lines: $total"
Write-Host "Looking for stream_ticks calls and tick cache logic..."
for ($i = 0; $i -lt $total; $i++) {
    $line = $content[$i]
    if ($line -match "stream_ticks|tick_cache|cache_tick|cache\.set|tick_consumer|tick_publisher|TICK_CACHE") {
        $lineNum = $i + 1
        Write-Host ("L$lineNum " + $line.Trim())
    }
}
