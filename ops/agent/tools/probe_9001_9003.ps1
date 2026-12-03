$ErrorActionPreference = 'Continue'
$endpoints = @(
    'http://100.114.154.50:9000/openapi.json',
    'http://100.114.154.50:9001/openapi.json',
    'http://100.114.154.50:9003/openapi.json'
)
foreach ($ep in $endpoints) {
    Write-Host "`n=== $ep ==="
    try {
        $r = Invoke-RestMethod -Uri $ep -TimeoutSec 20 -ErrorAction Stop
        $paths = ($r.paths.PSObject.Properties.Name) -join "`n  "
        Write-Host "  title=$($r.info.title) v$($r.info.version)"
        Write-Host "  paths:"
        Write-Host "  $paths"
    } catch {
        Write-Host "  ERR: $($_.Exception.Message)"
    }
}

# Also probe some likely executor ports
Write-Host "`n=== Other port scan (looking for executor) ==="
$probePorts = 9004, 9005, 9006, 9007, 9008, 8000, 8001, 8080
$probePaths = @('/', '/health', '/openapi.json')
foreach ($p in $probePorts) {
    $open = $false
    $tnc = Test-NetConnection -ComputerName 100.114.154.50 -Port $p -InformationLevel Quiet -WarningAction SilentlyContinue
    if ($tnc) {
        foreach ($path in $probePaths) {
            try {
                $r = Invoke-RestMethod -Uri "http://100.114.154.50:${p}${path}" -TimeoutSec 8 -ErrorAction Stop
                $title = if ($r.info) { "$($r.info.title) v$($r.info.version)" } elseif ($r.service) { "$($r.service)=$($r.status)" } else { ($r | ConvertTo-Json -Depth 3 -Compress).Substring(0,[Math]::Min(180,($r | ConvertTo-Json -Depth 3 -Compress).Length)) }
                Write-Host "  PORT $p$path => $title"
                $open = $true
                break
            } catch {}
        }
        if (-not $open) {
            Write-Host "  PORT $p => TCP open, but no HTTP response on quick paths"
        }
    }
}
