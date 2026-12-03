$root = "\\100.114.154.50\NexusTrader"
$log = "$root\logs\nexus-services.log"

if (-not (Test-Path $log)) {
    Write-Host "Log not found at $log"
    Get-ChildItem "$root\logs" -ErrorAction SilentlyContinue | Select-Object Name | Format-Table -AutoSize | Out-String
    return
}

# Tail last 200 lines
$lines = Get-Content $log -ErrorAction SilentlyContinue
$total = $lines.Count
Write-Host "Total log lines: $total"
Write-Host "`nLast 100 lines:"
$start = [Math]::Max(0, $total - 100)
for ($i = $start; $i -lt $total; $i++) {
    Write-Host $lines[$i]
}

Write-Host "`nSearch for empty/tick phrases in whole log:"
$matched = @()
foreach ($l in $lines) {
    if ($l -match "tick|empty|cache") { $matched += $l }
}
$matched | Select-Object -Last 50 | Out-String
