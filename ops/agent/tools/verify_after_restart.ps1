$BASE='http://100.114.154.50'
function G($u,$t=8){ try { Invoke-RestMethod -Uri $u -TimeoutSec $t -ErrorAction Stop | ConvertTo-Json -Compress } catch { "ERR" } }

Write-Host "[1] :9001/health"
G "${BASE}:9001/health" 10
Write-Host "`n[2] :9000/api/system/health nexus-data"
G "${BASE}:9000/api/system/health" 10
Write-Host "`n[3] ticks count"
try { (Invoke-RestMethod "${BASE}:9001/api/data/ticks/XAUUSDs?count=5" -TimeoutSec 10).Count } catch { "ERR" }
Write-Host "`n[4] symbol-spec"
G "${BASE}:9001/api/data/symbol-spec/XAUUSDs" 10
