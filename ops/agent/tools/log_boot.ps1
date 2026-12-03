$base = '\\100.114.154.50\NexusTrader'
$log = Get-Content "$base\logs\nexus-services.log" -Tail 6000 -ErrorAction SilentlyContinue
# find last boot banner
$idx = -1
for ($i = $log.Count - 1; $i -ge 0; $i--) {
    if ($log[$i] -match 'Dev Runner') { $idx = $i; break }
}
"banner at index $idx of $($log.Count)"
if ($idx -ge 0) {
    "=== first 120 nexus-data-related lines after boot ==="
    $log[$idx..($idx+200)] | Where-Object { $_ -match 'nexus-data' } | Select-Object -First 60
}
