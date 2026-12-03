$base = '\\100.114.154.50\NexusTrader'
$agentDir = "$base\ops\agent"
New-Item -ItemType Directory -Force -Path $agentDir | Out-Null
Get-ChildItem $base -Directory | Select-Object -ExpandProperty Name
"=== START-NEXUS.bat ==="
Get-Content "$base\START-NEXUS.bat" -ErrorAction SilentlyContinue
