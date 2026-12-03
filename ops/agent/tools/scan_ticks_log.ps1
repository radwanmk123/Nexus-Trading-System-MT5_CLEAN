$log = "\\100.114.154.50\NexusTrader\logs\nexus-services.log"
if (-not (Test-Path $log)) { Write-Host "no log"; return }
$content = Get-Content $log
$total = $content.Count
Write-Host "Total log lines: $total"
Write-Host "`nLines matching 'mt5|tick|stuck|empty|stream|publisher|init':"
$selected = @()
foreach ($line in $content) {
    if ($line -match "mt5|tick|empty|stream|publisher|init|stuck|disconnect|reconnect|session|warn|error") {
        $selected += $line
    }
}
$cnt = $selected.Count
Write-Host "  Total matching: $cnt"
$cstart = [Math]::Max(0, $cnt - 80)
for ($i = $cstart; $i -lt $cnt; $i++) {
    Write-Host $selected[$i]
}
