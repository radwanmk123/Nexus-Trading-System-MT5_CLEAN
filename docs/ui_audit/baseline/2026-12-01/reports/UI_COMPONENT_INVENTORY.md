# UI_COMPONENT_INVENTORY.md

تاريخ: 2026-12-01
مصدر: مسح ثابت `dashboard/src/components` + usage scan.

| Component | Used count | Used in (sample) | Has fetch/apiClient | Has mock/fallback marker | API hits (sample) |
|---|---:|---|---:|---:|---|
| `dashboard/src/components/header/Header.tsx` | 24 | app/analytics/page.tsx<br>app/dashboard/data-import/page.tsx<br>app/dashboard/deep-learning/page.tsx<br>app/dashboard/ml-models/page.tsx<br>…+11 | no | no |  |
| `dashboard/src/components/layout/ThemeProvider.tsx` | 1 | components/layout/index.ts | no | no |  |
| `dashboard/src/components/layout/index.ts` | 0 |  | no | no |  |
| `dashboard/src/components/modularbar/ModularBar.tsx` | 1 | app/dashboard/sample-page.tsx | no | no |  |
| `dashboard/src/components/pnlbars/PnLBars.tsx` | 1 | app/dashboard/sample-page.tsx | no | no |  |
| `dashboard/src/components/posguards/PosGuards.tsx` | 1 | app/dashboard/sample-page.tsx | no | no |  |
| `dashboard/src/components/sessionbar/SessionBar.tsx` | 1 | app/dashboard/sample-page.tsx | no | no |  |
| `dashboard/src/components/shared/GlowText.tsx` | 4 | components/shared/index.ts<br>components/trade-controls/AutoTradeToggle.tsx<br>components/trade-controls/KillSwitch.tsx<br>components/trade-controls/ManualTradePanel.tsx | no | no |  |
| `dashboard/src/components/shared/NeonCard.tsx` | 14 | components/shared/index.ts<br>components/trade-controls/ManualTradePanel.tsx<br>components/windows/ActivePositions.tsx<br>components/windows/AgentConsole.tsx<br>…+10 | no | no |  |
| `dashboard/src/components/shared/index.ts` | 0 |  | no | no |  |
| `dashboard/src/components/tickerwire/TickerWire.tsx` | 1 | app/dashboard/sample-page.tsx | no | no |  |
| `dashboard/src/components/trade-controls/AutoTradeToggle.tsx` | 2 | app/dashboard/page.tsx<br>components/trade-controls/index.ts | yes | no |  |
| `dashboard/src/components/trade-controls/KillSwitch.tsx` | 2 | app/dashboard/page.tsx<br>components/trade-controls/index.ts | yes | yes |  |
| `dashboard/src/components/trade-controls/ManualTradePanel.tsx` | 1 | components/trade-controls/index.ts | no | no |  |
| `dashboard/src/components/trade-controls/TradeSettingsPanel.tsx` | 2 | app/dashboard/page.tsx<br>components/trade-controls/index.ts | yes | no | /api/risk/reset-day<br>/api/risk/settings |
| `dashboard/src/components/trade-controls/index.ts` | 0 |  | no | no |  |
| `dashboard/src/components/ui/NotificationBell.tsx` | 1 | app/dashboard/layout.tsx | no | no |  |
| `dashboard/src/components/windows/ActivePositions.tsx` | 1 | app/dashboard/page.tsx | yes | no |  |
| `dashboard/src/components/windows/AgentConsole.tsx` | 1 | app/dashboard/page.tsx | no | yes |  |
| `dashboard/src/components/windows/AgentFlowchart.tsx` | 1 | app/dashboard/page.tsx | yes | no | /api/agents/status |
| `dashboard/src/components/windows/AutonomousMLPanel.tsx` | 1 | app/dashboard/page.tsx | yes | no | /api/ml/traders/autonomous/status<br>/api/ml/traders/autonomous/toggle?enable=<br>/api/ml/traders/status |
| `dashboard/src/components/windows/BacktestPanel.tsx` | 1 | app/dashboard/page.tsx | yes | no | /api/backtest<br>/api/backtest/strategies<br>/api/backtest/summary<br>/api/intelligence/settings |
| `dashboard/src/components/windows/CorrelationMatrix.tsx` | 1 | app/dashboard/page.tsx | yes | no | /api/intelligence/correlation |
| `dashboard/src/components/windows/CrossAsset.tsx` | 1 | app/dashboard/page.tsx | yes | no | /api/intelligence/cross-asset<br>/api/intelligence/shift-alerts?limit=3 |
| `dashboard/src/components/windows/ErgodicIntelligencePanel.tsx` | 1 | app/dashboard/page.tsx | yes | yes | /api/intelligence/institutional/ |
| `dashboard/src/components/windows/GatewayDiagnostic.tsx` | 1 | app/dashboard/page.tsx | yes | no | /api/config/risk<br>/api/intelligence/trade-memory<br>/api/risk/status<br>/api/settings<br>/api/trade-memory/metrics |
| `dashboard/src/components/windows/GenAIBrief.tsx` | 1 | app/dashboard/page.tsx | yes | no | /api/intelligence/brief-status<br>/api/intelligence/brief/trigger?symbol=XAUUSD<br>/api/intelligence/genai-brief<br>/api/intelligence/news-blackout |
| `dashboard/src/components/windows/LiveChart.tsx` | 1 | app/dashboard/page.tsx | no | no |  |
| `dashboard/src/components/windows/LiveDecisionPanel.tsx` | 1 | app/dashboard/page.tsx | yes | no | /api/agents/evaluate |
| `dashboard/src/components/windows/MTFConfluence.tsx` | 1 | app/dashboard/page.tsx | yes | no | /api/intelligence/mtf-context/ |
| `dashboard/src/components/windows/ModelsByRegime.tsx` | 1 | app/dashboard/page.tsx | yes | no | /api/intelligence/models-by-regime |
| `dashboard/src/components/windows/NewsFeed.tsx` | 1 | app/dashboard/page.tsx | yes | no | /api/ml/ensemble/sentiment?symbol=XAUUSD |
| `dashboard/src/components/windows/PLDashboard.tsx` | 1 | app/dashboard/page.tsx | yes | no |  |
| `dashboard/src/components/windows/RLLifecycle.tsx` | 1 | app/dashboard/page.tsx | yes | no | /api/intelligence/lifecycle-actions |
| `dashboard/src/components/windows/RegimeIndicator.tsx` | 1 | app/dashboard/page.tsx | yes | yes | /api/agents/decision/<br>/api/ml/traders/mode |
| `dashboard/src/components/windows/RegimeLive.tsx` | 1 | app/dashboard/page.tsx | yes | no | /api/regime/current<br>/api/regime/history?limit=8 |
| `dashboard/src/components/windows/RiskMonitor.tsx` | 1 | app/dashboard/page.tsx | yes | no | /api/risk/reset-day<br>/api/risk/settings |
| `dashboard/src/components/windows/SessionClock.tsx` | 1 | app/dashboard/page.tsx | no | no |  |
| `dashboard/src/components/windows/SignalQualityGate.tsx` | 1 | app/dashboard/page.tsx | yes | no | /api/intelligence/quality |
| `dashboard/src/components/windows/SystemConsole.tsx` | 1 | app/dashboard/page.tsx | yes | no | /api/agents/decision/XAUUSD<br>/api/agents/status<br>/api/ml/traders/autonomous/status<br>/api/positions<br>/api/risk/pause?paused=false |
| `dashboard/src/components/windows/SystemDiagnostic.tsx` | 1 | app/dashboard/page.tsx | yes | no | /api/agents/status<br>/api/ml/traders/status<br>/api/v2/market/candles?symbol=XAUUSD&timeframe=M15&count=1 |
| `dashboard/src/components/windows/SystemHealth.tsx` | 4 | app/dashboard/page.tsx<br>lib/api-client.ts<br>types/index.ts<br>types/trading.ts | no | no |  |
| `dashboard/src/components/windows/TradeJournal.tsx` | 1 | app/dashboard/page.tsx | yes | no | /api/intelligence/trade-memory |
| `dashboard/src/components/windows/TradeMemoryPanel.tsx` | 1 | app/dashboard/page.tsx | yes | no | /api/intelligence/trade-memory |