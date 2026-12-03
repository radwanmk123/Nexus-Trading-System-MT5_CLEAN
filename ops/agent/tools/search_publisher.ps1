$root = "\\100.114.154.50\NexusTrader"
Write-Host "[1] Search for 'ticks ok' or 'empty cache' across ALL .py files"
$patterns = @("empty cache", "ticks ok", "tick.*cache.*empty", "cache.*empty")
foreach ($p in $patterns) {
    Write-Host "--- pattern: '$p' ---"
    $r = Get-ChildItem $root -Recurse -File -Filter "*.py" -ErrorAction SilentlyContinue |
        Select-String -Pattern $p -List
    $r | ForEach-Object {
        $file = $_.Path.Replace("$root\", "")
        Write-Host ("  $file`:$($_.LineNumber) $($_.Line.Trim())")
    }
    if (-not $r) { Write-Host "  (none)" }
}

Write-Host "`n[2] Search for 'ticks' in any service (limited to nexus_data)"
Get-ChildItem "$root\services" -Recurse -File -Filter "*.py" -ErrorAction SilentlyContinue |
    Select-String -Pattern "ticks.*ok" -List |
    ForEach-Object {
        $file = $_.Path.Replace("$root\", "")
        Write-Host "  $file`:$($_.LineNumber) $($_.Line.Trim())"
    }

Write-Host "`n[3] Show mt5_connector.py structure (functions)"
$path = "$root\services\nexus_data\mt5_connector.py"
if (Test-Path $path) {
    $content = Get-Content $path -ErrorAction SilentlyContinue
    Write-Host "  Total lines: $($content.Count)"
    for ($i=0; $i -lt $content.Count; $i++) {
        $line = $content[$i]
        if ($line -match "^(def |async def |# ---)|class |# region|# ===") {
            Write-Host ("  L$($i+1) $($line.Trim())")
        }
    }
}

Write-Host "`n[4] Read around line ~600 (likely tick cache zone)"
$content = Get-Content $path -ErrorAction SilentlyContinue
# Find lines containing 'def stream_ticks' or 'async def stream_ticks'
for ($i=0; $i -lt $content.Count; $i++) {
    if ($content[$i] -match "stream_ticks|tick_cache|ticks_ok|tick_session|empty.*cache") {
        Write-Host "  L$($i+1): $($content[$i].Trim())"
    }
}
