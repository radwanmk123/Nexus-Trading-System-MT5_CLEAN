$BASE='http://100.114.154.50'
function G($u,$t=8){ try { Invoke-RestMethod -Uri $u -TimeoutSec $t -ErrorAction Stop | ConvertTo-Json -Depth 6 -Compress } catch { "ERR: " + $_.Exception.Message } }

Write-Host "=== SNAPSHOT NOW ==="
Write-Host "[1] :9000 /api/system/health"
G "${BASE}:9000/api/system/health"

Write-Host "`n[2] :9001 /health (nexus-data)"
G "${BASE}:9001/health"

Write-Host "`n[3] :9001 /api/data/ticks/XAUUSDs (count)"
try { $t=Invoke-RestMethod "${BASE}:9001/api/data/ticks/XAUUSDs" -TimeoutSec 8 -ErrorAction Stop; "count=$($t.Count)" } catch { "ERR: $($_.Exception.Message)" }

Write-Host "`n[4] :9007 /api/risk/status (gateway)"
G "${BASE}:9006/api/risk/status"

Write-Host "`n[5] :9000 /api/performance/daily"
G "${BASE}:9000/api/performance/daily"

Write-Host "`n[6] :9000 /api/positions"
G "${BASE}:9000/api/positions"

Write-Host "`n[7] :9007 /api/executor/positions"
G "${BASE}:9007/api/executor/positions"

Write-Host "`n=== DONE ==="
