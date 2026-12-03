$base = '\\100.114.154.50\NexusTrader'
"=== project root files ==="
Get-ChildItem $base | Select-Object Name,Length,LastWriteTime | Format-Table -AutoSize | Out-String -Width 200
