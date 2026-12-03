$root = "\\100.114.154.50\NexusTrader"
$path = "$root\services\nexus_data\mt5_connector.py"
Write-Host "[1] Listing services/nexus_data"
Get-ChildItem "$root\services\nexus_data" -File -ErrorAction SilentlyContinue |
    Where-Object { $_.Name -like "*.py" } |
    Select-Object Name, Length, LastWriteTime | Format-Table -AutoSize | Out-Host

Write-Host "`n[2] Search for 'empty cache' string across nexus_data"
$results = Get-ChildItem "$root\services\nexus_data" -Recurse -File -Filter "*.py" -ErrorAction SilentlyContinue |
    Select-String -Pattern "empty cache" -List
$results | ForEach-Object {
    $file = $_.Path.Replace("$root\", "")
    Write-Host "  $file`:$($_.LineNumber) $($_.Line.Trim())"
}

Write-Host "`n[3] Read first 80 lines of mt5_connector.py"
if (Test-Path $path) {
    Get-Content $path -TotalCount 80 -ErrorAction SilentlyContinue | Out-String
}
