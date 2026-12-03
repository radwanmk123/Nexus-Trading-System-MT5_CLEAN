# ORIGINAL_VS_CLEAN_MATRIX.md

تاريخ: 2026-12-01
مرجع الأصل: `MirandaCR/Nexus-Trading-System-MT5@4c5e94975678c776f4e1fc7b3e2eaceeceb7fbe5` (dashboard/src tree via GitHub API).
مرجع CLEAN: `D:\Nexus-Trading-System-MT5_CLEAN`.

## ملخص
- ملفات أصل dashboard/src (مقارنة): 108
- صفحات أصل: 14 | CLEAN: 18
- Windows أصل: 27 | CLEAN: 27
- Trade-controls أصل: 6 | CLEAN: 5
- Shared أصل: 6 | CLEAN: 3

## مصفوفة

| Kind | Original Path | CLEAN Path | Exists | Imported (static) | Mounted (static) | Used (static) | Function Preserved | Evidence | Defect |
|---|---|---|---:|---:|---:|---:|---|---|---|
| route/page | `dashboard/src/app/analytics/page.tsx` | `dashboard/src/app/analytics/page.tsx` | Yes | N/A | N/A | N/A | Name/Path match (runtime parity NOT verified) | GitHub tree + local fs |  |
| route/page | `(none)` | `dashboard/src/app/dashboard/capabilities/page.tsx` | CLEAN-only | N/A | N/A | N/A | CLEAN addition | GitHub tree + local fs | UI-D005 (info) |
| route/page | `(none)` | `dashboard/src/app/dashboard/data-import/page.tsx` | CLEAN-only | N/A | N/A | N/A | CLEAN addition | GitHub tree + local fs | UI-D005 (info) |
| route/page | `(none)` | `dashboard/src/app/dashboard/data-readiness/page.tsx` | CLEAN-only | N/A | N/A | N/A | CLEAN addition | GitHub tree + local fs | UI-D005 (info) |
| route/page | `dashboard/src/app/dashboard/deep-learning/page.tsx` | `dashboard/src/app/dashboard/deep-learning/page.tsx` | Yes | N/A | N/A | N/A | Name/Path match (runtime parity NOT verified) | GitHub tree + local fs |  |
| route/page | `dashboard/src/app/dashboard/history/page.tsx` | `dashboard/src/app/dashboard/history/page.tsx` | Yes | N/A | N/A | N/A | Name/Path match (runtime parity NOT verified) | GitHub tree + local fs |  |
| route/page | `dashboard/src/app/dashboard/ml-models/page.tsx` | `dashboard/src/app/dashboard/ml-models/page.tsx` | Yes | N/A | N/A | N/A | Name/Path match (runtime parity NOT verified) | GitHub tree + local fs |  |
| route/page | `dashboard/src/app/dashboard/model-comparison/page.tsx` | `dashboard/src/app/dashboard/model-comparison/page.tsx` | Yes | N/A | N/A | N/A | Name/Path match (runtime parity NOT verified) | GitHub tree + local fs |  |
| route/page | `dashboard/src/app/dashboard/models/page.tsx` | `dashboard/src/app/dashboard/models/page.tsx` | Yes | N/A | N/A | N/A | Name/Path match (runtime parity NOT verified) | GitHub tree + local fs |  |
| route/page | `dashboard/src/app/dashboard/page.tsx` | `dashboard/src/app/dashboard/page.tsx` | Yes | N/A | N/A | N/A | Name/Path match (runtime parity NOT verified) | GitHub tree + local fs |  |
| route/page | `dashboard/src/app/dashboard/reinforcement-learning/page.tsx` | `dashboard/src/app/dashboard/reinforcement-learning/page.tsx` | Yes | N/A | N/A | N/A | Name/Path match (runtime parity NOT verified) | GitHub tree + local fs |  |
| route/page | `(none)` | `dashboard/src/app/dashboard/roadmap/page.tsx` | CLEAN-only | N/A | N/A | N/A | CLEAN addition | GitHub tree + local fs | UI-D005 (info) |
| route/page | `dashboard/src/app/dashboard/settings/page.tsx` | `dashboard/src/app/dashboard/settings/page.tsx` | Yes | N/A | N/A | N/A | Name/Path match (runtime parity NOT verified) | GitHub tree + local fs |  |
| route/page | `dashboard/src/app/dashboard/strategies/page.tsx` | `dashboard/src/app/dashboard/strategies/page.tsx` | Yes | N/A | N/A | N/A | Name/Path match (runtime parity NOT verified) | GitHub tree + local fs |  |
| route/page | `dashboard/src/app/history/page.tsx` | `dashboard/src/app/history/page.tsx` | Yes | N/A | N/A | N/A | Name/Path match (runtime parity NOT verified) | GitHub tree + local fs |  |
| route/page | `dashboard/src/app/login/page.tsx` | `dashboard/src/app/login/page.tsx` | Yes | N/A | N/A | N/A | Name/Path match (runtime parity NOT verified) | GitHub tree + local fs |  |
| route/page | `dashboard/src/app/page.tsx` | `dashboard/src/app/page.tsx` | Yes | N/A | N/A | N/A | Name/Path match (runtime parity NOT verified) | GitHub tree + local fs |  |
| route/page | `dashboard/src/app/settings/page.tsx` | `dashboard/src/app/settings/page.tsx` | Yes | N/A | N/A | N/A | Name/Path match (runtime parity NOT verified) | GitHub tree + local fs |  |
| window | `dashboard/src/components/windows/ActivePositions.tsx` | `dashboard/src/components/windows/ActivePositions.tsx` | Yes | Yes | Yes | Yes | Name/Path match (runtime parity NOT verified) | GitHub tree + local fs |  |
| window | `dashboard/src/components/windows/AgentConsole.tsx` | `dashboard/src/components/windows/AgentConsole.tsx` | Yes | Yes | Yes | Yes | Name/Path match (runtime parity NOT verified) | GitHub tree + local fs |  |
| window | `dashboard/src/components/windows/AgentFlowchart.tsx` | `dashboard/src/components/windows/AgentFlowchart.tsx` | Yes | Yes | Yes | Yes | Name/Path match (runtime parity NOT verified) | GitHub tree + local fs |  |
| window | `dashboard/src/components/windows/AutonomousMLPanel.tsx` | `dashboard/src/components/windows/AutonomousMLPanel.tsx` | Yes | Yes | Yes | Yes | Name/Path match (runtime parity NOT verified) | GitHub tree + local fs |  |
| window | `dashboard/src/components/windows/BacktestPanel.tsx` | `dashboard/src/components/windows/BacktestPanel.tsx` | Yes | Yes | Yes | Yes | Name/Path match (runtime parity NOT verified) | GitHub tree + local fs |  |
| window | `dashboard/src/components/windows/CorrelationMatrix.tsx` | `dashboard/src/components/windows/CorrelationMatrix.tsx` | Yes | Yes | Yes | Yes | Name/Path match (runtime parity NOT verified) | GitHub tree + local fs |  |
| window | `dashboard/src/components/windows/CrossAsset.tsx` | `dashboard/src/components/windows/CrossAsset.tsx` | Yes | Yes | Yes | Yes | Name/Path match (runtime parity NOT verified) | GitHub tree + local fs |  |
| window | `dashboard/src/components/windows/ErgodicIntelligencePanel.tsx` | `dashboard/src/components/windows/ErgodicIntelligencePanel.tsx` | Yes | Yes | Yes | Yes | Name/Path match (runtime parity NOT verified) | GitHub tree + local fs |  |
| window | `dashboard/src/components/windows/GatewayDiagnostic.tsx` | `dashboard/src/components/windows/GatewayDiagnostic.tsx` | Yes | Yes | Yes | Yes | Name/Path match (runtime parity NOT verified) | GitHub tree + local fs |  |
| window | `dashboard/src/components/windows/GenAIBrief.tsx` | `dashboard/src/components/windows/GenAIBrief.tsx` | Yes | Yes | Yes | Yes | Name/Path match (runtime parity NOT verified) | GitHub tree + local fs |  |
| window | `dashboard/src/components/windows/LiveChart.tsx` | `dashboard/src/components/windows/LiveChart.tsx` | Yes | Yes | Yes | Yes | Name/Path match (runtime parity NOT verified) | GitHub tree + local fs |  |
| window | `dashboard/src/components/windows/LiveDecisionPanel.tsx` | `dashboard/src/components/windows/LiveDecisionPanel.tsx` | Yes | Yes | Yes | Yes | Name/Path match (runtime parity NOT verified) | GitHub tree + local fs |  |
| window | `dashboard/src/components/windows/MTFConfluence.tsx` | `dashboard/src/components/windows/MTFConfluence.tsx` | Yes | Yes | Yes | Yes | Name/Path match (runtime parity NOT verified) | GitHub tree + local fs |  |
| window | `dashboard/src/components/windows/ModelsByRegime.tsx` | `dashboard/src/components/windows/ModelsByRegime.tsx` | Yes | Yes | Yes | Yes | Name/Path match (runtime parity NOT verified) | GitHub tree + local fs |  |
| window | `dashboard/src/components/windows/NewsFeed.tsx` | `dashboard/src/components/windows/NewsFeed.tsx` | Yes | Yes | Yes | Yes | Name/Path match (runtime parity NOT verified) | GitHub tree + local fs |  |
| window | `dashboard/src/components/windows/PLDashboard.tsx` | `dashboard/src/components/windows/PLDashboard.tsx` | Yes | Yes | Yes | Yes | Name/Path match (runtime parity NOT verified) | GitHub tree + local fs |  |
| window | `dashboard/src/components/windows/RLLifecycle.tsx` | `dashboard/src/components/windows/RLLifecycle.tsx` | Yes | Yes | Yes | Yes | Name/Path match (runtime parity NOT verified) | GitHub tree + local fs |  |
| window | `dashboard/src/components/windows/RegimeIndicator.tsx` | `dashboard/src/components/windows/RegimeIndicator.tsx` | Yes | Yes | Yes | Yes | Name/Path match (runtime parity NOT verified) | GitHub tree + local fs |  |
| window | `dashboard/src/components/windows/RegimeLive.tsx` | `dashboard/src/components/windows/RegimeLive.tsx` | Yes | Yes | Yes | Yes | Name/Path match (runtime parity NOT verified) | GitHub tree + local fs |  |
| window | `dashboard/src/components/windows/RiskMonitor.tsx` | `dashboard/src/components/windows/RiskMonitor.tsx` | Yes | Yes | Yes | Yes | Name/Path match (runtime parity NOT verified) | GitHub tree + local fs |  |
| window | `dashboard/src/components/windows/SessionClock.tsx` | `dashboard/src/components/windows/SessionClock.tsx` | Yes | Yes | Yes | Yes | Name/Path match (runtime parity NOT verified) | GitHub tree + local fs |  |
| window | `dashboard/src/components/windows/SignalQualityGate.tsx` | `dashboard/src/components/windows/SignalQualityGate.tsx` | Yes | Yes | Yes | Yes | Name/Path match (runtime parity NOT verified) | GitHub tree + local fs |  |
| window | `dashboard/src/components/windows/SystemConsole.tsx` | `dashboard/src/components/windows/SystemConsole.tsx` | Yes | Yes | Yes | Yes | Name/Path match (runtime parity NOT verified) | GitHub tree + local fs |  |
| window | `dashboard/src/components/windows/SystemDiagnostic.tsx` | `dashboard/src/components/windows/SystemDiagnostic.tsx` | Yes | Yes | Yes | Yes | Name/Path match (runtime parity NOT verified) | GitHub tree + local fs |  |
| window | `dashboard/src/components/windows/SystemHealth.tsx` | `dashboard/src/components/windows/SystemHealth.tsx` | Yes | Yes | Yes | Yes | Name/Path match (runtime parity NOT verified) | GitHub tree + local fs |  |
| window | `dashboard/src/components/windows/TradeJournal.tsx` | `dashboard/src/components/windows/TradeJournal.tsx` | Yes | Yes | Yes | Yes | Name/Path match (runtime parity NOT verified) | GitHub tree + local fs |  |
| window | `dashboard/src/components/windows/TradeMemoryPanel.tsx` | `dashboard/src/components/windows/TradeMemoryPanel.tsx` | Yes | Yes | Yes | Yes | Name/Path match (runtime parity NOT verified) | GitHub tree + local fs |  |
| trade-controls | `dashboard/src/components/trade-controls/AutoTradeToggle.tsx` | `dashboard/src/components/trade-controls/AutoTradeToggle.tsx` | Yes | Yes | Yes | Yes | Name/Path match (runtime parity NOT verified) | GitHub tree + local fs |  |
| trade-controls | `dashboard/src/components/trade-controls/KillSwitch.tsx` | `dashboard/src/components/trade-controls/KillSwitch.tsx` | Yes | Yes | Yes | Yes | Name/Path match (runtime parity NOT verified) | GitHub tree + local fs |  |
| trade-controls | `dashboard/src/components/trade-controls/ManualTradePanel.tsx` | `dashboard/src/components/trade-controls/ManualTradePanel.tsx` | Yes | No | No | Yes | Name/Path match (runtime parity NOT verified) | GitHub tree + local fs |  |
| trade-controls | `dashboard/src/components/trade-controls/ModeSelector.tsx` | `(none)` | No | N/A | N/A | N/A | MISSING | GitHub tree + local fs |  |
| trade-controls | `dashboard/src/components/trade-controls/TradeSettingsPanel.tsx` | `dashboard/src/components/trade-controls/TradeSettingsPanel.tsx` | Yes | Yes | Yes | Yes | Name/Path match (runtime parity NOT verified) | GitHub tree + local fs |  |
| trade-controls | `dashboard/src/components/trade-controls/index.ts` | `dashboard/src/components/trade-controls/index.ts` | Yes | N/A | N/A | N/A | Name/Path match (runtime parity NOT verified) | GitHub tree + local fs |  |
| shared | `dashboard/src/components/shared/GlowText.tsx` | `dashboard/src/components/shared/GlowText.tsx` | Yes | Yes | Yes | Yes | Name/Path match (runtime parity NOT verified) | GitHub tree + local fs |  |
| shared | `dashboard/src/components/shared/NeonBadge.tsx` | `(none)` | No | N/A | N/A | N/A | MISSING | GitHub tree + local fs |  |
| shared | `dashboard/src/components/shared/NeonCard.tsx` | `dashboard/src/components/shared/NeonCard.tsx` | Yes | Yes | Yes | Yes | Name/Path match (runtime parity NOT verified) | GitHub tree + local fs |  |
| shared | `dashboard/src/components/shared/NeonGauge.tsx` | `(none)` | No | N/A | N/A | N/A | MISSING | GitHub tree + local fs |  |
| shared | `dashboard/src/components/shared/PulseIndicator.tsx` | `(none)` | No | N/A | N/A | N/A | MISSING | GitHub tree + local fs |  |
| shared | `dashboard/src/components/shared/index.ts` | `dashboard/src/components/shared/index.ts` | Yes | N/A | N/A | N/A | Name/Path match (runtime parity NOT verified) | GitHub tree + local fs |  |

## 2026-12-02 note — design rollback verified

The temporary Yemen Smart visual redesign was rejected and reverted. `git diff --exit-code` returned `0` for `layout.tsx`, `dashboard/page.tsx`, `app/globals.css`, and `AutonomousMLPanel.tsx` (only line-ending normalization warnings). Live DOM had zero Yemen Smart markers and the original `NEXUS DEMO` header. Evidence: `docs/ui_audit/evidence/screenshots/rollback-verified-original-dashboard.jpeg`. Therefore this matrix's original/dark-theme parity assumption is restored; no CLEAN visual design addition remains in those files.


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


## 2026-12-02 parity evidence from isolated original clone
Original cloned read-only at `C:\Users\rd66\AppData\Local\Temp\opencode\nexus_council\original_4c5e949`, HEAD `4c5e949...`.
- Same 27 `components/windows` files.
- Original endpoint set on main routes is a **subset** of CLEAN: no original endpoint was removed.
- Intentional CLEAN additions: `/api/system/mode` on dashboard banner; `analytics` `/api/performance*` (5 endpoints); `models` `/api/ml/ensemble/lstm` and `/api/ml/ensemble/sentiment`.
- `settings` and `strategies` page files are byte-identical to original; `layout.tsx` NAV present in both.
- `dir` remains empty in both (owner decision: keep original for full visual/layout parity).
- Runtime parity limitation: original dashboard build fails offline (`next/font/google` Inter/JetBrains Mono fetch timeout), so no side-by-side live run. Evidence is static source/endpoint/control comparison plus CLEAN live runtime.
