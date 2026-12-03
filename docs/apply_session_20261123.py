# -*- coding: utf-8 -*-
# Re-apply the 2026-11-23 session updates to docs/progress.json atomically.
# (The SMB write of this file was truncated mid-write and the file went empty;
# the pre-session backup was restored first. This script re-applies ONLY the
# deltas of this session, then replaces the file atomically via os.replace.)
# Run from the project root:
#   .venv\\Scripts\\python.exe docs\\apply_session_20261123.py
import json, os

HERE = os.path.dirname(os.path.abspath(__file__))
P = os.path.join(HERE, "progress.json")

d = json.load(open(P, encoding="utf-8"))

# --- meta ---
d["meta"]["last_updated"] = "2026-11-23T21:50:00Z"
d["meta"]["updated_by"] = "session-20261123-i022-resilience"

# --- current ---
d["current"]["task_id"] = "P17-COMPLETED+I-022-CLOSED"
d["current"]["checkpoint"] = (
    "جلسة 2026-11-23 (2): I-022 أُغلق كاملًا بتحقق حي حاسم — جلسة تيك مستمرة "
    "(MT5 يُهيأ مرة واحدة، صفر spawn/0.5s بدل ~120/د)، مهل Redis لكل الخدمات، "
    "وحلقة تيك لا تموت بعد انقطاع (كشفها اختبار إغلاق الجسر جولتين: الجولة 2 "
    "20:56Z→20:58Z استرداد ذاتي خلال ~80ث وتِكات حية مستمرة بعده). "
    "رقع: mt5_worker.py + mt5_connector.py + redis_client.py "
    "(backups .backup-i022-20261123-144845) + إصلاحا متابعة (تصفير الرمز؛ "
    "while True للحلقة). أداة restart_nexus_service.ps1 — run.py يُحيي الخدمة "
    "المقتولة بالبيئة الصحيحة. التدريب سليم كما هو: ML 69.9%/3.62، "
    "DL 43.0%/1.04، RL 33.6%/1.05 على ds_2873c9c9c4f6c5bdc68ca862."
)
d["current"]["next"] = [
    "P10 Demo (المرحلة 12، NOT_STARTED): تشغيل ورقي حي على الديمو — السوق مفتوح، نظام paper حي مع صفقة مفتوحة؛ يشمل مراقبة loss-cap وI-007 (اختبار الحد اليومي 5/5)",
    "قرار المالك: T17.6 مصادر نصية FinBERT — yfinance GC=F أولًا (صفر تكلفة) ثم Finnhub",
    "issue لاحق: شموع D1 عبر :9001 فيها تجميعان متداخلان لكل يوم (أثر مصدرين)",
    "I-020 مفتوح — غير حاجب للـP10",
]
d["current"]["next_step"] = (
    "P10 Demo على OneRoyal (المرحلة 12): تشغيل ورقي حي + مراقبة loss-cap/I-007. "
    "بعدها بقرار المالك: T17.6 FinBERT ثم issue D1 المتداخلة."
)

# --- move I-022 and I-001 from open to closed ---
def _close(d, iid, resolved_text):
    for i, it in enumerate(d["open_issues"]):
        if it.get("id") == iid:
            it["resolved"] = resolved_text
            it["status"] = "CLOSED"
            d["closed_issues"].append(d["open_issues"].pop(i))
            return True
    return False

# I-022: rewrite its entry with the full closure evidence, then close it
entry = None
for it in list(d["open_issues"]):
    if it.get("id") == "I-022":
        entry = it
        break
if entry is None:  # maybe already closed by an earlier partial apply
    for it in d["closed_issues"]:
        if it.get("id") == "I-022":
            entry = it
            break
if entry is not None:
    entry["issue"] = (
        "متانة ناشر OHLCV وحلقة التيك: (أ) نداءات Redis داخل الناشر بلا timeout "
        "صريح — تعليق محتمل صامت؛ (ب) stream_ticks يبني mt5_worker subprocess كل "
        "0.5s. الحادثة: الناشر تجمد 01:25→02:40Z بعد انقطاع جسر MT5."
    )
    entry["severity"] = "medium"
    entry["patches"] = [
        "mt5_worker.py: جلسة مستمرة (--session --symbol --broker-symbol) — تهيئة MT5 مرة واحدة ثم طلب/استجابة JSON سطراً بسطر؛ backups .backup-i022-20261123-144845",
        "mt5_connector.py: جلسات تيك حية لكل رمز بدل spawn+login كل 0.5s، مهل (init 45s/tick 10s)، backoff حتى 5s، respawn نظيف عند الانهيار",
        "redis_client.py: socket_connect_timeout=5 + socket_timeout=10 + health_check_interval=30 — التعليق الصامت أصبح استثناءً يُلتقط",
        "إصلاح متابعة 1: سطران مكرران في mt5_worker.main() كانا يصفرّان symbol داخل الجلسة — أُزيلا؛ اشتغل فوراً بلا إعادة تشغيل",
        "إصلاح متابعة 2: حلقة stream_ticks كانت تموت نهائياً بعد استنفاد _reconnect عند انقطاع MT5 — أصبحت while True، وإعادة تهيئة MT5 داخل _start_session، وانهيار worker يُعالج JSONDecodeError→respawn",
    ]
    entry["evidence"] = {
        "tick_session": "mt5.tick_session_started (XAUUSDs) 20:24:26Z ثم صفر أخطاء — جلسة واحدة مستمرة وتِكات حية عبر /api/data/ticks",
        "redis_timeouts": "الخدمات الأربع healthy عبر دورتين كاملتين بعد النافذة بلا تعليق صامت",
        "publisher": "شموع M15 طازجة باستمرار بعد النافذة",
        "spawn_measurement": "صفر spawn لكل تكة — جلسة واحدة لكل رمز بدل ~120/دقيقة",
        "bridge_close_test": "جولتان: الجولة 1 كشفت موت الحلقة نهائياً بعد استنفاد _reconnect (أُصلحت)؛ الجولة 2 20:56Z→20:58Z: استرداد ذاتي ~80ث وتِكات حية مستمرة 23:00→23:01Z",
    }
    _close(d, "I-022", "أُغلق 2026-11-23 بتحقق حي حاسم — الدليل الكامل في entry.evidence والرقع الخمس أعلاه")

_close(d, "I-001", "أُغلقت بواسطة إغلاق I-022 — نفس العلة (موت الناشر/الحلقة بعد انقطاع MT5) عولجت بجلسات تيك مستمرة + حلقة while True + respawn، مثبت باختبار إغلاق الجسر جولتين (استرداد ذاتي ~80ث)")

# --- atomic write ---
tmp = P + ".tmp"
with open(tmp, "w", encoding="utf-8") as f:
    json.dump(d, f, ensure_ascii=False, indent=2)
os.replace(tmp, P)
print("OK; open:", [x["id"] for x in d["open_issues"]], "| closed tail:", [x["id"] for x in d["closed_issues"]][-4:])
