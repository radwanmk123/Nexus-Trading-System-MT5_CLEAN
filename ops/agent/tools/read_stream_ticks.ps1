$path = "\\100.114.154.50\NexusTrader\services\nexus_data\mt5_connector.py"
$content = Get-Content $path
$startIdx = 654
$endIdx = [Math]::Min(704, $content.Count - 1)
Write-Host "Total file lines: $($content.Count)"
Write-Host "Reading lines $($startIdx+1) to $($endIdx+1):"
for ($i = $startIdx; $i -le $endIdx; $i++) {
    $lineNum = $i + 1
    $line = $content[$i]
    Write-Host ("L$lineNum " + $line)
}
