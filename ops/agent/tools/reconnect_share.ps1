Get-SmbMapping | Where-Object Status -eq 'Disconnected' | ForEach-Object {
    $rp = $_.RemotePath
    Write-Host "Connecting: $rp"
    try {
        Get-SmbMapping -RemotePath $rp -ErrorAction Stop | Out-Null
        Write-Host "Get-SmbMapping OK"
        cmd /c "net use $rp" 2>&1 | Out-Host
        Write-Host ""
        # Try to list content
        $files = Get-ChildItem -Path $rp -ErrorAction SilentlyContinue | Select-Object -First 20
        Write-Host "Files in $rp`:"
        $files | Select-Object Name, Length, LastWriteTime | Format-Table -AutoSize | Out-Host
    } catch {
        Write-Host "ERR: $($_.Exception.Message)"
    }
}
