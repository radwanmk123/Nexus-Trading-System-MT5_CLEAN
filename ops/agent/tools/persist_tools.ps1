$base = '\\100.114.154.50\NexusTrader'
$agentDir = "$base\ops\agent"
$toolsDir = "$agentDir\tools"
New-Item -ItemType Directory -Force -Path $toolsDir | Out-Null
"dirs ok"

# copy every diagnostic/patch script from the temp machine
$src = 'C:\Users\RDP\scratch'
$copied = 0
Get-ChildItem $src -Filter *.ps1 | ForEach-Object {
    Copy-Item $_.FullName "$toolsDir\$($_.Name)" -Force
    $copied++
}
"copied $copied scripts to ops\agent\tools"

# remote subdirectory overview (top level)
"=== remote top-level directories ==="
Get-ChildItem $base -Directory | Select-Object -ExpandProperty Name

# START/STOP quick sanity read
"=== START-NEXUS.bat ==="
Get-Content "$base\START-NEXUS.bat" -ErrorAction SilentlyContinue
"=== STOP-NEXUS.bat ==="
Get-Content "$base\STOP-NEXUS.bat" -ErrorAction SilentlyContinue
