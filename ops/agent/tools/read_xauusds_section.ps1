$path = "\\100.114.154.50\NexusTrader\services\nexus_data\main.py"
$content = Get-Content $path
Write-Host "=== main.py L60-L75 (STREAM_SYMBOLS) ==="
for ($i = 59; $i -lt 75; $i++) {
    $j = $i + 1
    Write-Host ("L$j " + $content[$i])
}
Write-Host ""
Write-Host "=== .env XAUUSD entries (across .env file) ==="
$envPath = "\\100.114.154.50\NexusTrader\.env"
if (Test-Path $envPath) {
    $envContent = Get-Content $envPath
    $envTotal = $envContent.Count
    Write-Host "Total env lines: $envTotal"
    for ($i = 0; $i -lt $envTotal; $i++) {
        if ($envContent[$i] -match "XAUUSD|symbol|broker|alias|MT5_LOGIN|MT5_SYMBOL|MT5_BROKER|MT5_SERVER") {
            $j = $i + 1
            Write-Host ("  L$j " + $envContent[$i])
        }
    }
}
