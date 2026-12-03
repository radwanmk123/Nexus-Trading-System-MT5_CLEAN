$path = "\\100.114.154.50\NexusTrader\services\nexus_data\mt5_connector.py"
$content = Get-Content $path
$total = $content.Count
$targets = @("_get_tick_via_session","_start_tick_session","_stop_session","_resolve_symbol","resolve_symbol")
for ($i = 0; $i -lt $total; $i++) {
    foreach ($t in $targets) {
        if ($content[$i] -match "def $t|async def $t") {
            $j = $i + 1
            ${line} = "  L$j`: $($content[$i].Trim())"
            Write-Host ${line}
            $stopAt = [Math]::Min($total, $i + 12)
            for ($k = $i; $k -lt $stopAt; $k++) {
                $kn = $k + 1
                Write-Host ("    L$kn " + $content[$k])
            }
            Write-Host ""
        }
    }
}

# Now search for STREAM_SYMBOLS in main.py
$path2 = "\\100.114.154.50\NexusTrader\services\nexus_data\main.py"
$content2 = Get-Content $path2
Write-Host "=== STREAM_SYMBOLS in main.py ==="
for ($i = 0; $i -lt $content2.Count; $i++) {
    if ($content2[$i] -match "STREAM_SYMBOLS|XAUUSD|^symbol") {
        $j = $i + 1
        Write-Host ("  L$j " + $content2[$i])
    }
}
