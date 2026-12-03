$share = "\\100.114.154.50\NexusTrader"

# Test write to a tracked code file
$testFile = "$share\services\nexus_data\__write_test_marker.txt"
$content = "test_" + (Get-Date -Format "yyyyMMddHHmmss")

Write-Host "Testing write into services/nexus_data/"
try {
    Set-Content -Path $testFile -Value $content -ErrorAction Stop
    Write-Host "  WRITE OK: $testFile"
    # Verify by reading back
    $back = Get-Content $testFile -Raw -ErrorAction Stop
    Write-Host "  READ BACK: $back"
    # Try delete
    Remove-Item $testFile -Force -ErrorAction Stop
    Write-Host "  DELETE OK"
} catch {
    Write-Host "  WRITE FAIL: $($_.Exception.Message)"
}

# Also test write to __init__.py (sanity check we can modify code)
Write-Host "`nTest write to shared/redis_client.py (will need backup)"
$target = "$share\shared\redis_client.py"
$backup = "$target.mybackup.tmp"
if (Test-Path $target) {
    try {
        Copy-Item $target $backup -ErrorAction Stop
        $origLen = (Get-Content $target).Count
        Write-Host "  Backup made: $backup (lines: $origLen)"
        # Append harmless comment (then remove)
        Add-Content $target "`n# W_TEST " -ErrorAction Stop
        $newLen = (Get-Content $target).Count
        Write-Host "  After append lines: $newLen (diff: $($newLen - $origLen))"
        # Restore from backup
        Copy-Item $backup $target -Force -ErrorAction Stop
        Remove-Item $backup -Force -ErrorAction Stop
        Write-Host "  Restored from backup"
    } catch {
        Write-Host "  FAIL: $($_.Exception.Message)"
        if (Test-Path $backup) { Remove-Item $backup -Force -ErrorAction SilentlyContinue }
    }
}
