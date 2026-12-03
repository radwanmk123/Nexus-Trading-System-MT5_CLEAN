# مراجعة أوزان الاستراتيجيات وإعادة التخصيص (A12) — فحص ساكن

**الغرض:** تحديد ما إذا كان منطق أوزان الاستراتيجيات/إعادة التخصيص في `services/` و`scripts/` يعتمد على مخرجات `eco_*`، أو على نماذج دُرّبت بلا بوابة، مع إسناد `path:line`، وإصدار حكم «آمن / يحتاج حكم».

**المنهج والقيود:** grep + قراءة ملفات + مسح ثنائي ساكن للـpickles عبر `pickletools` (دون `pickle.load` ودون تشغيل أي نموذج). **لم تُشغَّل أي خدمة، ولا تدريب، ولا اتصال بقاعدة حية، ولا اختبارات.** لم تُعدَّل أي ملفات مصدر/إعداد؛ أُنشئ فقط هذا التقرير و`notes/portfolio_to_hakam.md`.

---

## 1) الحكم

> ## يحتاج حكم

| السؤال المطروح | الجواب المختصر |
|---|---|
| هل يعتمد على مخرجات `eco_*`؟ | **لا.** لا يوجد أي مرجع `eco_` في أي مسار أوزان/ترقية/إعادة تخصيص. الثلاثية موجودة فقط في عقد البوابة وتُستبعد صراحةً من إدخال النموذج. |
| هل يعتمد على نماذج دربت بلا بوابة؟ | **نعم — بصيغة «غير قابل للإثبات»:** أوزان الـensemble الديناميكية تُقرأ من مقاييس محفوظة داخل pickles تُحمَّل بلا أي تحقق من معرّف/هاش/حالة Dataset. |
| هل توجد إعادة تخصيص ببيانات مُصنَّعة؟ | **مسار كامن:** تقييم Strategies Lab يسمح بمقاييس synthetic عند تفعيل متغيّر البيئة؛ الترقية لا تتحقق من `evaluation_source`. المتغيّر مغلق حالياً (`.env:47`) لكن المسار موجود في الكود. |
| هل A12 نفسه يكتب أوزاناً؟ | **لا.** الوكيل يُنتج مراجعة نصية فقط؛ الوصف في `config/agents.yaml` يذكر أوزاناً وأدوات غير موجودة في الكود. |

**الخلاصة:** لا تلوث `eco_*`، لكن هناك ثلاثة بنود تحتاج قرار حاكَم (تفاصيلها في §5): (H1) provenance عند تحميل النماذج، (H2) حظر ترقية استراتيجية بمقاييس synthetic/no_data، (H3) مطابقة وصف A12 مع التنفيذ.

---

## 2) جرد مسارات الأوزان وإعادة التخصيص

| # | المسار | ما الذي يغيّر الوزن/التخصيص | `path:line` | `eco_*`؟ | نموذج بلا بوابة؟ |
|---|---|---|---|---|---|
| 1 | A12 Portfolio Strategist | لا شيء — يبني نص مراجعة فقط، لا يكتب وزناً ولا ينقل رصيداً | `services/nexus_agents/agents/portfolio_strategist.py:33-113` (المقاييس من `:115-182`)، `:184-247` | لا | لا |
| 2 | وصف A12 في الإعداد | ينسب «adjusts strategy weights» + أدوات `strategy_optimizer` / `regime_allocator` / `performance_analyzer` | `config/agents.yaml:227-245` | لا | لا (لكن الأدوات **غير موجودة** في الكود — grep أعاد الإعداد ونسخة احتياطية فقط) |
| 3 | أوزان consensus لـ ML/DL/RL | `_dynamic_ensemble_weights`: مزج 50/50 بين أوزان الوضع الثابتة وأوزان الأداء | `services/nexus_ml/traders_api.py:1505-1520` (الدرجة)، `:1523-1548` (المزج)، `:1551-1565` (الاستخدام) | لا | **نعم/غير مُثبت** — انظر §3 |
| 4 | ترقية الاستراتيجيات (Strategy Lab) | `PromotionRules` ترفع استراتيجية إلى `active` أو ترفضها؛ الفهرس مرتّب بـPF | `services/nexus_agents/research/registry.py:31`, `:95-100`, `:125-148`, `:305-306`, `:368-378` | لا | لا (باكتست قواعد على OHLCV)، لكن **synthetic محتمل** — انظر §4 |
| 5 | نشر «الاستراتيجية النشطة» وإعادة تخصيص الاقتناع | ترتيب حسب `PF × Sharpe` ثم كتابة `strategy:active:{symbol}`؛ A7 يقرأه ويعدّل الاقتناع ±10 | `services/nexus_agents/research/researcher.py:409-448`, `:452-488`؛ `services/nexus_agents/agents/arbitrator.py:46-64`, `:328-359`؛ `shared/strategy_engine.py:66-74` | لا | لا مباشرة؛ تعتمد على (4) |
| 6 | جدولة إعادة التقييم | دورة بحث كل ~30 دقيقة + إعادة تقييم كل 3 دورات؛ مُفعّلة | `services/nexus_agents/main.py:49`, `:51`, `:456-506`؛ `.env` (`NEXUS_RESEARCH_INTERVAL_SEC=1800`, `NEXUS_DISABLE_RESEARCH=0`) | لا | لا |
| 7 | مضاعفات النمط المؤسسي (risk) | `position_size_mult` و`ensemble_weight` من novelty/PELT على السعر فقط، تُضرب في حجم المركز | `services/nexus_features/institutional_features.py:185-226`, `:230-277`؛ `services/nexus_risk/main.py:650-680` (`:664-668`) | لا | لا (لا نموذج مُدرَّب — `Pelt.fit` معالجة إشارة) |
| 8 | أوزان ثابتة | `DEFAULT_WEIGHTS`، أوزان القواعد، أوزان الأوضاع | `services/nexus_ml/ensemble.py:45-52`, `:86-94`, `:260-280`؛ `services/nexus_ml/rule_based_signal.py:76-90`, `:272-284`؛ `services/nexus_ml/traders/trading_mode.py:163`, `:206` | لا | لا (ثوابت/إعداد) |
| 9 | `scripts/` | لا يوجد أي سكربت يحسب أو يعيد تخصيص أوزان محفظة؛ تدريب الـensemble مُغلق بالبوابة، وباكتست الاستراتيجية مُعطَّل | `scripts/train_ensemble_from_dataset.py:31`, `:39-41`؛ `scripts/backtest_strategy.py:257`؛ `scripts/train_traders_clean.py:200-208` | لا | لا |

**استبعاد `eco_*` إيجابياً:** البحث عن `eco_` داخل `services/nexus_ml/` أعاد ثلاث نتائج كلها في `dataset_gate.py:41,44,46` (تعريف العقد فقط)، و`:403-409` تفرض أن إدخال النموذج هو الـ40 بدون الثلاثية. مسارات الأوزان (3–8) لا تقرأ ميزات إطلاقاً؛ (4)–(6) تقرأ OHLCV فقط عند `:162-205` من `evaluator.py`.

---

## 3) البند H1 — أوزان الـensemble من pickles بلا provenance

**السلسلة كاملة:**

1. `_model_perf_score(perf)` يحسب درجةً من `profit_factor` و`win_rate` و`sharpe_ratio` ويُسقط النماذج غير المُدرَّبة (`:1512-1518`).
2. `_dynamic_ensemble_weights` يستدعيها على `_get_ml_trader().performance` / `_get_dl_trader().performance` / `_get_rl_trader().performance` (`:1531-1546`)، ثم `_compute_consensus` يستخدم الأوزان في التصويت (`:1558-1565`).
3. `_get_*_trader()` تُنشئ المتداول وتستدعي `.load()` مباشرة (`:166-187`) — **بدون أي استدعاء للبوابة أو فحص dataset**.
4. `.load()` يستعيد `_performance` من الـpickle كما هو:
   - `services/nexus_ml/traders/ml_trader.py:333-345` (`:344`)،
   - `services/nexus_ml/traders/dl_trader.py:496-508` (`:508`)،
   - `services/nexus_ml/traders/rl_trader.py:654-666` (`:666`).
5. خاصية `.performance` تُعيد **نسخة من المقاييس المخزّنة في الـpickle** وتُبقي قيم الباكتست الداخلية كما هي (`services/nexus_ml/traders/base_trader.py:248-263`, التعليق `:249-252`).

**دليل الفحص الثنائي (دون فكّ للـpickle ولا تنفيذ):** مسح `pickletools` للملفات الثلاثة الموجودة في `models_store/traders/` (`XGB_LGBM_SLTP.pkl`, `dl_transformer.pkl`, `rl_ppo.pkl`) يُظهر مفاتيح `win_rate`, `profit_factor`, `sharpe_ratio`, `train_samples`, `last_trained`, `is_fitted`, `feature_names` — **ولا يظهر أي `dataset_id` أو `content_hash` أو `approved_by` أو حالة بوابة**. أي أن هذه الأوزان تُحسب من مقاييس لا يمكن إثبات ارتباطها بـDataset معتمد وقت التحميل.

**ما يخفّف من حدة البند (للإنصاف):** عند إعادة التدريب عبر المسار المُغلق، تُحدَّث المقاييس من باكتست على بيانات البوابة وتُحفظ مجدداً في الـpickle (`services/nexus_ml/traders_api.py:1838-1849`, `:1957-1973`, `:2020-2032`)؛ وحارس التدريب قائم (`base_trader.py:205-224`). لكن هذا **لا يُثبت عند الإقلاع** أن الـpickle المحمّل حديث/معتمد، ولا يوجد رفض صريح إن كان قديماً.

**فصل المصادر (مهم):** المقاييس الحقيقية من صفقات MT5 محسوبة في `services/nexus_ml/traders/live_account_metrics.py:88-...` وتُعرض في `_live_payload` (`traders_api.py:648-679`) كـ`backtest_metrics` منفصلة — **لكن دالة الأوزان لا تستخدمها**. أي أن إعادة التخصيص «الحية» تغذّى من كاش الباكتاست الداخلي لا من أداء الحساب الفعلي.

---

## 4) البند H2 — إعادة تخصيص الاستراتيجية بمقاييس مُصنَّعة (مسار كامن)

- `StrategyEvaluator._evaluate_compute` يجرب باكتست حقيقي على OHLCV (`:101-153`)، ثم عند غياب البيانات: `allow_synthetic = os.getenv("NEXUS_ALLOW_SYNTHETIC_METRICS", "0") ...` (`:155-157`) ⇒ `_synthetic_metrics` تُنتج PF/Sharpe/WR عشوائية مُصنَّفة `synthetic` (`:317-361`)؛ وإلا `source="no_data"` (`:158`). ملاحظة: docstring الوحدة (`:5-12`) يوحي بأن البديل يعمل دائماً، بينما الكود مقيد بالمتغيّر.
- `_evaluate_and_save` ينسخ المقاييس بما فيها `evaluation_source` إلى السجل ثم يستدعي الترقية (`services/nexus_agents/research/researcher.py:508-527`).
- `StrategyRegistry.evaluate_and_promote` (`:368-378`) **لا تفحص `evaluation_source`**؛ تكفي مقاييس `PromotionRules` (`:125-148`) لرفع الاستراتيجية إلى `active`. `no_data` بصفر مقاييس يُرفض، لكن `synthetic` مُصمَّمة لتمرير العتبات (مثال `:330-345`).
- `_publish_active_strategy` يختار الأفضل بـ`PF × Sharpe` ويكتبه في Redis (`researcher.py:452-488`)؛ A7 يقرأ المفتاح ويضيف/يخصم اقتناعاً (`arbitrator.py:328-359`; `shared/strategy_engine.py:66-74`) — أي أن الأثر يصل إلى القرار الحي.
- الحالة الحالية: `.env:47` → `NEXUS_ALLOW_SYNTHETIC_METRICS=0` (وكذلك `.env.example:46`) ⇒ المسار **مغلق الآن**. لكنه:

  أ) متاح لمن يقلّب متغيّراً واحداً، ب) غير محجوب عند الترقية، ج) لا يوجد تمييز له في `PromotionRules` أو `evaluate_and_promote`. لذلك يُصنَّف «يحتاج حكم» لا «آمن».

---

## 5) ما يحتاج قرار حاكَم

| المعرّف | القرار المطلوب | الموضع |
|---|---|---|
| **H1** | فرض provenance عند تحميل المتداولين (رفض pickle بلا `dataset_id`/`content_hash`/حالة معتمدة، أو إعلان صريح أن أوزان الـensemble تُبنى من كاش الباكتست الداخلي وتجديدها حصراً عبر `/api/traders/train` المعتمد). الأفضل: تغذية الأوزان من `live_account_metrics` بدل `_performance`. | `traders_api.py:166-187`, `:1505-1548`; `ml_trader.py:333-345`; `dl_trader.py:496-508`; `rl_trader.py:654-666`; `base_trader.py:248-263` |
| **H2** | منع الترقية عندما `evaluation_source in {"synthetic","no_data"}` داخل `evaluate_and_promote`، أو تثبيت `NEXUS_ALLOW_SYNTHETIC_METRICS=0` بقرار موثّق ومنع تجاوزه. | `evaluator.py:155-158`, `:317-361`; `registry.py:368-378`; `researcher.py:508-527`; `.env:47` |
| **H3** | مطابقة وصف A12 بالتنفيذ: إمّا تنفيذ أدوات `strategy_optimizer`/`regime_allocator` فعلياً، أو تعديل `role` في الإعداد ليعكس أن الوكيل استشاري فقط. | `config/agents.yaml:227-245` مقابل `portfolio_strategist.py:33-113` |

**ملاحظة غير حرجة للعلم:** `institutional_features.py:191-195` يوصي بضرب قناعة الـensemble في `ml_ensemble_weight`، لكن لا يوجد مستهلك لهذا المفتاح داخل `nexus_ml` (grep). إذن مضاعف الجدة يؤثر على حجم المركز عبر `nexus_risk/main.py:664-668` فقط، لا على أوزان الإشارات. لا علاقة له بـ`eco_*` ولا بنماذج غير معتمدة.

---

## 6) الخلاصة النهائية

- **eco_*: نظيف.** الثلاثية مستبعدة من إدخال النموذج عند `:44-47` من `dataset_gate.py` ومفروضة عند `:403-409`؛ لا مسار أوزان يقرأها.
- **نماذج بلا بوابة: البند H1 قائم.** الأوزان تُحسب من مقاييس pickles محمّلة بلا إثبات هوية Dataset، رغم أن مسارات التدريب نفسها مغلقة (راجع `reports/post_contract40_path_audit.md`).
- **إعادة تخصيص بمقاييس مُصنَّعة: البند H2 كامن** (مغلق بالـenv حالياً لكن غير محجوب في منطق الترقية).
- **A12: البند H3 فجوة وصف/تنفيذ**؛ لا يوجد حقل وزن يكتبه الوكيل فعلياً.

**الحكم النهائي: يحتاج حكم** — لا يُنصح بإعلان «آمن» قبل بتّ H1 وH2 وH3.
