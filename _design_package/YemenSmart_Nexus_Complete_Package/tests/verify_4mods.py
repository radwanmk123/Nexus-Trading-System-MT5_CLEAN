from pathlib import Path
import re

html = Path("/home/user/Nexus_Overview_Workspace.html").read_text(encoding="utf-8")

start = html.index('<div id="compareModule"')
end = html.index("<!-- FOOTER -->")
chunk = html[start:end]
for tag in ["section", "div", "table", "svg", "aside"]:
    opens = len(re.findall(rf"<{tag}\b", chunk))
    closes = len(re.findall(rf"</{tag}>", chunk))
    assert opens == closes, f"Unbalanced <{tag}>: {opens} vs {closes}"

tokens = [
    # Compare
    'id="compareModule"', "مقارنة النماذج — Model Comparison", "GenAI vs ML vs Deep Learning vs RL", "تدريب جميع النماذج",
    "لوحة الصدارة (بحسب مؤشر شارب)", "ML (XGB+LGB)", "Deep Learning (Transformer)", "Reinforcement Learning (PPO)",
    "GenAI Agents", "تراكب منحنيات رأس المال", "تفصيل المقاييس", "خط أنابيب من 12 وكيلاً مع مناظرة وتحكيم",
    "تعزيز التدرّج مع انحدار وقف الخسارة وجني الربح", "مشفّر محوّلات Transformer مع آلية الانتباه", "تدرّج السياسة مع مكافأة معدّلة لنسبة العائد/المخاطرة",
    # History
    'id="historyModule"', "سجل الصفقات — Trade History", "تصدير CSV", "$-1402.46", "1h 41m",
    "$-350.62", "1.73", "$-130.32", "$-787.71",
    "لا توجد صفقات مسجّلة لهذه الفترة. ابدأ جلسة تداول لعرض السجل.",
    # Data Import (Compact horizontal dock + 4 KPIs)
    'id="importModule"', "ed-imp-kpis", "ed-imp-split", "ed-imp-dock", "استيراد البيانات التاريخية الذكي", "2026-11-26 21:06 UTC", "بدء الاستيراد / التحديث",
    "100000", "101883", "+354", "72217", "+118", "35699", "18298", "+30", "9172", "+8", "1528", "+1", "158",
    # Settings (2-column compact main grid + category filter tabs + collapse-all + Arabic)
    'id="settingsModule"', "ed-cfg-main", 'id="cfgCatTabs"', 'id="btnCfgCollapseAll"', "لوحة الإعدادات — إعدادات التداول والنماذج", "بدون قيم ثابتة · كل المعاملات قابلة للتعديل الفوري", "حفظ الكل",
    "العتبات الديناميكية (TradeMemory)", "التجاوزات اليدوية (Overrides)", "التشغيل الأساسي", "الاتصالات والربط", "وكلاء الذكاء GenAI", "ذاكرة الصفقات", "الإشارات وجودتها", "نواة التداول", "المخاطر والتحجيم",
    "النماذج والتدريب", "الاختبار الخلفي", "الإشعارات", "الارتباط متعدد الأصول",
    "أرضية SL × ATR", "أقصى إزاحة ATR", "أرضية القناعة الدنيا", "فاصل دورة البحث",
    "1800", "http://localhost:9000", "env: DEEPSEEK_API_KEY", 'id="headerPulseDeck"', 'id="pulseCardA"', 'id="pulseCardB"', 'id="pulseCardC"', 'id="btnPulsePause"',
]
missing = [t for t in tokens if t not in html]
assert not missing, f"Missing verbatim tokens: {missing}"
for gone in ["Roadmap", "Capabilities", "placeholderModule", "btnPhTo", "ed-demo-pill", "ed-brand-title"]:
    assert gone not in html, f"Stray {gone}"
print(f"verify_4mods.py PASSED! Balanced HTML tags + {len(tokens)} tokens across Compare, History, compact Data Import, 2-col Settings.")
