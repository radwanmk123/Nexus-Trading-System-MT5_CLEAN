$BASE='http://100.114.154.50'
function G($u,$t=8){ try { Invoke-RestMethod -Uri $u -TimeoutSec $t -ErrorAction Stop | ConvertTo-Json -Compress } catch { "ERR: $($_.Exception.Message)" } }

Write-Host "=== SNAPSHOT ==="
Write-Host "[1] :9000 health"
G "${BASE}:9000/api/system/health"
Write-Host "`n[2] :9001 health"
G "${BASE}:9001/health"
Write-Host "`n[3] :9001 ticks"
try { $t=Invoke-RestMethod "${BASE}:9001/api/data/ticks/XAUUSDs" -TimeoutSec 8 -ErrorAction Stop; "count=$($t.Count)" } catch { "ERR: $($_.Exception.Message)" }
Write-Host "`n[4] :9001 spec"
G "${BASE}:9001/api/data/symbol-spec/XAUUSDs"
Write-Host "`n[5] :9001 journal"
G "${BASE}:9001/api/data/journal/XAUUSDs"
