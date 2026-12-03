$path = "\\100.114.154.50\NexusTrader\services\nexus_data\mt5_connector.py"
$content = Get-Content $path
Write-Host "=== L260-L400 (around _init_terminal, _start_session, _session_call) ==="
for ($i = 259; $i -lt 432; $i++) {
    $j = $i + 1
    Write-Host ("L$j " + $content[$i])
}
