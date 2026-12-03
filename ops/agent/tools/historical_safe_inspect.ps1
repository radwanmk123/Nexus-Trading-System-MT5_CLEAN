$BASE = 'http://100.114.154.50'

function Safe-Get($path, $port=9000) {
    try {
        $r = Invoke-RestMethod -Uri "${BASE}:${port}${path}" -TimeoutSec 15 -ErrorAction Stop
        return @{ ok=$true; data=$r }
    } catch {
        return @{ ok=$false; err=$_.Exception.Message; status=$_.Exception.Response.StatusCode.value__ }
    }
}

Write-Host "`n===== :9000 /api/capabilities ====="
$r = Safe-Get '/api/capabilities' 9000
if ($r.ok) { $r.data | ConvertTo-Json -Depth 6 }
else { Write-Host "ERR: $($r.err)" }

Write-Host "`n===== :9000 /api/trades (recent) ====="
$r = Safe-Get '/api/trades' 9000
if ($r.ok) {
    $trades = $r.data
    if ($trades -is [array]) { $trades = $trades | Select-Object -First 5 }
    elseif ($trades.trades) { $trades = $trades.trades | Select-Object -First 5 }
    elseif ($trades.Count) { $trades = $trades | Select-Object -First 5 }
    $trades | ConvertTo-Json -Depth 8
} else { Write-Host "ERR: $($r.err)" }

Write-Host "`n===== :9003 /api/traders/signals/recent/xgboost (last 5) ====="
$models = @('xgboost','lgbm_regime','lstm')
foreach ($m in $models) {
    $url = "/api/traders/signals/recent/$m"
    $r = Safe-Get $url 9003
    Write-Host "----- $m -----"
    if ($r.ok) {
        if ($r.data -is [array]) { $r.data | Select-Object -First 3 | ConvertTo-Json -Depth 6 }
        else { $r.data | ConvertTo-Json -Depth 6 }
    } else { Write-Host "ERR: $($r.err)" }
}

Write-Host "`n===== :9001 /api/data/symbol-spec/XAUUSD ====="
$r = Safe-Get '/api/data/symbol-spec/XAUUSD' 9001
if ($r.ok) { $r.data | ConvertTo-Json -Depth 6 }
else { Write-Host "ERR: $($r.err)" }

# Try XAUUSDs alias
Write-Host "`n===== :9001 /api/data/symbol-spec/XAUUSDs ====="
$r = Safe-Get '/api/data/symbol-spec/XAUUSDs' 9001
if ($r.ok) { $r.data | ConvertTo-Json -Depth 6 }
else { Write-Host "ERR: $($r.err)" }

Write-Host "`n===== :9001 /api/data/ticks/XAUUSD (last) ====="
$r = Safe-Get '/api/data/ticks/XAUUSD' 9001
if ($r.ok) {
    $td = $r.data
    if ($td -is [array]) { $td = $td | Select-Object -Last 3 }
    elseif ($td.ticks) { $td = $td.ticks | Select-Object -Last 3 }
    $td | ConvertTo-Json -Depth 6
} else { Write-Host "ERR: $($r.err)" }

Write-Host "`n===== :9001 /api/data/ticks/XAUUSDs (last) ====="
$r = Safe-Get '/api/data/ticks/XAUUSDs' 9001
if ($r.ok) {
    $td = $r.data
    if ($td -is [array]) { $td = $td | Select-Object -Last 3 }
    elseif ($td.ticks) { $td = $td.ticks | Select-Object -Last 3 }
    $td | ConvertTo-Json -Depth 6
} else { Write-Host "ERR: $($r.err)" }

Write-Host "`n===== :9000 /api/ml/traders/signals/recent/xgboost ====="
$r = Safe-Get '/api/ml/traders/signals/recent/xgboost' 9000
if ($r.ok) {
    if ($r.data -is [array]) { $r.data | Select-Object -First 3 | ConvertTo-Json -Depth 6 }
    else { $r.data | ConvertTo-Json -Depth 6 }
} else { Write-Host "ERR: $($r.err)" }

Write-Host "`n===== :9000 /api/config/risk ====="
$r = Safe-Get '/api/config/risk' 9000
if ($r.ok) { $r.data | ConvertTo-Json -Depth 6 }
else { Write-Host "ERR: $($r.err)" }

# Look for the 3669 trade specifically
Write-Host "`n===== :9000 /api/trades?symbol=XAUUSD&days=7 (might 404) ====="
$r = Safe-Get '/api/trades?symbol=XAUUSD&days=7' 9000
if ($r.ok) {
    if ($r.data -is [array]) { $r.data | Select-Object -First 10 | ConvertTo-Json -Depth 8 }
    else { $r.data | ConvertTo-Json -Depth 8 }
} else { Write-Host "ERR: $($r.err) status=$($r.status)" }
