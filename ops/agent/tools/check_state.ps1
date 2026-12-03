$BASE='http://100.114.154.50'
function G($u,$t=8){ try { Invoke-RestMethod -Uri $u -TimeoutSec $t -ErrorAction Stop | ConvertTo-Json -Compress } catch { "ERR: $($_.Exception.Message)" } }

Write-Host "[1] :9001 /health (redis state)"
G "${BASE}:9001/health"

Write-Host "`n[2] :9001 /api/data/ticks/XAUUSDs (count and sample)"
try { $r=Invoke-RestMethod "${BASE}:9001/api/data/ticks/XAUUSDs?count=5" -TimeoutSec 8 -ErrorAction Stop; "type=$($r.GetType().Name); count=$($r.Count); json=$($r|ConvertTo-Json-Depth4-Compress)" } catch { "ERR: $($_.Exception.Message)" }

Write-Host "`n[3] :9001 /api/data/ticks/XAUUSDs?source=db (from duckdb)"
try { $r=Invoke-RestMethod "${BASE}:9001/api/data/ticks/XAUUSDs?count=5&source=db" -TimeoutSec 8 -ErrorAction Stop; "type=$($r.GetType().Name); count=$($r.Count); json=$($r|ConvertTo-Json-Depth4-Compress)" } catch { "ERR: $($_.Exception.Message)" }

Write-Host "`n[4] :9001 /api/data/symbol-spec/XAUUSDs"
G "${BASE}:9001/api/data/symbol-spec/XAUUSDs"

Write-Host "`n[5] :9001 /api/data/journal/XAUUSDs"
G "${BASE}:9001/api/data/journal/XAUUSDs"
