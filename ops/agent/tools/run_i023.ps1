# run_i023_test.ps1 - Phase 1 (executor test; ticks not flowing currently)
$BASE='http://100.114.154.50'
$headers=@{'Content-Type'='application/json'}

function Get-Json($uri,$method='GET',$body=$null){
    $params=@{
        Uri=$uri; Method=$method; TimeoutSec=15; Headers=$headers; ErrorAction='Stop'
    }
    if($body){ $params.Body=($body|ConvertTo-Json-Depth6) }
    try { return @{ ok=$true; data=(Invoke-RestMethod @params) } }
    catch { $s=$null; try{$s=$_.Exception.Response.StatusCode.value__}catch{}; return @{ ok=$false; err=$_.Exception.Message; status=$s } }
}

Write-Host "[1] SNAPSHOT before"
$s1=Get-Json "${BASE}:9006/api/risk/status"
if($s1.ok){ Write-Host ("  risk9006: bal=$($s1.data.state.balance) day_start=$($s1.data.state.day_start_balance) daily_pnl=$($s1.data.state.nexus_daily_pnl) loss_pct=$($s1.data.state.daily_loss_pct)") } else { Write-Host "  risk9006 ERR: $($s1.err)" }
$s2=Get-Json "${BASE}:9000/api/performance/daily"
if($s2.ok){ Write-Host ("  perf.daily: $($s2.data|ConvertTo-Json-Compress)") } else { Write-Host "  perf ERR: $($s2.err)" }
$s3=Get-Json "${BASE}:9000/api/positions"
if($s3.ok){ Write-Host ("  positions: count=$($s3.data.count) nexus=$($s3.data.nexus_count)") } else { Write-Host "  positions ERR: $($s3.err)" }

Write-Host "[2] price ref"
$spec=Get-Json "${BASE}:9001/api/data/symbol-spec/XAUUSDs"
if($spec.ok){
    $entry=$spec.data.bid
    $slP=$entry+2.0
    $tpP=$entry-50.0
    $dist=[Math]::Round($slP-$entry,2)
    Write-Host "  bid=$entry ask=$($spec.data.ask) spread=$($spec.data.spread); SL=$slP (+$dist) TP=$tpP"
} else {
    Write-Host "  symbol-spec 502 - using fallback entry=3622.60"
    $entry=3622.60
    $slP=3624.60
    $tpP=3572.60
}

Write-Host "[3] MT5 status"
$h1=Get-Json "${BASE}:9001/health"
if($h1.ok){
    $m=$h1.data
    Write-Host "  mt5=$($m.mt5) disconnects=$($m.mt5_disconnects) last_disc=$($m.mt5_last_disconnect) last_rec=$($m.mt5_last_recovered)" }

Write-Host "[4] POST /api/executor/order"
$order=@{
    symbol='XAUUSDs'; side='SELL'; order_type='MARKET'; size=0.01
    sl=$slP; tp=$tpP; comment='i023-test'; strategy='i023_test_only'
    conviction=0.0; session='TEST'; regime='TEST'
}
Write-Host "  req: $($order|ConvertTo-Json-Compress)"
$res=Get-Json "${BASE}:9007/api/executor/order" 'POST' $order
if($res.ok){
    Write-Host "  >>> ORDER SUBMITTED <<<" -ForegroundColor Green
    $res.data|ConvertTo-Json-Depth8
    $oid=$res.data.order_id
    Write-Host "  order_id=$oid"

    Write-Host "[5] Polling for 60s"
    $t0=Get-Date
    for($i=0;$i -lt 12;$i++){
        Start-Sleep -Seconds 5
        $elapsed=[int]((Get-Date)-$t0).TotalSeconds
        $p=Get-Json "${BASE}:9000/api/positions"
        $p7=Get-Json "${BASE}:9007/api/executor/positions"
        $c0='?'; $c7='?'
        if($p.ok){ $c0=$p.data.count; Write-Host "  [T+${elapsed}s gw] count=$c0 nexus=$($p.data.nexus_count)" }
        else { Write-Host "  [T+${elapsed}s gw] ERR: $($p.err)" }
        if($p7.ok){ $c7=$p7.data.total_count; Write-Host "  [T+${elapsed}s ex] total=$c7" }
        else { Write-Host "  [T+${elapsed}s ex] ERR: $($p7.err)" }
        # Show pos details if any
        if($p7.ok -and $p7.data.total_count -gt 0){
            $p7.data.positions|Select-Object position_id,symbol,side,entry_price,sl,tp|ConvertTo-Json-Depth6
        }
    }

    Write-Host "[6] Final position check + cleanup"
    $fp=Get-Json "${BASE}:9007/api/executor/positions"
    if($fp.ok -and $fp.data.total_count -gt 0){
        Write-Host "  >>> STILL OPEN - cleaning up <<<" -ForegroundColor Yellow
        $fp.data.positions|ForEach-Object{
            $pid=$_.position_id
            Write-Host "  found pos: $($_|ConvertTo-Json-Compress)"
            Write-Host "  DELETE $pid..."
            $del=Get-Json "${BASE}:9007/api/executor/position/$pid" 'DELETE'
            if($del.ok){ Write-Host "    >>> DELETED <<<" -ForegroundColor Green }
            else { Write-Host "    ERR: $($del.err)" }
        }
    } elseif($fp.ok){
        Write-Host "  >>> CLOSED WITHIN POLL <<<" -ForegroundColor Green
    } else { Write-Host "  Final query ERR: $($fp.err)" }
} else {
    Write-Host "  ORDER ERR status=$($res.status) msg=$($res.err)" -ForegroundColor Red
}

Write-Host "[7] SNAPSHOT after"
$s4=Get-Json "${BASE}:9006/api/risk/status"
if($s4.ok){ Write-Host ("  risk9006: bal=$($s4.data.state.balance) day_start=$($s4.data.state.day_start_balance) daily_pnl=$($s4.data.state.nexus_daily_pnl) loss_pct=$($s4.data.state.daily_loss_pct)") } else { Write-Host "  risk9006 ERR: $($s4.err)" }
$s5=Get-Json "${BASE}:9000/api/performance/daily"
if($s5.ok){ Write-Host ("  perf.daily: $($s5.data|ConvertTo-Json-Compress)") } else { Write-Host "  perf ERR: $($s5.err)" }
$s6=Get-Json "${BASE}:9000/api/trades"
if($s6.ok){
    $tr=$s6.data
    if($tr -is [array]){ $tr=$tr|Select-Object -First 2 }
    elseif($tr.trades){ $tr=$tr.trades|Select-Object -First 2 }
    Write-Host ("  recent trades: $($tr|ConvertTo-Json-Depth8-Compress)")
} else { Write-Host "  /trades ERR: $($s6.err)" }

Write-Host "DONE"
