$ErrorActionPreference = 'Continue'
$BASE = 'http://100.114.154.50'

function Safe-Get($path, $port=9000) {
    try {
        $r = Invoke-RestMethod -Uri "${BASE}:${port}${path}" -TimeoutSec 15 -ErrorAction Stop
        return @{ ok=$true; data=$r }
    } catch {
        return @{ ok=$false; err=$_.Exception.Message; status=$_.Exception.Response.StatusCode.value__ }
    }
}

Write-Host "`n===== :9006 /api/risk/status (I-007 daily counter, day_start, daily_pnl) ====="
$r1 = Safe-Get '/api/risk/status' 9006
if ($r1.ok) { $r1.data | ConvertTo-Json -Depth 6 }
else { Write-Host "ERR: $($r1.err) status=$($r1.status)" }

Write-Host "`n===== :9000 /api/risk/status (gateway view of risk) ====="
$r2 = Safe-Get '/api/risk/status' 9000
if ($r2.ok) { $r2.data | ConvertTo-Json -Depth 6 }
else { Write-Host "ERR: $($r2.err) status=$($r2.status)" }

Write-Host "`n===== :9000 /api/performance/daily ====="
$r3 = Safe-Get '/api/performance/daily' 9000
if ($r3.ok) { $r3.data | ConvertTo-Json -Depth 6 }
else { Write-Host "ERR: $($r3.err)" }

Write-Host "`n===== :9000 /api/system/health ====="
$r4 = Safe-Get '/api/system/health' 9000
if ($r4.ok) { $r4.data | ConvertTo-Json -Depth 6 }
else { Write-Host "ERR: $($r4.err)" }

Write-Host "`n===== :9000 /api/positions (current paper positions) ====="
$r5 = Safe-Get '/api/positions' 9000
if ($r5.ok) { $r5.data | ConvertTo-Json -Depth 8 }
else { Write-Host "ERR: $($r5.err)" }

Write-Host "`n===== :9000 /api/system/mode ====="
$r6 = Safe-Get '/api/system/mode' 9000
if ($r6.ok) { $r6.data | ConvertTo-Json -Depth 4 }
else { Write-Host "ERR: $($r6.err)" }

Write-Host "`n===== :9007 nexus-executor /api/executor/positions ====="
$r7 = Safe-Get '/api/executor/positions' 9007
if ($r7.ok) { $r7.data | ConvertTo-Json -Depth 8 }
else { Write-Host "ERR: $($r7.err)" }

Write-Host "`n===== :9007 POST /api/executor/order schema ====="
try {
    $oaRaw = Invoke-RestMethod -Uri "${BASE}:9007/openapi.json" -TimeoutSec 15 -ErrorAction Stop
    $opOrder = $oaRaw.paths.'/api/executor/order'.post
    Write-Host "summary: $($opOrder.summary)"
    Write-Host "operationId: $($opOrder.operationId)"
    Write-Host "requestBody:"
    $opOrder.requestBody | ConvertTo-Json -Depth 6
    Write-Host "responses codes: $(($opOrder.responses.PSObject.Properties.Name) -join ', ')"
    Write-Host "parameters: $(($opOrder.parameters | ConvertTo-Json -Depth 4 -Compress))"
    Write-Host "---"
    # Print the schemas inline because we lose depth
    $oaRaw | ConvertTo-Json -Depth 12 | Out-File -FilePath C:\Users\RDP\scratch\executor_openapi_full.json -Encoding utf8
    Write-Host "Full openapi.json for :9007 saved to: C:\Users\RDP\scratch\executor_openapi_full.json"
} catch {
    Write-Host "ERR: $($_.Exception.Message)"
}
