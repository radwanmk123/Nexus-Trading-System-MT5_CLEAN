$f = '\\100.114.154.50\NexusTrader\shared\redis_client.py'
"exists: $(Test-Path $f)"
$l = Get-Content $f -TotalCount 65 -ErrorAction SilentlyContinue
"=== L55-L62 ==="
$l[54..61]
