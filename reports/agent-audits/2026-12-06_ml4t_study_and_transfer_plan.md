# دراسة ML4T وإمكانية نقل منهجياته إلى Nexus

- **التاريخ:** 2026-12-06
- **النطاق:** فحص وتحليل وإعداد خطة فقط — لا تنفيذ ولا تعديل على ملفات الإنتاج.
- **المصدر:** `stefan-jansen/machine-learning-for-trading`، الفرع `main`، الالتزام المفحوص `9f1f645aef3c8c93cadb495246f9769556d31c66` (الإصدار الثالث من الكتاب).
- **Nexus:** الفرع `main`، الالتزام `cfd3257fb9c2f212776298c66fee247f02cc40df`.
- **طريقة الفحص:** استنساخ جزئي (sparse) للمستودع إلى مجلد مؤقت، وقراءة الكود الفعلي (`.py` المصدَّرة من notebook) وليس README فقط.

---

## A. خريطة ML4T والتقنيات المفيدة

### A.1 طبيعة المستودع
- 27 فصلاً، الكود مزيج من notebooks وملفات `.py` بصيغة jupytext، مع Docker image مخصص (`ml4t`) وبيئة `uv`.
- الترخيص: **MIT** (ملف `LICENSE`، ومؤكد عبر GitHub API) — يسمح بإعادة الاستخدام مع حفظ الإشعار. لكن حزم `ml4t-*` على PyPI لها تراخيص مستقلة يجب التحقق منها قبل تضمينها.
- التبعيات الرئيسية من `pyproject.toml`: `polars`, `lightgbm`, `optuna`, `shap`, `torch`, `statsmodels`, `arch`, `vectorbt`, وحزم `ml4t-data/diagnostic/engineer/backtest/live/models`، إضافة إلى `exchange_calendars` و`pandas_market_calendars`.
- البيانات: ML4T يعتمد أسواق الأسهم الأمريكية (Nasdaq-100 minute bars, ETFs) عبر `ml4t-data`؛ بعض المزودين يحتاجون مفاتيح/اشتراكات. **لا صلة لها بذهب XAUUSD**، ولا يجوز افتراض صلاحيتها لتدريبنا.

### A.2 الفصول والتقنيات ذات الصلة المباشرة (بحسب الكود المفحوص)

| الفصل/الملف | التقنية | الدليل من الكود |
|---|---|---|
| `06_strategy_definition/02_cv_foundations.py` | Purged K-Fold وCPCV (Combinatorial Purged CV) مع label horizon وembargo | `CombinatorialCV(n_groups=6, n_test_groups=2, label_horizon=5, embargo_size=2)` (سطر ~958) |
| `utils/cv_splits.py` | Walk-forward حقيقي تقويمي: `WalkForwardCV` من `ml4t-diagnostic`، فجوة `label_horizon`، وpurge للتحقق الملامس لبداية الـholdout | `_purge_holdout_touching_validation` سطور 125–161 |
| `07_defining_the_learning_task/07_multiple_testing.py` | استخدام CPCV لتصحيح التعددية في الاختبارات | سطر ~1396 |
| `08_financial_features/05_feature_selection.py` | IC (Spearman)، t-stat بتصحيح Newey-West، فلترة ارتباط 0.9، تجميع هرمي وإزالة التكرار، BH-FDR، ثبات bootstrap، MDI/PFI | كامل الملف (908 سطراً) |
| `09_model_based_features/08_garch_volatility.py` | GARCH لتقلب مشروط | موجود ضمن sparse checkout |
| `09_model_based_features/09_har_rough_volatility.py` | تقلب محقق دقيق، تقديرات المدى (Garman-Klass/Parkinson/Rogers-Satchell/Yang-Zhang)، HAR بثلاث آفاق مع Newey-West، Hurst (R/S وDFA) | سطور 107–183، 542–683، 918–1045 |
| `11_ml_pipeline/04_nested_cv_hpo.py` | Nested walk-forward CV مع purge/embargo داخلي وخارجي + Optuna | `embargo_size=10` سطور 216، 515، 593 |
| `11_ml_pipeline/05_shap_analysis.py` و`12_gradient_boosting/08_shap_analysis.py` | تفسير النماذج بـSHAP | ضمن sparse checkout |
| `11_ml_pipeline/06_conformal_prediction.py` و`12_gradient_boosting/11_conformal_gbm.py` | Conformal prediction مع embargo بين التدريب والتقييس | `embargo_steps_from_buffer` سطور 110–146 |
| `16_strategy_simulation/11_sharpe_ratio_inference.py` | Probabilistic Sharpe Ratio | ضمن sparse checkout |
| `16_strategy_simulation/12_dsr_validation.py` | Deflated Sharpe Ratio (DSR)، PBO عبر CSCV، RAS | سطور 107–183، 905–930، 1148–1193 |
| `16_strategy_simulation/13_ras_protocol.py` و`14_cost_sensitivity.py` | RAS وتحليل حساسية التكاليف | ضمن sparse checkout |
| `18_transaction_costs/*` | تصنيف التكاليف، تقدير السبريد، أثر السوق، VWAP/TWAP، Almgren-Chriss، منحدر التكلفة | 12 ملفاً |
| `19_risk_management/*` | VaR/CVaR، استراتيجيات خروج، حجم مراكز عبر MAE/MFE، اختبار ضغط، كشف انحراف | 11 ملفاً |
| `26_mlops_governance/*` | مراقبة الانحراف offline/online، طرح آمن للنماذج، قواطع جهد، Feast، MLflow | 6 ملفات |
| `16_strategy_simulation/validation/` | تكافؤ محركات الاختبار الخلفي (vectorbt/ml4t/LEAN) | `adapters/*` |

### A.3 ما لا يستحق النقل إلى Nexus الآن
فصول التعلم العميق العامة (13)، العوامل الكامنة (14)، السببية (15)، بناء المحافظ (17)، النص/RAG/multi-agent (10، 22–24)، البيانات الاصطناعية (05)، التداول الحي (25) — لأن Nexus يملك بالفعل طبقة تنفيذ MT5 وخدمات حية، وأي إضافة هنا ستكون تكراراً أو تعقيداً غير مثبت بالفائدة.

---

## B. مقارنة تفصيلية: ML4T مقابل Nexus

| القدرة | ML4T (دليل) | Nexus (دليل) | الفجوة |
|---|---|---|---|
| تقسيم زمني أساسي | `WalkForwardCV` تقويمي + purge للـholdout (`utils/cv_splits.py`) | تقسيم زمني مع embargo في البوابة `dataset_gate.py` (سطور 519–535) وwalk-forward بفجوة في `fold_schedule.py` | متكافئ تقريباً في الأساس |
| CPCV / Purged K-Fold | `CombinatorialCV` (`02_cv_foundations.py`) | لا يوجد (البحث في الكود: لا ذكر لـcombinatorial/purged) | **فجوة** |
| تصحيح التعددية للنماذج/الاستراتيجيات | DSR، PBO، RAS (`12_dsr_validation.py`) | لا يوجد؛ `champion_gate.py` يعتمد حدود PF/DD/عدد صفقات فقط | **فجوة** |
| Hyperparameter Optimization | Optuna داخل nested CV (`04_nested_cv_hpo.py`) | `optuna>=4.0` موجود في `services/nexus_ml/requirements.txt` لكن لا كود يستخدمه | **فجوة (تبعية موجودة، غير مستخدمة)** |
| Feature selection | IC + FDR + clustering + stability (`05_feature_selection.py`) | أهمية MDI من `random_forest_features.py` فقط | **فجوة** |
| Uncertainty/Conformal | MAPIE-style conformal (`06_conformal_prediction.py`) | `mapie>=0.9` في requirements بلا استخدام | **فجوة** |
| Explainability | SHAP | لا يوجد | **فجوة** |
| نماذج التقلب | GARCH، HAR، roughness | مصنّف regime + ATR/BB؛ لا GARCH/HAR | فجوة جزئية |
| اختبار اقتصادي | محركات متعددة وتحليل تكاليف (`16`، `18`) | `backtester.py` بسيط: سبريد ثابت `spread_pips=1.5` و`pip_value=0.0001`، بلا slippage/commission/impact | **فجوة** |
| مراقبة الانحراف | PSI/KS وonline drift (`19/07`, `26/01-02`) | فحص بسيط في `portfolio_strategist._check_model_drift` | **فجوة** |
| التسميات | meta-labeling وtriple barrier (`07/03_label_methods.py`) | `labels.py::triple_barrier_labels` | متكافئ جزئياً |
| حوكمة النماذج | MLflow + rollout + circuit breakers | Dataset Gate + Champion Gate + MLflow اختياري | Nexus أقوى في الحوكمة الصارمة |
| التنفيذ | خوارزميات تنفيذ (Almgren-Chriss) | MT5 executor + PAPER interlock | Nexus أقوى عملياً في التنفيذ |
| جودة البيانات | `utils/data_quality.py` | فحوص البوابة (non-finite، تفرّد، splits) | متكافئ جزئياً |

**الخلاصة:** ML4T يتفوق في **منهجية البحث والقياس** (CV المتقدم، ضبط التعددية، اختيار الخصائص، التكاليف، المراقبة). Nexus يتفوق في **الحوكمة والتنفيذ الملموس**. النقل المفيد هو طبقة القياس، لا النماذج.

---

## C. المكونات التي تستحق النقل (مرتبة بالأولوية)

### P0-1: بروتوكول تقييم صارم (CPCV + DSR/PBO/RAS)
1. **الملفات الأصلية:** `06_strategy_definition/02_cv_foundations.py`، `16_strategy_simulation/12_dsr_validation.py`، `16_strategy_simulation/11_sharpe_ratio_inference.py`.
2. **الوصف:** توليد طيّات combinatorial مع purge/embargo، وحساب PSR/DSR/PBO/RAS من سلسلة العوائد مع عدّ التجارب.
3. **المشكلة في Nexus:** قياساتنا الأخيرة (AUC 0.73 للتقلب، 0.51 للاتجاه، محاولات LSTM) انتُقيت على نفس الـtest split؛ لا آلية رسمية لمعرفة هل النتيجة أفضل من أفضل نتيجة عشوائية بين عدة محاولات. `champion_gate` لا يعرف عدد التجارب.
4. **التوافق:** عالٍ؛ دوال numpy/scipy خالصة، يمكن تنفيذها داخل بيئة بحث منفصلة دون لمس الخدمات.
5. **التبعيات:** لا شيء جديد (نعيد تنفيذ DSR/PBO بأنفسنا ~100 سطر، أو نستخدم `ml4t-diagnostic` بعد التحقق من ترخيصه).
6. **الاختبار:** محاكاة كون عشوائي (100 استراتيجية) → يجب أن يعطي PBO ≈ 50% وDSR موزعاً منتظماً؛ ثم إعادة تحليل تجاربنا المسجلة.
7. **الفائدة/المخاطر:** تمنع اعتماد تحسين وهمي. الخطر: تضخيم العقوبة إذا أُسيء عدّ التجارب؛ لذلك يُسجَّل كل trial في ledger.

### P0-2: نموذج تكاليف واقعي وتحليل حساسية
1. **الملفات الأصلية:** `18_transaction_costs/01_cost_taxonomy.py`، `02_spread_estimation.py`، `12_commission_slippage_comparison.py`، `16_strategy_simulation/14_cost_sensitivity.py`.
2. **الوصف:** فصل السبريد/العمولة/الانزلاق/أثر السوق، وتقدير التكلفة من البيانات، ومنحنى حساسية للنتيجة.
3. **المشكلة:** `backtester.py` يستخدم سبريد ثابت و`pip_value=0.0001` (منطق فوركس) بدل السبريد الحقيقي المخزّن (`f_spread_real`) للذهب، بلا انزلاق أو عمولة. اختبارنا اليدوي أظهر أن التكاليف تقلب النتيجة من "واضح إيجابياً" إلى سالب.
4. **التوافق:** يستبدل/يوسع `SimpleBacktester` لاحقاً؛ في البحث ننفذ نسخة منفصلة تقرأ نفس OHLCV وتقارن.
5. **التبعيات:** لا شيء جديد (pandas/numpy).
6. **الاختبار:** تكافؤ: نفس الصفقات على نفس البيانات مع القديم والجديد؛ ثم منحنى PF مقابل مضاعف السبريد 0.5×–3×.
7. **الفائدة/المخاطر:** قرارات اقتصادية صادقة. الخطر: معايرة الانزلاق تحتاج بيانات تنفيذ حقيقية؛ نفترض افتراضاً محافظاً ونعلنه.

### P1-1: اختيار الخصائص والتحقق من التعددية
1. **الملف الأصلي:** `08_financial_features/05_feature_selection.py`.
2. **الوصف:** IC لكل خاصية، t-stat بتصحيح Newey-West، فلترة ارتباط، تجميع وإزالة تكرار، BH-FDR، ثبات bootstrap.
3. **المشكلة:** عقد الـ42 خاصية يحتوي مجموعات شديدة الارتباط (ADX/DI±/ATR/MACD)؛ لم نقس قط IC أو FDR لكل خاصية، وقرار إضافة/إزالة خاصية يتم يدوياً.
4. **التوافق:** عالٍ، لكن أي تغيير في العقد يجب أن يمر عبر Dataset Gate ونسخة dataset جديدة.
5. **التبعيات:** scipy/statsmodels (موجود scipy في ML requirements؛ statsmodels قد يحتاج إضافة في بيئة البحث فقط).
6. **الاختبار:** التشغيل على train+val فقط (حظر صريح للـtest)، ومقارنة القائمة المختارة بما يختاره النموذج الحالي.
7. **الفائدة/المخاطر:** تقليل الارتباط وتوثيق سبب كل خاصية. الخطر: حذف خاصية مفيدة دون إعادة تدريب كافية.

### P1-2: مراقبة الانحراف (Drift)
1. **الملفات الأصلية:** `19_risk_management/07_drift_detection.py`، `26_mlops_governance/01_drift_monitoring.py`، `02_online_drift_detection.py`.
2. **الوصف:** PSI/KS على الخصائص والتنبؤات، إنذار مبكر عند تغير التوزيع.
3. **المشكلة:** لا مراقبة فعلية لتوزيع الخصائص في الإنتاج؛ فحص واحد بسيط داخل `portfolio_strategist`.
4. **التوافق:** يمكن تنفيذها كسكربت بحثي يقرأ dataset وlog المخرجات؛ لاحقاً خدمة.
5. **التبعيات:** scipy فقط.
6. **الاختبار:** حقن انحراف اصطناعي (إزاحة/توسيع) والتحقق من نسبة الكشف ومعدل الإنذار الكاذب.
7. **الفائدة/المخاطر:** تحذير قبل تدهور النموذج. الخطر: إنذارات كاذبة تفقدها القيمة العملية.

### P1-3: خصائص تقلب HAR/GARCH
1. **الملف الأصلي:** `09_model_based_features/09_har_rough_volatility.py` (وأخوه GARCH).
2. **الوصف:** HAR بثلاث آفاق (يوم/أسبوع/شهر) بتقديرات مدى أدق، مع Hurst كمؤشر رخو.
3. **المشكلة:** الإشارة الوحيدة الحقيقية لدينا هي التقلب (AUC 0.745)؛ HAR نموذج خطي رخيص ومفسَّر قد يرفعها أو يقدم baseline معيارياً بديلاً عن الشبكة.
4. **التوافق:** عالٍ؛ تُحسب خارجياً في بيئة البحث كخصائص إضافية لتجربة، دون تغيير العقد الإنتاجي.
5. **التبعيات:** statsmodels (للـNewey-West) فقط إن أردنا التطابق التام؛ يمكن حساب OLS بـnumpy.
6. **الاختبار:** مقارنة AUC والدمج مع القاعدة الساذجة على val/test بنفس بروتوكول التقييم.
7. **الفائدة/المخاطر:** بديل مفسَّر ثابت. الخطر: التقلب قابل للتنبؤ أصلاً بـmedian بسيط (0.765)، فقد لا يضيف HAR شيئاً.

### P2-1: Nested CV + Optuna HPO
1. **الملف:** `11_ml_pipeline/04_nested_cv_hpo.py` و`12_gradient_boosting/04_optuna_tuning.py`.
2. **المشكلة:** معلمات LightGBM/XGBoost ثابتة يدوياً (`DEFAULT_PARAMS`)، بلا بحث منظم.
3. **التوافق:** `optuna` موجود بالفعل في requirements.
4. **التبعيات:** لا جديد.
5. **الاختبار:** nested (داخلي للضبط، خارجي للتقييم) مع embargo؛ النتيجة تُقيَّم بـDSR لا بـbest CV score.
6. **الفائدة/المخاطر:** تحسين هامشي. الخطر: overfitting سريع دون P0-1؛ لذلك الأولوية أقل.

### P2-2: Conformal prediction
1. **الملفات:** `11_ml_pipeline/06_conformal_prediction.py`، `12_gradient_boosting/11_conformal_gbm.py`.
2. **المشكلة:** لا فاصل ثقة لكل تنبؤ؛ القرار يستخدم ثقة النموذج الخام فقط.
3. **التوافق:** `mapie` موجود في requirements.
4. **الاختبار:** تغطية تجريبية على val (target coverage 90%) مع embargo.
5. **الفائدة/المخاطر:** إمكانية امتناع/حجم مركز. الخطر: حدود التغطية لا تعني حافة.

### P2-3: SHAP للتفسير
1. **الملفات:** `11_ml_pipeline/05_shap_analysis.py`، `12_gradient_boosting/08_shap_analysis.py`.
2. **المشكلة:** نعرف importance فقط، لا اتجاه/تفسير لكل تنبؤ.
3. **التبعيات:** `shap` (جديد).
4. **الاختبار:** تطابق ترتيب SHAP مع MDI على عينة صغيرة.
5. **الفائدة/المخاطر:** تشخيص أخطاء الفيزياء. الخطر: تكلفة حسابية وتفسير مضلل مع خصائص مترابطة.

### P3: ما يُؤجل
- VaR/CVaR واختبار الضغط وحجم المراكز MAE/MFE (`19_risk_management/01،03،06`) — مفيدة بعد وجود استراتيجية مقبولة.
- خوارزميات التنفيذ Almgren-Chriss/VWAP/TWAP (`18_transaction_costs/05،04`) — لأفق أطول وحجم أكبر.
- محركات التكافؤ (zipline/LEAN/vectorbt) — ثقيلة وموجهة للأسهم الأمريكية.
- Feast feature store، RL، RAG، agents.

---

## D. خطة تنفيذ مرحلية (بيئة بحث فقط)

كل الملفات تحت `research/ml4t_transfer/` ولا تُعدَّل أي خدمة إنتاجية.

**المرحلة 0 (الحالية):** هذا التقرير. توقف حتى موافقة صريحة.

**المرحلة 1 — بروتوكول التقييم (P0-1):**
- `research/ml4t_transfer/__init__.py`
- `research/ml4t_transfer/cpcv.py` — folds combinatorial مع purge/embargo من `fold_schedule.py` (إعادة استخدام الفاصل والوسيط الزمني).
- `research/ml4t_transfer/overfit.py` — PSR/DSR/PBO/RAS.
- `research/ml4t_transfer/trial_ledger.py` + `trial_ledger.jsonl` — كل تجربة تُسجَّل باسمها ومعلماتها.
- `research/ml4t_transfer/tests/test_cpcv.py`, `test_overfit.py`.
- **المخرج:** تقرير DSR/PBO لكل challenger سابق (regime، LSTM) مع عدد التجارب الحقيقي.

**المرحلة 2 — اختيار الخصائص (P1-1):**
- `research/ml4t_transfer/feature_selection.py` (IC، NW، FDR، clustering، bootstrap).
- `research/ml4t_transfer/tests/test_feature_selection.py`.
- **المخرج:** قائمة مرشحة + مبرر لكل خاصية، تُقرأ فقط من train+val.

**المرحلة 3 — التكاليف والاقتصاد (P0-2):**
- `research/ml4t_transfer/cost_model.py` (سبريد حقيقي + انزلاق + عمولة قابلة للضبط).
- `research/ml4t_transfer/economic_eval.py` (PF/DD/Sharpe مع فترات ثقة bootstrap، حساسية التكاليف).
- `research/ml4t_transfer/tests/test_cost_model.py`.
- **المخرج:** إعادة تقييم أي مرشح من المرحلتين 1–2، مع منحنى PF مقابل التكلفة.

**المرحلة 4 (اختيارية، بعد نجاح 1–3):**
- `research/ml4t_transfer/hpo.py` (Optuna nested CV)، `conformal.py` (MAPIE)، `shap_report.py`، `har_vol.py`.
- لا شيء منها يلمس الإنتاج.

**ما لن يُنشأ:** لا شاشة dashboard جديدة، لا API جديد، لا خدمة جديدة، لا تعديل على `dataset_gate.py` أو `champion_gate.py` أو `ensemble.py`، لا نسخة dataset جديدة في هذه المرحلة.

---

## E. خطة الاختبارات ومعايير القبول والرفض

### اختبارات الوحدة
- `cpcv.py`: كل طيّة تحقق (train_end، val_start) بفجوة ≥ horizon+1؛ لا تداخل بين val؛ إعادة الإنتاج ببذرة 42.
- `overfit.py`: على كون عشوائي (SR=0) → PBO يتراوح حول 50% (فاصل 95%: 35–65% لعشر محاكيات)؛ DSR موزع منتظم تحت العدم؛ على كون ذي حافة → PBO منخفض.
- `feature_selection.py`: خاصية مكررة تماماً تُحذف؛ خاصية ضوضاء صرفة لا تعبر FDR في ≥90% من البذور.
- `cost_model.py`: PF يتراجع أحادياً مع زيادة التكلفة؛ لا صفقة تكلفتها سالبة.

### معايير القبول لمرشح (تُكتب مسبقاً قبل أي تشغيل)
1. PBO < 0.25.
2. DSR ≥ 0.95 مع عدد التجارب المسجّل كله.
3. صافي PF ≥ 1.2 على بيانات لم تُستخدم في اختيار الخصائص أو الضبط.
4. يبقى PF > 1 عند 1.5× السبريد الحقيقي.
5. ≥ 100 صفقة، وMax DD ضمن حدود `GatePolicy` الحالية.
6. الاستقرار عبر الأثلاث الزمنية: لا ثلث بخسارة صافية.

### معايير الرفض
- فشل أي بند أعلاه → رفض وعدم الترقية، مع توثيق السبب.
- أي استخدام لبيانات test في الاختيار أو الضبط → إبطال التجربة بالكامل.
- أي انحراف عن البوابة (تجاوزها أو تخفيفها) → رفض فوري.

---

## F. تقدير الموارد والتبعيات والتكاليف

| المورد | التقدير |
|---|---|
| التبعيات الموجودة في Nexus ML | `optuna`، `mapie`، `mlflow`، `torch`، `lightgbm`، `sklearn`، `xgboost`، `scipy` — جاهزة |
| تبعيات جديدة مطلوبة فقط للمرحلتين 1 و3 | لا شيء |
| تبعيات اختيارية لاحقة | `shap` (P2-3)، `statsmodels` (HAR/Newey-West)، `arch` (GARCH) |
| حزم ML4T | `ml4t-diagnostic` وغيرها: تراخيص مستقلة تحتاج تحققاً؛ التفضيل إعادة تنفيذ الأجزاء الصغيرة |
| البيانات | لا شراء؛ ML4T بيانات أسهم أمريكية لا تصلح للذهب. نستخدم `ds_aeac0989781c07b48734354a` فقط |
| الحوسبة | 45,420 صفاً: كل تجربة دقائق؛ CPCV بـ15 طيّة × نموذج ~ساعة كحد أقصى؛ HPO ساعات |
| الوقت البشري | مرحلة 1: 1–2 يوم، مرحلة 2: يوم، مرحلة 3: 1–2 يوم، مرحلة 4: اختيارية |

**تكلفة الصيانة:** منخفضة إذا بقيت الأكواد في `research/` ولا تُدمج في الخدمات إلا بعد إثبات الفائدة.

---

## G. التوصية النهائية

### ما ننفذه (بعد موافقتك)
1. **المرحلة 1:** بروتوكول التقييم (CPCV + DSR/PBO/RAS + trial ledger) — أعلى قيمة، بلا تبعيات جديدة، ويعالج مباشرة أكبر ضعف منهجي ظهر في تجاربنا.
2. **المرحلة 3:** نموذج التكاليف والتقييم الاقتصادي — لأن كل نتائجنا الاقتصادية الحالية تتأثر بسبريد ثابت غير واقعي.
3. **المرحلة 2:** اختيار الخصائص والتحقق من FDR.
4. لاحقاً فقط عند الحاجة: HAR، HPO، conformal، SHAP، drift.

### ما نتركه
- كل فصول التعلم العميق العامة والنص/RAG/agents/RL/portfolio/Feast ومحركات الاختبار الخلفي المتعددة: تكرار أو تعقيد بلا فائدة مثبتة لهذا النظام.
- لا نقل «نماذج ML4T» إلى الإنتاج. النقل المقترح هو **منهجية القياس**.

### ما لا أدّعيه
- لا حافة تداول. ML4T لا يغيّر حقيقة أننا لم نجد إشارة اتجاه (AUC ≈ 0.50) ولا ربحاً صافياً بعد التكاليف. ما سيضيفه هو **قدرة أعلى على رفض ما ليس حافة** وقبول ما يثبت أنه كذلك.

---

### حالة التنفيذ
- لم يُعدَّل أي ملف إنتاجي.
- لم تُشغَّل أي تدريبات أو خدمات.
- لم تُجرَ أي عمليات Git كتابية.
- التقرير محفوظ محلياً فقط.
