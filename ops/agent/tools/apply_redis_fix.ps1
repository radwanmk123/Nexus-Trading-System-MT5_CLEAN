$share = "\\100.114.154.50\NexusTrader"
$target = "$share\shared\redis_client.py"

# Read current content
$content = Get-Content $target -ErrorAction SilentlyContinue
$total = $content.Count
Write-Host "Read $total lines from $target"

# Find line with socket_timeout
$targetLine = -1
for ($i = 0; $i -lt $total; $i++) {
    if ($content[$i] -match "^\s*socket_timeout\s*=\s*10\.0\s*,?\s*$") {
        $targetLine = $i + 1
        Write-Host "Found at L$targetLine`: $($content[$i])"
        break
    }
}

if ($targetLine -lt 0) {
    Write-Host "Could not find socket_timeout line; aborting"
    exit 1
}

# Make backup
$backup = "$target.fix-bk-$(Get-Date -Format 'yyyyMMddHHmmss')"
Copy-Item $target $backup -Force -ErrorAction Stop
Write-Host "Backup saved: $backup"

# Modify the line
$idx = $targetLine - 1
$newLine = $content[$idx] -replace "socket_timeout\s*=\s*10\.0", "socket_timeout=30.0  # fixed-patch-2026-11-24-tick-empty-cache"
$content[$idx] = $newLine
Write-Host "Old: $($content[$idx] -replace '\s+# fixed-patch.*$', '')"
Write-Host "New: $newLine"

# Write back
Set-Content -Path $target -Value $content -ErrorAction Stop
Write-Host "Wrote $target"

# Verify
$verify = Get-Content $target
$verifyLine = $verify[$idx]
Write-Host "Verify L$targetLine`: $verifyLine"
