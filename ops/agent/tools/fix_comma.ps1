$base = '\\100.114.154.50\NexusTrader'
$f = "$base\shared\redis_client.py"
Copy-Item $f "$f.bk2" -Force
$lines = [System.IO.File]::ReadAllLines($f)
$fixed = 0
for ($i = 0; $i -lt $lines.Count; $i++) {
    if ($lines[$i] -match 'socket_timeout=30\.0') {
        $lines[$i] = "            socket_timeout=30.0,  # fixed-patch-2026-11-24 (comma before comment)"
        $fixed++
    }
}
[System.IO.File]::WriteAllLines($f, $lines)
"fixed lines: $fixed"
"=== verify L55-L65 ==="
(Get-Content $f)[54..64]
