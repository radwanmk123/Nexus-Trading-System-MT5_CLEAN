# monitor_i022_recovery.ps1 - poll until recovered or timeout
$BASE='http://100.114.154.50'
$startTime = Get-Date
$maxDuration = New-TimeSpan -Minutes 15
$tickSeen = $false
$mt5Recovered = $false
$probeCount = 0
$initialDisc = $null
$lastDiscCount = $null
$discStableSinceStart = 0
$recoveryTimestamp = $null

function G($u, $t=8) {
    try { Invoke-RestMethod -Uri $u -TimeoutSec $t -ErrorAction Stop }
    catch { $null }
}

while ((Get-Date) - $startTime -lt $maxDuration) {
    $probeCount++
    $ts = Get-Date -Format "HH:mm:ss"
    $elapsed = [int]((Get-Date) - $startTime).TotalSeconds
    $line = "[$ts T+${elapsed}s #$probeCount]"

    # nexus-data /health (most critical now)
    $h = G "${BASE}:9001/health"
    if ($h) {
        $line += " :9001/$($h.status)"
        if ($h.mt5) { $line += " mt5=T" } else { $line += " mt5=F" }
        $line += "_disc=$($h.mt5_disconnects) rec=$($h.mt5_last_recovered)"
        if ($initialDisc -eq $null -and $h.mt5_disconnects -match '^\d+$') {
            $initialDisc = [int]$h.mt5_disconnects
        }
    } else { $line += " :9001/ERR" }

    # ticks count
    $t = G "${BASE}:9001/api/data/ticks/XAUUSDs"
    if ($t) {
        if ($t -is [array]) { $cnt = $t.Count } else { $cnt = $t.Count }
        $line += " ticks=$cnt"
        if ($cnt -gt 0) { $tickSeen = $true }
    } else { $line += " ticks=ERR" }

    # symbol-spec
    $s = G "${BASE}:9001/api/data/symbol-spec/XAUUSDs"
    if ($s) { $line += " bid=$($s.bid)" } else { $line += " spec=502" }

    # gateway health
    $sx = G "${BASE}:9000/api/system/health"
    if ($sx) {
        if ($sx -isnot [array]) { $sx = @($sx) }
        $svcLine = ""
        foreach ($name in 'nexus-data','nexus-executor','nexus-risk') {
            $svc = ($sx | Where-Object { $_.service_name -eq $name })
            if ($svc) { $svcLine += " $name=$($svc.status.Substring(0,[Math]::Min(3,$svc.status.Length)))" }
        }
        $line += $svcLine
    }

    # tick disconnect rate (last)
    if ($h -and $h.mt5_disconnects -match '^\d+$') {
        $curr = [int]$h.mt5_disconnects
        if ($lastDiscCount -ne $null) {
            $delta = $curr - $lastDiscCount
            $line += " D_disc=$delta"
            if ($curr -eq $lastDiscCount -or $curr -le $initialDisc) { $discStableSinceStart++ } else { $discStableSinceStart = 0 }
        }
        $lastDiscCount = $curr
    }

    # mt5_last_recovered check
    if ($h -and $h.mt5_last_recovered -and $h.mt5_last_recovered -ne '') { $mt5Recovered = $true }

    if ($tickSeen -and $mt5Recovered -and $h -and $h.mt5) {
        Write-Host $line -ForegroundColor Green
        Write-Host "[$ts] === RECOVERY COMPLETE: ticks>0 AND mt5_recovered AND mt5=true ===" -ForegroundColor Green
        $recoveryTimestamp = $ts
        break
    } else {
        Write-Host $line
    }

    Start-Sleep -Seconds 30
}

Write-Host "`n=== MONITOR SUMMARY ==="
Write-Host "Total probe count: $probeCount"
Write-Host "Initial mt5_disconnects: $initialDisc"
Write-Host "Final mt5_disconnects: $lastDiscCount"
Write-Host "Tick seen at least once: $tickSeen"
Write-Host "MT5 recovered (last_recovered non-null): $mt5Recovered"
Write-Host "Recovery timestamp: $recoveryTimestamp"
Write-Host "Disconnects stable samples (same or lower): $discStableSinceStart"
Write-Host "Time elapsed: $([int]((Get-Date)-$startTime).TotalSeconds)s"
