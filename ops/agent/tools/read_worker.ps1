$base = '\\100.114.154.50\NexusTrader'
"=== mt5_worker.py session/tick parts ==="
$c = Get-Content "$base\services\nexus_data\mt5_worker.py"
"total lines: $($c.Count)"
$i = 0
foreach ($line in $c) {
    $i++
    if ($line -match 'def |"tick"|op|last_tick|symbol_info_tick') {
        "L$i : $line"
    }
}
