$share = "\\100.114.154.50\NexusTrader"
Write-Host "Listing shared\ module:"
Get-ChildItem "$share\shared" -File -ErrorAction SilentlyContinue | Select-Object Name, Length, LastWriteTime | Format-Table -AutoSize | Out-Host

Write-Host "`nshared\redis_client.py (top 80 lines):"
$path = "$share\shared\redis_client.py"
if (Test-Path $path) {
    $content = Get-Content $path
    $totalLines = $content.Count
    Write-Host "Total lines: $totalLines"
    $limit = [Math]::Min(80, $totalLines)
    for ($i = 0; $i -lt $limit; $i++) {
        Write-Host ("L$($i+1) " + $content[$i])
    }
}
