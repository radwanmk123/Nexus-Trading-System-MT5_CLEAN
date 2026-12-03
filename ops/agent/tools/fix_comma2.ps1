$f = '\\100.114.154.50\NexusTrader\shared\redis_client.py'
$txt = [System.IO.File]::ReadAllText($f)
$bad = 'socket_timeout=30.0  # fixed-patch-2026-11-24-tick-empty-cache,'
$good = 'socket_timeout=30.0,  # fixed-patch-2026-11-24'
if ($txt.Contains($bad)) {
    $txt = $txt.Replace($bad, $good)
    [System.IO.File]::WriteAllText($f, $txt)
    "WROTE"
} else {
    "PATTERN NOT FOUND"
}
$chk = ([System.IO.File]::ReadAllLines($f))[59]
"L60 now: $chk"
