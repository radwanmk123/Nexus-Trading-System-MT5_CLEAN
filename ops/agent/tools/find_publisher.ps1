$path = "\\100.114.154.50\NexusTrader\services\nexus_data\mt5_connector.py"
$content = Get-Content $path
$patterns = @("stream_ticks", "publish.tick", "tick.session", "empty.*cache", "publish_to_redis", "cache_tick", "tick.*ok", "ticks ok")
$lineCount = $content.Count
Write-Host "Total lines: $lineCount"
for ($i = 0; $i -lt $lineCount; $i++) {
    $line = $content[$i]
    foreach ($p in $patterns) {
        if ($line -match $p) {
            $lineNum = $i + 1
            Write-Host "  L$lineNum [$p] $($line.Trim())"
            break
        }
    }
}
