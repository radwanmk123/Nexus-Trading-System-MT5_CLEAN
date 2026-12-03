$BASE='http://100.114.154.50'
Write-Host "[1] :9001 /health"
try { $h=Invoke-RestMethod "${BASE}:9001/health" -TimeoutSec 10; $h | ConvertTo-Json -Compress } catch { "ERR: $($_.Exception.Message)" }

Write-Host "`n[2] :9001 /api/data/ticks/XAUUSDs count"
try { $t=Invoke-RestMethod "${BASE}:9001/api/data/ticks/XAUUSDs" -TimeoutSec 10; "count=$($t.Count)" } catch { "ERR: $($_.Exception.Message)" }

Write-Host "`n[3] :9001 /api/data/symbol-spec/XAUUSDs"
try { $s=Invoke-RestMethod "${BASE}:9001/api/data/symbol-spec/XAUUSDs" -TimeoutSec 10; "bid=$($s.bid) ask=$($s.ask) spread=$($s.spread)" } catch { "ERR: $($_.Exception.Message)" }

Write-Host "`n[4] :9000 nexus-data in /api/system/health"
try {
    $sx=Invoke-RestMethod "${BASE}:9000/api/system/health" -TimeoutSec 10
    if ($sx -isnot [array]) { $sx = @($sx) }
    $sx | Where-Object { $_.service_name -eq 'nexus-data' } | Select-Object service_name,status,last_heartbeat | Format-Table -AutoSize
} catch { "ERR: $($_.Exception.Message)" }

Write-Host "`n[5] :9001 /api/data/journal/XAUUSDs"
try { $j=Invoke-RestMethod "${BASE}:9001/api/data/journal/XAUUSDs" -TimeoutSec 10; "OK; count=$((@($j)).Count)" } catch { "ERR: $($_.Exception.Message)" }
