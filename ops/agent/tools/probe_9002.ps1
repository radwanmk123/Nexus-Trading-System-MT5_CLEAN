$ErrorActionPreference = 'Continue'
$results = @()
$endpoints = @('/', '/health', '/healthz', '/status', '/', '/api', '/api/health', '/docs', '/openapi.json', '/live', '/ready')

foreach ($e in $endpoints) {
    $uri = "http://100.114.154.50:9002$e"
    $start = Get-Date
    try {
        $r = Invoke-RestMethod -Uri $uri -TimeoutSec 15 -ErrorAction Stop
        $ms = (Get-Date) - $start
        $line = "OK   ($([int]$ms.TotalSeconds)s) $uri  => $($r | ConvertTo-Json -Depth 4 -Compress)"
    } catch {
        $ms = (Get-Date) - $start
        $code = $_.Exception.Response.StatusCode.value__
        $body = ''
        try {
            $stream = $_.Exception.Response.GetResponseStream()
            if ($stream) {
                $reader = New-Object System.IO.StreamReader($stream)
                $body = $reader.ReadToEnd().Substring(0,[Math]::Min(200, $reader.ReadToEnd().Length))
            }
        } catch {}
        $line = "ERR  ($([int]$ms.TotalSeconds)s) $uri  => HTTP $code  $body  msg=$($_.Exception.Message)"
    }
    Write-Host $line
    $results += $line
}
$results | Out-File -FilePath C:\Users\RDP\scratch\probe_9002_results.txt -Encoding utf8
Write-Host "`n--- Saved to C:\Users\RDP\scratch\probe_9002_results.txt ---"
