$log = "\\100.114.154.50\NexusTrader\logs\nexus-services.log"
$lines = Get-Content $log -Tail 1000 -ErrorAction SilentlyContinue
$total = $lines.Count
Write-Host "Got $total lines from tail"
$matched = @()
foreach ($line in $lines) {
    if ($line -match "tick|empty|stuck|warn|error|publisher|disconnect|reconnect") {
        $matched += $line
    }
}
$mc = $matched.Count
Write-Host "Filtered: $mc"
Write-Host ""
Write-Host "Last 80 filtered:"
$start = [Math]::Max(0, $mc - 80)
for ($i = $start; $i -lt $mc; $i++) {
    Write-Host $matched[$i]
}
