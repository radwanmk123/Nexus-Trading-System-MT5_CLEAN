$ErrorActionPreference = 'Continue'

function Get-OpenAPI($port) {
    try {
        $r = Invoke-RestMethod -Uri "http://100.114.154.50:${port}/openapi.json" -TimeoutSec 20 -ErrorAction Stop
        return $r
    } catch { Write-Host "ERR fetching :$port openapi: $($_.Exception.Message)"; return $null }
}

Write-Host "`n========= :9007 NEXUS-EXECUTOR ========="
$executor = Get-OpenAPI 9007
if ($executor) {
    Write-Host "title: $($executor.info.title) v$($executor.info.version)"
    foreach ($p in $executor.paths.PSObject.Properties.Name | Sort) {
        $methods = ($executor.paths.$p.PSObject.Properties.Name -join ', ').ToUpper()
        $summary = $executor.paths.$p.Values.summary
        Write-Host "  [$methods] $p  -- $summary"
    }
}

Write-Host "`n========= :9006 NEXUS-RISK ========="
$risk = Get-OpenAPI 9006
if ($risk) {
    Write-Host "title: $($risk.info.title) v$($risk.info.version)"
    foreach ($p in $risk.paths.PSObject.Properties.Name | Sort) {
        $methods = ($risk.paths.$p.PSObject.Properties.Name -join ', ').ToUpper()
        $summary = $risk.paths.$p.Values.summary
        Write-Host "  [$methods] $p  -- $summary"
    }
}

Write-Host "`n========= :9004 NEXUS-AGENTS ========="
$agents = Get-OpenAPI 9004
if ($agents) {
    Write-Host "title: $($agents.info.title) v$($agents.info.version)"
    foreach ($p in $agents.paths.PSObject.Properties.Name | Sort) {
        $methods = ($agents.paths.$p.PSObject.Properties.Name -join ', ').ToUpper()
        $summary = $agents.paths.$p.Values.summary
        Write-Host "  [$methods] $p  -- $summary"
    }
}
