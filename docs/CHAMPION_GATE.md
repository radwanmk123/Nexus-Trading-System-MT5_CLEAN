# بوابة جودة النماذج — Champion Gate

**الغرض:** لا يدخل نموذج إلى الإنتاج لأنه «دُرِّب»، بل لأنه **أثبت أنه أفضل**.
يُغلق هذا البند TR-19 في `docs/TRAINING_REVIEW_2026-12-04.md`.

## المشكلة التي يحلها

قبل 2026-12-04 كان `_train_and_backtest_sync` ينفّذ `trader.save()` مرتين —
قبل الباكتيست وبعده — بلا أي شرط. النتيجة:

- نموذج أسوأ من سابقه يستبدل النموذج العامل.
- عند إعادة تشغيل الخدمة يُحمَّل التراجع بصمت، والمقاييس تبدو «طبيعية».
- لا سجل يوثّق لماذا استُبدل النموذج، ولا نسخة للتراجع.

## المسار الآن

```
تدريب → challenger/XGB_LGBM_SLTP.pkl      (ملف مؤقت، الإنتاج لم يُلمس)
      → باكتيست على test split
      → Champion Gate (حكم)
          ├─ رفض → الإنتاج كما هو + سطر في gate_ledger.jsonl + trader.load(الإنتاج)
          └─ قبول → archive/<الاسم>.<طابع>.pkl ثم استبدال الإنتاج
```

## معايير الحكم

تُقاس على **مقاييس اقتصادية** من الباكتيست، لا على accuracy (القاعدة الحاكمة في
`docs/EDGE_SEARCH_REPORT.md`: «PF>1.15 بعد التكاليف»).

| الشرط | الافتراضي | متغيّر البيئة | رمز الرفض |
|---|---|---|---|
| أقل عدد صفقات | 30 | `NEXUS_GATE_MIN_TRADES` | `INSUFFICIENT_TRADES` |
| PF محسوب | > 0 | — | `NO_PROFIT_FACTOR` |
| عتبة PF مطلقة | 1.15 | `NEXUS_GATE_MIN_PF` | `BELOW_ABSOLUTE_PF` |
| أقصى تراجع | 35% | `NEXUS_GATE_MAX_DD` | `DRAWDOWN_EXCEEDED` |
| عدم التراجع أمام العامل | إلزامي | `NEXUS_GATE_BEAT_CHAMPION` | `WORSE_THAN_CHAMPION` |
| هامش تسامح | 0.0 | `NEXUS_GATE_CHAMPION_TOLERANCE` | — |
| تعطيل البوابة كلياً | مفعّلة | `NEXUS_CHAMPION_GATE=false` | `GATE_DISABLED` |

رموز القبول: `FIRST_CHAMPION` (لا نموذج عامل سابق)، `BEATS_CHAMPION`.

## أين تراها

`GET /api/traders/status` (ومنه `/api/ml/traders/status`) صار يحوي مفتاح `gate`:

```json
{
  "gate": {
    "enabled": true,
    "policy": {"min_profit_factor": 1.15, "min_trades": 30, "max_drawdown": 0.35},
    "champions": ["XGB_LGBM_SLTP.pkl"],
    "pending_challengers": [],
    "archived": ["XGB_LGBM_SLTP.20261204-183556.pkl"],
    "recent_verdicts": [{"code": "BEATS_CHAMPION", "promoted": true, "metrics": {"profit_factor": 1.42}}]
  }
}
```

من سطر الأوامر:

```bat
.venv\Scripts\python.exe -m services.nexus_ml.champion_gate --status
.venv\Scripts\python.exe -m services.nexus_ml.champion_gate --evaluate --model XGB_LGBM_SLTP.pkl
```

## سلوك الإنتاج عند الرفض

عند رفض المرشّح لا يبقى النموذج المرفوض في الذاكرة: يُعاد تحميل النموذج العامل
من القرص (`trader.load(production_path)`)، ويُعاد حكم البوابة داخل مفتاح
`gate` في مقاييس التدريب ليظهر في اللوحة.

## السلامة

- البوابة **لا تحذف** المرشّح المرفوض؛ يبقى في `challenger/` للمراجعة.
- كل ترقية تُرشف النموذج السابق في `archive/` ⇒ التراجع دائماً بيدك.
- السجل `gate_ledger.jsonl` إلحاقي فقط، ويتجاهل السطر التالف بلا إسقاط الملف.
- البوابة لا تلمس Redis ولا قاعدة البيانات؛ ملفات فقط.

## أدلة مقاسة (تشغيل فعلي)

| الحالة | النتيجة |
|---|---|
| باكتيست PF=0.717 (97 صفقة) | رفض `BELOW_ABSOLUTE_PF`، **لم يُنشأ ملف إنتاج**، المرشّح باقٍ |
| أول تدريب PF=1.42 | قبول `FIRST_CHAMPION`، أُنشئ ملف الإنتاج |
| نفس المقاييس مرة ثانية | قبول `BEATS_CHAMPION`، أُرشف السابق في `archive/` |
| PF=1.20 أمام عامل 1.42 | رفض `WORSE_THAN_CHAMPION`، **ملف الإنتاج لم يتغيّر بايتاً واحداً** |

## ملاحظة

البوابة تحكم على أرقام الباكتيست. إن كان `NEXUS_GATE_MIN_PF` أعلى من أي نتيجة
تحصل عليها فعلاً، فالنظام سيبقى على النموذج العامل — وهذا **صحيح ومقصود**:
لا ترقية بلا حافة. لتجربة العتبة مؤقتاً استخدم متغيّر البيئة لا تعديل الكود.
