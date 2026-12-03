$share = "\\100.114.154.50\NexusTrader"
Write-Host "[1] Search for redis config / launcher"
Get-ChildItem "$share" -Recurse -File -ErrorAction SilentlyContinue |
    Where-Object { $_.Name -like "*redis*" -or $_.Name -like "*launch*" } |
    Select-Object -First 30 |
    Format-Table FullName, Length -AutoSize |
    Out-Host

Write-Host "`n[2] Read redis_client.py (top 80 lines)"
$path = "$share\shared\redis_client.py"
$sharedPath = "$share\services\nexus_data\redis_client.py"
foreach ($p in @($path, $sharedPath)) {
    if (Test-Path $p) {
        Write-Host "FOUND: $p"
        Get-Content $p -TotalCount 80 -ErrorAction SilentlyContinue | Out-String
        break
    }
}

Write-Host "`n[3] Search for redis_client module in py imports"
$mainPy = "$share\services\nexus_data\main.py"
if (Test-Path $mainPy) {
    Select-String -Path $mainPy -Pattern "from shared.redis|from shared import redis|redis_client|RedisClient" -List | ForEach-Object {
        Write-Host "  $($_.Path.Replace($share, ''))`:$($_.LineNumber) $($_.Line.Trim())"
    }
}
