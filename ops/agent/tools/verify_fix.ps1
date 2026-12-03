$BASE='http://100.114.154.50'
function G($u,$t=10){ try { Invoke-RestMethod -Uri $u -TimeoutSec $t -ErrorAction Stop | ConvertTo-Json -Compress } catch { "ERR: $($_.Exception.Message)" } }

Write-Host "[1] :9000/api/system/health"
G "${BASE}:9000/api/system/health"

Write-Host "`n[2] :9001/health"
G "${BASE}:9001/health" 10

Write-Host "`n[3] :9001/api/data/ticks/XAUUSDs (with raw count)"
try {
    $r=Invoke-RestMethod "${BASE}:9001/api/data/ticks/XAUUSDs?count=10" -TimeoutSec 10 -ErrorAction Stop
    $cnt = $r.Count
    Write-Host "  count=$cnt"
    if ($r.Count -gt 0) {
        Write-Host "  first tick:"
        $r[0] | ConvertTo-Json -Depth 4 -Compress
    }
} catch {
    Write-Host "  ERR: $($_.Exception.Message)"
}

Write-Host "`n[4] :9001/api/data/symbol-spec/XAUUSDs"
G "${BASE}:9001/api/data/symbol-spec/XAUUSDs" 10

Write-Host "`n[5] :9001/api/data/journal/XAUUSDs"
G "${BASE}:9001/api/data/journal/XAUUSDs" 10
