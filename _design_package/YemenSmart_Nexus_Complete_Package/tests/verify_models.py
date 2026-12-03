from pathlib import Path
import re

html = Path("/home/user/Nexus_Overview_Workspace.html").read_text(encoding="utf-8")

urls = re.findall(r'https?://[^\s"\'<>]+', html)
bad_urls = [u for u in urls if "www.w3.org" not in u and "localhost:9000" not in u]
assert not bad_urls, f"Found external URLs: {bad_urls}"

required_tokens = [
    # Module & sub-tabs
    'id="modelsModule"', 'id="modelsSubTabs"', 'data-mtab="ALL"', 'data-mtab="ML"',
    'data-mtab="DL"', 'data-mtab="RL"', 'data-mtab="HMM"', 'data-mtab="LSTM"', 'data-mtab="SENTIMENT"',
    # Arabic localized section labels
    "نسبة النجاح", "عامل الربح PF", "مؤشر شارب", "أقصى تراجع", "منحنى رأس المال", "العائد:",
    "العينات", "زمن التدريب", "متوسط الربح", "متوسط الخسارة", "التوقع الرياضي", "مؤشر سورتينو", "آخر تدريب", "أحدث الإشارات",
    # 1. ML XGBoost + LightGBM
    "XGB_LGBM_SLTP", "68.5%", "3.34", "40.06", "1.23", "13431", "5.11%",
    "99,762", "17.7s", "794.7p", "-517.1p", "381.6253", "37.75", "2026/11/25 12:52:35 ص",
    "XGB prob=[0.5056493878364563, 0.4943506121635437], SL=184.2,",
    # 2. DL Transformer-Encoder
    "Transformer_SLTP", "43.0%", "1.04", "1.68", "-0.1%", "1.11", "24499", "0.23%",
    "99,752", "1413.0s", "678.1p", "-492.7p", "11.0575", "1.75", "2026/11/23 3:23:09 ص",
    "Transformer probs=[0.4882226586341858, 0.0001006279198918491",
    # 3. RL PPO Agent
    "PPO_Trader", "33.6%", "1.05", "0.28", "1.36", "220", "0.01%",
    "64.6s", "2005.1p", "-966.7p", "32.8819", "0.17", "2026/11/23 3:29:33 ص",
    "لا توجد إشارات بعد",
    # 4. HMM Regime Detector
    "Hidden Markov Model", "مخطط انتقال الحالات (STATE TRANSITION GRAPH)", "TRENDING UP", "TRENDING DOWN", "RANGING", "HIGH VOLATILITY",
    # 5. LSTM Sequence Attention
    "lstm_sequence.pt", "Fitted · 24 features · seq 20", "آخر إشارة حية",
    "لا توجد بيانات كافية", "بانتظار ≥20 شمعة من تاريخ الخصائص الحيّة لبناء التسلسل...",
    "65.5%", "0.64", "رؤوس الانتباه", "الخصائص المدخلة", "0.001", "80",
    # 6. Sentiment News / FinBERT
    "غير مهيّأ — معطّل (Disabled)",
    "النموذج غير مدرّب — لا يوجد ملف مشاعر في models_store؛ يصوّت المجمّع بدونه",
    "الربط المخطط مستقبلاً (PLANNED WIRING P10+)", "models_store/XAUUSD/sentiment/", "nexus-news",
]

missing = [t for t in required_tokens if t not in html]
assert not missing, f"Missing tokens: {missing}"
print(f"verify_models.py PASSED! Checked {len(required_tokens)} verbatim + Arabic localized tokens and 0 external URLs.")
