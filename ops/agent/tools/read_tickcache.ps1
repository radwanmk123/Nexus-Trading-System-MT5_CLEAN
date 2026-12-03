$base = '\\100.114.154.50\NexusTrader'
"=== find TickCache definition ==="
$files = Get-ChildItem "$base\services\nexus_data" -Filter *.py
foreach ($f in $files) {
    $hit = Select-String -Path $f.FullName -Pattern 'class TickCache' -SimpleMatch
    if ($hit) { "FOUND in $($f.Name)" }
}
"=== main.py ticks endpoint L680-L760 ==="
(Get-Content "$base\services\nexus_data\main.py")[679..759]
