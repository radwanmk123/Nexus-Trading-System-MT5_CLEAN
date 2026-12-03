$BASE='http://100.114.154.50'
function G($u,$t=8){ try { Invoke-RestMethod -Uri $u -TimeoutSec $t -ErrorAction Stop } catch { "ERR: $($_.Exception.Message)" } }

Write-Host "[1] :9000 /api/notifications/log"
G "${BASE}:9000/api/notifications/log" 15
Write-Host "`n[2] :9000 /api/notifications/stream (might block)"
# This may stream, so just hit it briefly
try { Invoke-WebRequest -Uri "${BASE}:9000/api/notifications/stream" -TimeoutSec 3 -Method GET -UseBasicParsing -ErrorAction Stop | Out-Null; "OK" } catch { "ERR: $($_.Exception.Message)" }

Write-Host "`n[3] :9001 /api/data/import/registry/XAUUSDs"
G "${BASE}:9001/api/data/import/registry/XAUUSDs"
Write-Host "`n[4] :9001 /api/data/subscribe (post {symbol:XAUUSDs})"
G("${BASE}:9001/api/data/subscribe")  # GET may 405

Write-Host "`n[5] :9000 openapi list of /api/notifications/*"
$open = G "${BASE}:9000/openapi.json" 20
if ($open -is [object]) {
    $open.paths.PSObject.Properties.Name | Where-Object { $_ -like '*notif*' -or $_ -like '*log*' -or $_ -like '*debug*' -or $_ -like '*trace*' } | ForEach-Object { Write-Host $_ }
}

Write-Host "`n[6] :9001 openapi list of /api/*"
$open9 = G "${BASE}:9001/openapi.json" 20
if ($open9 -is [object]) {
    $open9.paths.PSObject.Properties.Name | Where-Object { $_ -like '*log*' -or $_ -like '*debug*' -or $_ -like '*tick*' -or $_ -like '*mt5*' } | ForEach-Object { Write-Host $_ }
}
