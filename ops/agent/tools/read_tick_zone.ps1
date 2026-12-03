$path = "\\100.114.154.50\NexusTrader\services\nexus_data\main.py"
$content = Get-Content $path
$total = $content.Count
Write-Host "Total lines: $total"

Write-Host "`n=== Section L70-L160 (TickCache class + cache_tick call site) ==="
for ($i = 69; $i -lt 160; $i++) {
    $lineNum = $i + 1
    Write-Host ("L$lineNum " + $content[$i])
}

Write-Host "`n=== Section L500-L520 (stream_ticks call) ==="
for ($i = 499; $i -lt 520; $i++) {
    $lineNum = $i + 1
    Write-Host ("L$lineNum " + $content[$i])
}

Write-Host "`n=== Section L1000-L1015 (endpoint handler) ==="
for ($i = 999; $i -lt 1015; $i++) {
    $lineNum = $i + 1
    Write-Host ("L$lineNum " + $content[$i])
}
