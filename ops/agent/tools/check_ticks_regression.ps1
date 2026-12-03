$BASE = 'http://100.114.154.50'

function Safe-Get($path, $port=9000) {
    try {
        $r = Invoke-RestMethod -Uri "${BASE}:${port}${path}" -TimeoutSec 15 -ErrorAction Stop
        return @{ ok=$true; data=$r }
    } catch {
        return @{ ok=$false; err=$_.Exception.Message; status=$_.Exception.Response.StatusCode.value__ }
    }
}

Write-Host "`n===== :9001 nexus-data health (full) ====="
$r = Safe-Get '/health' 9001
if ($r.ok) { $r.data | ConvertTo-Json -Depth 5 }
else { Write-Host "ERR: $($r.err) status=$($r.status)" }

Write-Host "`n===== :9001 /api/data/ticks/XAUUSD (size & last) ====="
$r = Safe-Get '/api/data/ticks/XAUUSD' 9001
if ($r.ok) {
    $t = $r.data
    if ($t -is [array]) { "ARRAY len=$($t.Count). Last 3: $($t | Select-Object -Last 3 | ConvertTo-Json -Depth 4 -Compress)" }
    elseif ($t.ticks) { "ticks array len=$($t.ticks.Count). Last 3: $($t.ticks | Select-Object -Last 3 | ConvertTo-Json -Depth 4 -Compress)" }
    else { $t | ConvertTo-Json -Depth 4 }
} else { Write-Host "ERR: $($r.err) status=$($r.status)" }

Write-Host "`n===== :9001 /api/data/ticks/XAUUSDs (size & last) ====="
$r = Safe-Get '/api/data/ticks/XAUUSDs' 9001
if ($r.ok) {
    $t = $r.data
    if ($t -is [array]) { "ARRAY len=$($t.Count). Last 3: $($t | Select-Object -Last 3 | ConvertTo-Json -Depth 4 -Compress)" }
    elseif ($t.ticks) { "ticks array len=$($t.ticks.Count). Last 3: $($t.ticks | Select-Object -Last 3 | ConvertTo-Json -Depth 4 -Compress)" }
    else { $t | ConvertTo-Json -Depth 4 }
} else { Write-Host "ERR: $($r.err) status=$($r.status)" }

Write-Host "`n===== :9000 /api/system/health (full) ====="
$r = Safe-Get '/api/system/health' 9000
if ($r.ok) {
    $sx = $r.data
    if ($sx -is [array]) {
        foreach ($s in $sx) {
            Write-Host "  $($s.service_name): $($s.status) hb=$($s.last_heartbeat)"
        }
    } else { $sx | ConvertTo-Json -Depth 4 }
}
else { Write-Host "ERR: $($r.err)" }

# Look for tick-specific endpoint
Write-Host "`n===== :9001 /api/data/journal/XAUUSDs ====="
$r = Safe-Get '/api/data/journal/XAUUSDs' 9001
if ($r.ok) { $r.data | ConvertTo-Json -Depth 4 }
else { Write-Host "ERR: $($r.err) status=$($r.status)" }

Write-Host "`n===== :9001 /api/data/symbol-spec/XAUUSDs (recheck) ====="
$r = Safe-Get '/api/data/symbol-spec/XAUUSDs' 9001
if ($r.ok) { 
    $s = $r.data
    Write-Host "bid=$($s.bid) ask=$($s.ask) spread=$($s.spread) time=$($s.time)"
} else { Write-Host "ERR: $($r.err) status=$($r.status)" }
