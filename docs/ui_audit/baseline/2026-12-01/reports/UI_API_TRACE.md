# UI_API_TRACE.md

تاريخ: 2026-12-01
مصدر: مسح ثابت للكود (`dashboard/src/**/*.{ts,tsx}`) + smoke HTTP/Browser.

## ملخص
- الملفات التي تحتوي إشارات API: 49
- هذا تتبع كود (static). **لا يثبت** نجاح الاستجابة وقت التشغيل إلا حيث تم التحقق في smoke/اختبار لاحق.

## تتبع حسب الملف

| ملف الواجهة | استدعاءات/مسارات API (من الكود) | ملاحظة تصنيف |
|---|---|---|
| `dashboard/src/app/analytics/page.tsx` | /api/performance<br>/api/performance/by-session<br>/api/performance/by-symbol<br>/api/performance/daily<br>/api/performance/equity-curve?limit=500 | مسارات Nexus API |
| `dashboard/src/app/dashboard/capabilities/page.tsx` | /api/capabilities | مراجعة |
| `dashboard/src/app/dashboard/data-import/page.tsx` | /api/data/import/progress/<br>/api/data/import/run | مسارات Nexus API |
| `dashboard/src/app/dashboard/data-readiness/page.tsx` | /api/data/economic/events?hours_back=24&hours_ahead=24&limit=50<br>/api/data/economic/stats<br>/api/data/import/progress/XAUUSD<br>/api/data/import/registry/XAUUSD<br>/api/data/ohlcv-source/XAUUSD/M5<br>/api/data/ticks/XAUUSD?count=50<br>/api/features/XAUUSD/M5<br>/api/ml/models/status<br>/api/ml/retrain/status<br>/api/system/mode | مسارات Nexus API |
| `dashboard/src/app/dashboard/deep-learning/page.tsx` | /api/ml/traders/status<br>/api/ml/traders/train | مسارات Nexus API |
| `dashboard/src/app/dashboard/history/page.tsx` | /api/trades/stats?<br>/api/trades? | مسارات Nexus API |
| `dashboard/src/app/dashboard/layout.tsx` | apiClient.getPositionsSnapshot<br>apiClient.getSettings<br>apiClient.systemSwitchMode | عبر apiClient |
| `dashboard/src/app/dashboard/ml-models/page.tsx` | /api/ml/traders/economic-backtest<br>/api/ml/traders/status<br>/api/ml/traders/train | مسارات Nexus API |
| `dashboard/src/app/dashboard/model-comparison/page.tsx` | /api/ml/traders/comparison<br>/api/ml/traders/train | مسارات Nexus API |
| `dashboard/src/app/dashboard/models/page.tsx` | /api/ml/ensemble/lstm<br>/api/ml/ensemble/sentiment<br>/api/ml/traders/status<br>/api/ml/traders/train<br>/api/regime/current | مسارات Nexus API |
| `dashboard/src/app/dashboard/page.tsx` | /api/ml/traders/mode<br>/api/ml/traders/mode/switch<br>/api/system/mode<br>/api/system/reconcile | مسارات Nexus API |
| `dashboard/src/app/dashboard/reinforcement-learning/page.tsx` | /api/ml/traders/status<br>/api/ml/traders/train | مسارات Nexus API |
| `dashboard/src/app/dashboard/roadmap/page.tsx` | /api/dev/plan | مراجعة |
| `dashboard/src/app/dashboard/settings/page.tsx` | /api/intelligence/settings<br>/api/regime/thresholds<br>apiClient.getHealth<br>apiClient.getPositionsSnapshot<br>apiClient.putGatewaySettings | عبر apiClient, مسارات Nexus API |
| `dashboard/src/app/login/page.tsx` | /api/v2/auth/login | مسارات Nexus API |
| `dashboard/src/components/trade-controls/AutoTradeToggle.tsx` | apiClient.systemToggleAutoTrade | عبر apiClient |
| `dashboard/src/components/trade-controls/KillSwitch.tsx` | apiClient.systemKillSwitch<br>apiClient.systemToggleAutoTrade | عبر apiClient |
| `dashboard/src/components/trade-controls/TradeSettingsPanel.tsx` | /api/risk/reset-day<br>/api/risk/settings | مسارات Nexus API |
| `dashboard/src/components/windows/ActivePositions.tsx` | apiClient.closePosition<br>apiClient.getPositionsSnapshot | عبر apiClient |
| `dashboard/src/components/windows/AgentFlowchart.tsx` | /api/agents/status | مسارات Nexus API |
| `dashboard/src/components/windows/AutonomousMLPanel.tsx` | /api/ml/traders/autonomous/status<br>/api/ml/traders/autonomous/toggle?enable=<br>/api/ml/traders/status | مسارات Nexus API |
| `dashboard/src/components/windows/BacktestPanel.tsx` | /api/backtest<br>/api/backtest/strategies<br>/api/backtest/summary<br>/api/intelligence/settings | مسارات Nexus API |
| `dashboard/src/components/windows/CorrelationMatrix.tsx` | /api/intelligence/correlation | مسارات Nexus API |
| `dashboard/src/components/windows/CrossAsset.tsx` | /api/intelligence/cross-asset<br>/api/intelligence/shift-alerts?limit=3 | مسارات Nexus API |
| `dashboard/src/components/windows/ErgodicIntelligencePanel.tsx` | /api/intelligence/institutional/ | مسارات Nexus API |
| `dashboard/src/components/windows/GatewayDiagnostic.tsx` | /api/config/risk<br>/api/intelligence/trade-memory<br>/api/risk/status<br>/api/settings<br>/api/trade-memory/metrics | مسارات Nexus API |
| `dashboard/src/components/windows/GenAIBrief.tsx` | /api/intelligence/brief-status<br>/api/intelligence/brief/trigger?symbol=XAUUSD<br>/api/intelligence/genai-brief<br>/api/intelligence/news-blackout | مسارات Nexus API |
| `dashboard/src/components/windows/LiveDecisionPanel.tsx` | /api/agents/evaluate<br>apiClient.getLiveDecision | عبر apiClient, مسارات Nexus API |
| `dashboard/src/components/windows/MTFConfluence.tsx` | /api/intelligence/mtf-context/ | مسارات Nexus API |
| `dashboard/src/components/windows/ModelsByRegime.tsx` | /api/intelligence/models-by-regime | مسارات Nexus API |
| `dashboard/src/components/windows/NewsFeed.tsx` | /api/ml/ensemble/sentiment?symbol=XAUUSD<br>apiClient.getCalendar<br>apiClient.getNews | عبر apiClient, مسارات Nexus API |
| `dashboard/src/components/windows/PLDashboard.tsx` | apiClient.getDailyPnL<br>apiClient.getEquityCurvePoints<br>apiClient.getPerformanceSummary<br>apiClient.getRiskState | عبر apiClient |
| `dashboard/src/components/windows/RLLifecycle.tsx` | /api/intelligence/lifecycle-actions | مسارات Nexus API |
| `dashboard/src/components/windows/RegimeIndicator.tsx` | /api/agents/decision/<br>/api/ml/traders/mode | مسارات Nexus API |
| `dashboard/src/components/windows/RegimeLive.tsx` | /api/regime/current<br>/api/regime/history?limit=8 | مسارات Nexus API |
| `dashboard/src/components/windows/RiskMonitor.tsx` | /api/risk/reset-day<br>/api/risk/settings | مسارات Nexus API |
| `dashboard/src/components/windows/SignalQualityGate.tsx` | /api/intelligence/quality | مسارات Nexus API |
| `dashboard/src/components/windows/SystemConsole.tsx` | /api/agents/decision/XAUUSD<br>/api/agents/status<br>/api/ml/traders/autonomous/status<br>/api/positions<br>/api/risk/pause?paused=false<br>/api/risk/reset-day<br>/api/risk/settings<br>/api/risk/status<br>/api/system/mode<br>/api/v2/market/ticks?symbol=XAUUSD&count=1&source=cache | مسارات Nexus API |
| `dashboard/src/components/windows/SystemDiagnostic.tsx` | /api/agents/status<br>/api/ml/traders/status<br>/api/v2/market/candles?symbol=XAUUSD&timeframe=M15&count=1<br>apiClient.getHealth<br>apiClient.getPositionsSnapshot | عبر apiClient, مسارات Nexus API |
| `dashboard/src/components/windows/TradeJournal.tsx` | /api/intelligence/trade-memory | مسارات Nexus API |
| `dashboard/src/components/windows/TradeMemoryPanel.tsx` | /api/intelligence/trade-memory | مسارات Nexus API |
| `dashboard/src/hooks/useConfig.ts` | apiClient.putGatewaySettings<br>apiClient.putRiskRules | عبر apiClient |
| `dashboard/src/hooks/useNotifications.ts` | /api/notifications/stream?prefetch=15 | مراجعة |
| `dashboard/src/hooks/useRisk.ts` | apiClient.getRiskState | عبر apiClient |
| `dashboard/src/hooks/useStrategies.ts` | apiClient.exportStrategyMQL5<br>apiClient.getResearchLog<br>apiClient.listStrategies<br>apiClient.reevaluateStrategy<br>apiClient.setStrategyStatus<br>apiClient.triggerResearch | عبر apiClient |
| `dashboard/src/hooks/useSystemHealth.ts` | /api/agents/status<br>/api/ml/traders/status<br>/api/positions<br>/api/risk/status<br>/api/v2/market/ticks?symbol=XAUUSD&count=1&source=cache | مسارات Nexus API |
| `dashboard/src/hooks/useTrades.ts` | /api/trades?page=1&page_size=200 | مسارات Nexus API |
| `dashboard/src/lib/api-client.ts` | /api/agents/decision/<br>/api/agents/status<br>/api/config/risk<br>/api/config/settings<br>/api/news<br>/api/news/calendar?history_hours=<br>/api/performance<br>/api/performance/daily<br>/api/performance/equity-curve?limit=<br>/api/positions<br>/api/positions/<br>/api/risk/status<br>…+16 | مسارات Nexus API |
| `dashboard/src/lib/data-readiness.ts` | /api/data/economic/events?limit=50<br>/api/data/economic/stats<br>/api/data/economic/{stats<br>/api/data/import/progress/XAUUSD<br>/api/data/import/registry<br>/api/data/import/registry/XAUUSD<br>/api/data/ohlcv-source<br>/api/data/ohlcv-source/XAUUSD/M5<br>/api/data/ticks<br>/api/data/ticks/XAUUSD?count=50<br>/api/features/XAUUSD/M5<br>/api/ml/train.<br>…+2 | مسارات Nexus API |

## ملاحظات حرجة
- عدة مكونات تستخدم `NEXT_PUBLIC_API_URL || http://localhost:9000` مباشرة (fetch صريح) بدلاً من مسار موحد عبر proxy/apiClient؛ هذا يزيد خطر CORS/بيئة/انحراف سلوك.
- بعض الصفحات تستدعي خدمات مباشرة (`9001` للبيانات/health) — يلزم تأكيد سياسة الشبكة والاعتمادية في الإنتاج/سطح المكتب.
- يلزم التحقق وقت التشغيل لكل endpoint: 200/401/404/500، شكل الاستجابة، وهل البيانات Live/Mock/Fallback.