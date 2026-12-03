# UI_COMPONENT_INVENTORY.md

تاريخ: 2026-12-01 (تحديث static موسّع)
مصدر: مسح static `dashboard/src/components/{windows,trade-controls,shared}` + call-site scan. **Runtime mount/s behavior/data truth not fully verified.**

| Component | الموقع | مستخدم في (static) | مركب فعلياً (static JSX) | يستقبل API؟ | مصدر البيانات (static) | Mock/Fallback marker | أزرار/أحداث (count) | مكوّن مشابه؟ | وظيفة أصلية غير مربوطة؟ |
|---|---|---|---:|---:|---|---:|---:|---|---|
| `GlowText` | `dashboard/src/components/shared/GlowText.tsx` | components/trade-controls/AutoTradeToggle.tsx, components/trade-controls/KillSwitch.tsx, components/trade-controls/ManualTradePanel.tsx | Yes | no |  | no-marker | 0 | review-needed | review-needed |
| `NeonCard` | `dashboard/src/components/shared/NeonCard.tsx` | components/trade-controls/ManualTradePanel.tsx, components/windows/ActivePositions.tsx, components/windows/AgentConsole.tsx …+10 | Yes | no |  | no-marker | 0 | review-needed | review-needed |
| `index` | `dashboard/src/components/shared/index.ts` | (لا mount static واضح) | No/unknown | no |  | no-marker | 0 | review-needed | review-needed |
| `AutoTradeToggle` | `dashboard/src/components/trade-controls/AutoTradeToggle.tsx` | app/dashboard/page.tsx | Yes | yes | apiClient.systemToggleAutoTrade | no-marker | 6 | review-needed | review-needed |
| `KillSwitch` | `dashboard/src/components/trade-controls/KillSwitch.tsx` | app/dashboard/page.tsx | Yes | yes | apiClient.systemKillSwitch; apiClient.systemToggleAutoTrade | yes | 8 | review-needed | review-needed |
| `ManualTradePanel` | `dashboard/src/components/trade-controls/ManualTradePanel.tsx` | (لا mount static واضح) | No/unknown | no |  | no-marker | 5 | review-needed | review-needed |
| `TradeSettingsPanel` | `dashboard/src/components/trade-controls/TradeSettingsPanel.tsx` | app/dashboard/page.tsx | Yes | yes | /api/risk/reset-day; /api/risk/settings; fetch(url, { ...init, signal: ctrl.signal }) | no-marker | 5 | review-needed | review-needed |
| `index` | `dashboard/src/components/trade-controls/index.ts` | (لا mount static واضح) | No/unknown | no |  | no-marker | 0 | review-needed | review-needed |
| `ActivePositions` | `dashboard/src/components/windows/ActivePositions.tsx` | app/dashboard/page.tsx | Yes | yes | apiClient.closePosition; apiClient.getPositionsSnapshot | no-marker | 2 | review-needed | review-needed |
| `AgentConsole` | `dashboard/src/components/windows/AgentConsole.tsx` | app/dashboard/page.tsx | Yes | no |  | yes | 4 | review-needed | review-needed |
| `AgentFlowchart` | `dashboard/src/components/windows/AgentFlowchart.tsx` | app/dashboard/page.tsx | Yes | yes | fetch(`${API_BASE}/api/agents/status`, {
          signal: AbortSignal.timeout(9000) | no-marker | 0 | review-needed | review-needed |
| `AutonomousMLPanel` | `dashboard/src/components/windows/AutonomousMLPanel.tsx` | app/dashboard/page.tsx | Yes | yes | fetch(`${API_BASE}/api/ml/traders/autonomous/status`); fetch(`${API_BASE}/api/ml/traders/autonomous/toggle?enable=${enab | no-marker | 2 | review-needed | review-needed |
| `BacktestPanel` | `dashboard/src/components/windows/BacktestPanel.tsx` | app/dashboard/page.tsx | Yes | yes | /api/backtest; fetch(`${API}/api/backtest/strategies`); fetch(`${API}/api/backtest/summary`); fetch(`${API}/api/intellig | no-marker | 10 | review-needed | review-needed |
| `CorrelationMatrix` | `dashboard/src/components/windows/CorrelationMatrix.tsx` | app/dashboard/page.tsx | Yes | yes | fetch(`${API}/api/intelligence/correlation`) | no-marker | 2 | review-needed | review-needed |
| `CrossAsset` | `dashboard/src/components/windows/CrossAsset.tsx` | app/dashboard/page.tsx | Yes | yes | fetch(`${API}/api/intelligence/cross-asset`); fetch(`${API}/api/intelligence/shift-alerts?limit=3`) | no-marker | 0 | review-needed | review-needed |
| `ErgodicIntelligencePanel` | `dashboard/src/components/windows/ErgodicIntelligencePanel.tsx` | app/dashboard/page.tsx | Yes | yes | fetch(`${API_BASE}/api/intelligence/institutional/${SYMBOL}`) | yes | 0 | review-needed | review-needed |
| `GatewayDiagnostic` | `dashboard/src/components/windows/GatewayDiagnostic.tsx` | app/dashboard/page.tsx | Yes | yes | /api/config/risk; /api/intelligence/trade-memory; /api/settings; /api/trade-memory/metrics | no-marker | 2 | review-needed | review-needed |
| `GenAIBrief` | `dashboard/src/components/windows/GenAIBrief.tsx` | app/dashboard/page.tsx | Yes | yes | fetch(`${API}/api/intelligence/brief-status`); fetch(`${API}/api/intelligence/brief/trigger?symbol=XAUUSD`, { method: 'P | no-marker | 1 | review-needed | review-needed |
| `LiveChart` | `dashboard/src/components/windows/LiveChart.tsx` | app/dashboard/page.tsx | Yes | no |  | no-marker | 3 | review-needed | review-needed |
| `LiveDecisionPanel` | `dashboard/src/components/windows/LiveDecisionPanel.tsx` | app/dashboard/page.tsx | Yes | yes | /api/agents/evaluate; apiClient.getLiveDecision | no-marker | 2 | review-needed | review-needed |
| `MTFConfluence` | `dashboard/src/components/windows/MTFConfluence.tsx` | app/dashboard/page.tsx | Yes | yes | fetch(`${API}/api/intelligence/mtf-context/${symbol}`) | no-marker | 0 | review-needed | review-needed |
| `ModelsByRegime` | `dashboard/src/components/windows/ModelsByRegime.tsx` | app/dashboard/page.tsx | Yes | yes | fetch(`${API}/api/intelligence/models-by-regime`) | no-marker | 1 | review-needed | review-needed |
| `NewsFeed` | `dashboard/src/components/windows/NewsFeed.tsx` | app/dashboard/page.tsx | Yes | yes | apiClient.getCalendar; apiClient.getNews; fetch(`${api}/api/ml/ensemble/sentiment?symbol=XAUUSD`) | no-marker | 2 | review-needed | review-needed |
| `PLDashboard` | `dashboard/src/components/windows/PLDashboard.tsx` | app/dashboard/page.tsx | Yes | yes | apiClient.getDailyPnL; apiClient.getEquityCurvePoints; apiClient.getPerformanceSummary; apiClient.getRiskState | no-marker | 2 | review-needed | review-needed |
| `RLLifecycle` | `dashboard/src/components/windows/RLLifecycle.tsx` | app/dashboard/page.tsx | Yes | yes | fetch(`${API}/api/intelligence/lifecycle-actions`) | no-marker | 0 | review-needed | review-needed |
| `RegimeIndicator` | `dashboard/src/components/windows/RegimeIndicator.tsx` | app/dashboard/page.tsx | Yes | yes | fetch(`${API_BASE}/api/agents/decision/${symbol}`); fetch(`${API_BASE}/api/ml/traders/mode`) | yes | 2 | review-needed | review-needed |
| `RegimeLive` | `dashboard/src/components/windows/RegimeLive.tsx` | app/dashboard/page.tsx | Yes | yes | fetch(`${API}/api/regime/current`); fetch(`${API}/api/regime/history?limit=8`) | no-marker | 0 | review-needed | review-needed |
| `RiskMonitor` | `dashboard/src/components/windows/RiskMonitor.tsx` | app/dashboard/page.tsx | Yes | yes | fetch(`/api/risk/reset-day`, { method: 'POST' }); fetch(`/api/risk/settings`) | no-marker | 1 | review-needed | review-needed |
| `SessionClock` | `dashboard/src/components/windows/SessionClock.tsx` | app/dashboard/page.tsx | Yes | no |  | no-marker | 2 | review-needed | review-needed |
| `SignalQualityGate` | `dashboard/src/components/windows/SignalQualityGate.tsx` | app/dashboard/page.tsx | Yes | yes | fetch(`${API}/api/intelligence/quality`) | no-marker | 0 | review-needed | review-needed |
| `SystemConsole` | `dashboard/src/components/windows/SystemConsole.tsx` | app/dashboard/page.tsx | Yes | yes | /api/agents/decision/XAUUSD; /api/agents/status; /api/ml/traders/autonomous/status; /api/positions | no-marker | 1 | review-needed | review-needed |
| `SystemDiagnostic` | `dashboard/src/components/windows/SystemDiagnostic.tsx` | app/dashboard/page.tsx | Yes | yes | /api/v2/market/candles?symbol=XAUUSD&timeframe=M15&count=1; apiClient.getHealth; apiClient.getPositionsSnapshot; fetch(
 | no-marker | 2 | review-needed | review-needed |
| `SystemHealth` | `dashboard/src/components/windows/SystemHealth.tsx` | app/dashboard/page.tsx, lib/api-client.ts | Yes | no |  | no-marker | 0 | review-needed | review-needed |
| `TradeJournal` | `dashboard/src/components/windows/TradeJournal.tsx` | app/dashboard/page.tsx | Yes | yes | fetch(`${API}/api/intelligence/trade-memory`) | no-marker | 0 | review-needed | review-needed |
| `TradeMemoryPanel` | `dashboard/src/components/windows/TradeMemoryPanel.tsx` | app/dashboard/page.tsx | Yes | yes | fetch(`${API}/api/intelligence/trade-memory`) | no-marker | 2 | review-needed | review-needed |

## حدود الدليل
- `Mounted` = وجود `<Name` static؛ لا يثبت render وقت التشغيل.
- `Mock/Fallback marker` = نصي؛ يحتاج تحقق runtime للتأكد أنه لا يُعرض كـ Live.
- `similar/unlinked` = يتطلب مراجعة وظيفية مقابل الأصل والتشغيل.

## 2026-12-02 static + runtime cross-check (F4)

A read-only source inventory was cross-checked against the live browser snapshot on `/dashboard`.

### Route → mounted windows (source of truth: `app/dashboard/page.tsx`)
- `/dashboard` mounts **all 27 window components**; the 9 sub-tab panels stay mounted with `display:none` (no unmount/remount). Overview: SystemDiagnostic, GatewayDiagnostic, LiveChart, SessionClock, PLDashboard, RegimeIndicator, LiveDecisionPanel, ActivePositions, AutonomousMLPanel, RiskMonitor, SystemConsole. Positions: ActivePositions. Risk: RiskMonitor + ActivePositions + TradeSettingsPanel + SessionClock + SystemHealth. News: NewsFeed. Agents: AgentFlowchart. Intelligence: RegimeLive, MTFConfluence, SignalQualityGate, ModelsByRegime, GenAIBrief, RLLifecycle, CrossAsset, TradeMemoryPanel, CorrelationMatrix, ErgodicIntelligencePanel. Journal: TradeJournal. Backtest: BacktestPanel. Console: AgentConsole.
- `/dashboard/layout.tsx` mounts `NotificationBell` on every `/dashboard/*` route; inline `BalanceDisplay`, `ModeToggle`, `LiveConfirmModal`, `GatewaySettingsHydrator`, `LiveModeBanner` are layout-level.
- Other routes mount none of the inventoried windows. `/dashboard/sample-page` is a CLEAN design demo with 6 editorial components and stub handlers only.

### Runtime confirmation (browser snapshot, live stack)
Present in the accessibility tree: 9 SUB_TABS, SCALPING/AUTO/KILL, LIVE CHART symbol + M1/M5/M15/H1/H4, P&L combobox with Today/This Week/This Month/All Time, MARKET REGIME, LIVE DECISION refresh + Evaluate now, AUTONOMOUS ML refresh + Stop, RISK MONITOR clear, all 10 NAV links, PAPER button, notification bell (`9+`). `SystemDiagnostic` correctly self-hid when all services healthy (its `details` button disappeared) — verified behavior.

### Orphans / unwired functions (source inventory)
- Fully orphan files: `trade-controls/ManualTradePanel.tsx` (Buy/Sell only `console.log`, hardcoded prices), `layout/ThemeProvider.tsx`, barrels `trade-controls/index.ts`, `shared/index.ts`, `layout/index.ts`.
- Mounted but not wired: `RLLifecycle` recommendations are display-only; `MTFConfluence`, `NewsFeed` sentiment, `SystemConsole` decision/ticks and `ErgodicIntelligencePanel` are fixed to XAUUSD regardless of store symbol; `BacktestPanel.getToday()/getMonthAgo()` are dead (date fields start empty); `SessionClock` limits/pairs/mode are hardcoded; `AutoTradeToggle`/`KillSwitch` non-compact variants are unreachable; `KILL_PIN` fallback `0000`; `AgentConsole` says `offline · mock` but no mock messages exist.
- Mock/fallback defaults are documented per component in `UI_API_TRACE.md`; no live claim is made for these.

F4 remains **PARTIAL**: static inventory complete, runtime mount confirmed on `/dashboard`, but per-component runtime data-source/mock verification on the other 17 routes is not complete.


## الخاتمة النهائية (2026-12-02) — حزمة القبول

**القرار: NOT ACCEPTED.** لا يُقبل UI نهائيًا في هذه المرحلة. الأسباب والمتبقي موثّقة في `UI_ACCEPTANCE_PACKAGE.md`. هذا الملف بقي كما هو كسجلّ للأدلة والفجوات، ولا يمثل موافقة.

### ما لم يُختبر (صريح)
- الـparity السلوكي الكامل مقابل الأصل `4c5e94975678c776f4e1fc7b3e2eaceeceb7fbe5` (لا يوجد checkout أصلي شغّال؛ لا توجد عمليات git كتابة).
- RTL البصري/ترتيب القراءة؛ الجذور `dir` فارغة مثل الأصل، لم يُحكم عليها بصريًا.
- POST/state-changing endpoints (Train/Run/Activate/Re-evaluate/Guardar/Backtest/KILL confirm) لم تُنفّذ فعليًا.
- لقطة Console+Network+UI لكل عنصر تفاعلي فردي على الـ18 route (بعض الشرائح موثّقة بالشبكة دون لقطة منفصلة).
- جذري UI-D008/UI-D009، وإعادة اختبار WS في نافذة مستقرة.

### مرجع
الفهرس الموحّد للأدلة والحالة: `docs/ui_audit/UI_ACCEPTANCE_PACKAGE.md`.
