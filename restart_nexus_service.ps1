# I-022 follow-up: restart ANY single NEXUS service by its port.
# run.py (the stack manager) supervises its service children and respawns a
# killed child with the correct venv + env automatically, so all we do is
# terminate the current process -- the fresh child then loads the latest code.
# Usage from the project root on the Nexus device:
#   powershell -NoProfile -ExecutionPolicy Bypass -File restart_nexus_service.ps1 -Port 9001
#   powershell -NoProfile -ExecutionPolicy Bypass -File restart_nexus_service.ps1 -Port 9000
#   powershell -NoProfile -ExecutionPolicy Bypass -File restart_nexus_service.ps1 -Port 9004  # nexus-agents / Strategy Lab
#   powershell -NoProfile -ExecutionPolicy Bypass -File restart_nexus_service.ps1 -Port 9003  # nexus-ml
# Fresh-code reload: killing the child makes run.py respawn it with the latest
# code from disk. Give nexus-agents ~5 min to load models before checking
# http://127.0.0.1:9004/api/strategies. Redis/DuckDB data is not touched.
# 2026-11-27/28: full fix-set validation — after respawn verify:
#   GET  /api/strategies               -> count=73 (deduped registry)
#   POST /api/strategies/{id}/reevaluate -> evaluation_source=sltp_backtester
#   Redis nexus:strategy:active:* absent while Active (Live)=0
#   GET  /api/system/reconcile         -> diff=0, ok=true, mismatches=0
#        (journal is auto-synced for every traded symbol before reconcile)
#   GET  /api/traders/performance/ml   -> metrics_source=live_account
#        Sharpe/Sortino/DD are computed from closed MT5 trades (6 automl trades);
#        in-sample numbers live under backtest_metrics.source=in_sample_backtest_cache
#   GET  /api/traders/signals/recent/{ml,dl,rl}
#        -> one row per content signature; no BACKTEST rows
#   Dashboard /dashboard/models badge is "Live trades", not "Metrics capped"
param([int]$Port = 9001)
$ErrorActionPreference = 'Stop'
$conn = Get-NetTCPConnection -LocalPort $Port -State Listen | Select-Object -First 1
if (-not $conn) { Write-Host "Nothing listening on :$Port (already down) -- run.py will respawn it"; exit 0 }
$procId = $conn.OwningProcess
Write-Host "Stopping service on :$Port PID=$procId (run.py will respawn it with fresh code)..."
taskkill /PID $procId /T /F 2>$null | Out-Null
Write-Host "Done -- health returns in ~30-60s (nexus-agents on :9004 may take ~5 min to load models)."
Write-Host 'Verify: http://127.0.0.1:9004/api/strategies and http://127.0.0.1:9003/health'
