"""Champion Gate (2026-12-04) — بوابة جودة قبل ترقية أي نموذج.

الخلفية (TR-19 في docs/TRAINING_REVIEW_2026-12-04.md):
``_train_and_backtest_sync`` كان يكتب النموذج على القرص مرتين — قبل الباكتيست
وبعده — بلا أي شرط. نموذج أسوأ من سابقه أو من baseline يُستبدل به النموذج
العامل، وعند إعادة التشغيل يُحمَّل التراجع بصمت.

هذه الوحدة تفصل مسارين:

    challenger  →  حكم البوابة  →  champion
    (ملف مؤقت)     (مقارنة)        (ملف الإنتاج)

- **لا يُلمس ملف الإنتاج إلا بعد اجتياز الحكم.** النموذج المُدرَّب يُكتب في
  ``challenger/`` ؛ الإنتاج (``champion``) يبقى كما هو عند الرفض.
- **معايير الجودة تُقاس على مقاييس الباكتيست الاقتصادية** (PF، expectancy،
  عدد الصفقات) لا على accuracy — حسب القاعدة الحاكمة في
  ``docs/EDGE_SEARCH_REPORT.md``.
- **بوابة مزدوجة:** عتبات مطلقة (PF ≥ 1.15 مثلاً) + عدم التراجع أمام
  النموذج العامل (لا تُرقّي نموذجاً أسوأ من الحالي).
- **الرفض مسجَّل لا صامت:** كل حكم يُكتب في ``gate_ledger.jsonl`` مع السبب
  والأرقام، ليظهر في اللوحة وفي المراجعة.

الوحدة نقية (لا Redis ولا شبكة ولا قاعدة بيانات): تتعامل مع ملفات وdict فقط،
فتكون قابلة للاختبار مباشرة وللاستخدام من API أو CLI.

الاستخدام البرمجي:
    from services.nexus_ml.champion_gate import promote_if_better
    verdict = promote_if_better(
        champion_path=Path("models_store/traders/XGB_LGBM_SLTP.pkl"),
        challenger_path=Path("models_store/traders/challenger/XGB_LGBM_SLTP.pkl"),
        metrics={"profit_factor": 1.31, "expectancy": 0.22, "total_trades": 412},
        model_type="ml",
    )
    if not verdict.promoted:
        log.info("rejected: %s", verdict.reason)

الاستخدام من CLI:
    python -m services.nexus_ml.champion_gate --status
    python -m services.nexus_ml.champion_gate --reset --model-type ml
"""
from __future__ import annotations

import json
import logging
import os
import shutil
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

# ── العتبات ──────────────────────────────────────────────────────────────────
# القيم الافتراضية مأخوذة حرفياً من القاعدة الحاكمة في docs/EDGE_SEARCH_REPORT.md:
# «الحكم الاقتصادي في backtest بنظام SL/TP فعلي (PF>1.15 بعد التكاليف)».
DEFAULT_MIN_PROFIT_FACTOR = 1.15
DEFAULT_MIN_TRADES = 30
DEFAULT_MAX_DRAWDOWN = 0.35

LEDGER_NAME = "gate_ledger.jsonl"
CHALLENGER_DIR = "challenger"


def _env_float(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, default))
    except (TypeError, ValueError):
        return default


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, default))
    except (TypeError, ValueError):
        return default


@dataclass
class GatePolicy:
    """عتبات الحكم. تُقرأ من البيئة لتتيح ضبطها بلا تعديل كود."""

    min_profit_factor: float = field(
        default_factory=lambda: _env_float("NEXUS_GATE_MIN_PF", DEFAULT_MIN_PROFIT_FACTOR)
    )
    min_trades: int = field(
        default_factory=lambda: _env_int("NEXUS_GATE_MIN_TRADES", DEFAULT_MIN_TRADES)
    )
    max_drawdown: float = field(
        default_factory=lambda: _env_float("NEXUS_GATE_MAX_DD", DEFAULT_MAX_DRAWDOWN)
    )
    # لا تُرقّي نموذجاً أسوأ من العامل: هامش تسامح صغير لتفادي التذبذب
    must_beat_champion_pf: bool = field(
        default_factory=lambda: os.getenv("NEXUS_GATE_BEAT_CHAMPION", "true").lower() == "true"
    )
    champion_pf_tolerance: float = field(
        default_factory=lambda: _env_float("NEXUS_GATE_CHAMPION_TOLERANCE", 0.0)
    )
    # إن كان النموذج العامل غير موجود (أول تدريب) تُطبَّق العتبات المطلقة فقط
    enabled: bool = field(
        default_factory=lambda: os.getenv("NEXUS_CHAMPION_GATE", "true").lower() != "false"
    )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class GateVerdict:
    """نتيجة الحكم — تُسجَّل وتُعاد للمستدعي."""

    model_type: str
    promoted: bool
    reason: str
    code: str
    metrics: dict[str, float] = field(default_factory=dict)
    champion_metrics: dict[str, float] | None = None
    policy: dict[str, Any] = field(default_factory=dict)
    ts: str = ""
    model_path: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


# ── أدوات الملفات ────────────────────────────────────────────────────────────

def challenger_path_for(champion_path: Path) -> Path:
    """ملف المرشّح: بجانب الإنتاج داخل مجلد فرعي challenger/."""
    champion_path = Path(champion_path)
    return champion_path.parent / CHALLENGER_DIR / champion_path.name


def archive_path_for(champion_path: Path, ts: float | None = None) -> Path:
    """نسخة النموذج العامل السابق قبل استبداله (تراجع ممكن دائماً)."""
    champion_path = Path(champion_path)
    stamp = time.strftime("%Y%m%d-%H%M%S", time.localtime(ts or time.time()))
    return champion_path.parent / "archive" / f"{champion_path.stem}.{stamp}{champion_path.suffix}"


def _ledger_path(base_dir: Path) -> Path:
    return Path(base_dir) / LEDGER_NAME


def read_ledger(base_dir: Path, limit: int = 50) -> list[dict[str, Any]]:
    """آخر الأحكام (الأحدث أولاً) — تُستهلك في اللوحة والتشخيص."""
    path = _ledger_path(base_dir)
    if not path.exists():
        return []
    rows: list[dict[str, Any]] = []
    try:
        with open(path, "r", encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    rows.append(json.loads(line))
                except json.JSONDecodeError:
                    continue  # سطر تالف لا يُسقط السجل
    except OSError:
        return []
    return list(reversed(rows))[:limit]


def _append_ledger(base_dir: Path, verdict: GateVerdict) -> None:
    path = _ledger_path(base_dir)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(verdict.to_dict(), ensure_ascii=False) + "\n")
    except OSError:
        logger.warning("champion_gate: تعذّر كتابة السجل %s", path, exc_info=True)


def _champion_metrics(champion_path: Path) -> dict[str, float] | None:
    """مقاييس النموذج العامل من ملفه (pickle يحوي performance)."""
    if not champion_path.exists():
        return None
    try:
        import pickle

        with open(champion_path, "rb") as fh:
            state = pickle.load(fh)
        perf = state.get("performance") if isinstance(state, dict) else None
        if perf is None:
            return None
        if hasattr(perf, "__dict__"):
            perf = vars(perf)
        if not isinstance(perf, dict):
            return None
        return {
            # None يُبقى None => NO_PROFIT_FACTOR، لا صفر مضلّل.
            "profit_factor": (
                None if perf.get("profit_factor") is None
                else float(perf.get("profit_factor") or 0.0)
            ),
            "expectancy": float(perf.get("expectancy", 0.0) or 0.0),
            "win_rate": float(perf.get("win_rate", 0.0) or 0.0),
            "max_drawdown": float(perf.get("max_drawdown", 0.0) or 0.0),
            "total_trades": float(perf.get("total_trades", 0) or 0),
        }
    except Exception:
        logger.warning("champion_gate: تعذّرت قراءة مقاييس النموذج العامل", exc_info=True)
        return None


# ── الحكم ────────────────────────────────────────────────────────────────────

def evaluate(
    metrics: dict[str, Any],
    champion_metrics: dict[str, float] | None,
    policy: GatePolicy | None = None,
    model_type: str = "ml",
) -> GateVerdict:
    """يحكم على المرشّح بلا لمس أي ملف (دالة نقية — قابلة للاختبار)."""
    policy = policy or GatePolicy()
    m = {k: float(v or 0.0) for k, v in metrics.items()
         if isinstance(v, (int, float)) and k in
         ("profit_factor", "expectancy", "win_rate", "max_drawdown", "total_trades")}

    def _verdict(promoted: bool, code: str, reason: str) -> GateVerdict:
        return GateVerdict(
            model_type=model_type,
            promoted=promoted,
            reason=reason,
            code=code,
            metrics=m,
            champion_metrics=champion_metrics,
            policy=policy.to_dict(),
            ts=time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        )

    if not policy.enabled:
        return _verdict(True, "GATE_DISABLED",
                        "البوابة معطّلة عبر NEXUS_CHAMPION_GATE=false — تُرقّى بلا فحص")

    trades = m.get("total_trades", 0.0)
    if trades < policy.min_trades:
        return _verdict(False, "INSUFFICIENT_TRADES",
                        f"عدد الصفقات {int(trades)} < الحد الأدنى {policy.min_trades} — "
                        "لا يمكن الحكم اقتصادياً على عيّنة أصغر")

    # F-profit_factor (2026-12-04): None = غير معرَّف (ربح بلا خسائر).
    # يجب ألا يُفسَّر كصفر ولا أن يُسقط الكود بـ TypeError.
    raw_pf = m.get("profit_factor")
    if raw_pf is None:
        return _verdict(False, "NO_PROFIT_FACTOR",
                        "profit_factor غير معرَّف — لا خسائر في العيّنة، "
                        "فلا يمكن حساب نسبة الربح إلى الخسارة")
    pf = float(raw_pf)
    if pf <= 0:
        return _verdict(False, "NO_PROFIT_FACTOR",
                        "profit_factor غير محسوب (0) — الباكتيست لم يُنتج صفقات رابحة/خاسرة")

    if pf < policy.min_profit_factor:
        return _verdict(False, "BELOW_ABSOLUTE_PF",
                        f"PF={pf:.3f} < الحد المطلق {policy.min_profit_factor:.2f} "
                        "(القاعدة الحاكمة في EDGE_SEARCH_REPORT)")

    dd = abs(m.get("max_drawdown", 0.0))
    if dd > policy.max_drawdown:
        return _verdict(False, "DRAWDOWN_EXCEEDED",
                        f"أقصى تراجع {dd:.1%} > الحد {policy.max_drawdown:.0%}")

    if policy.must_beat_champion_pf and champion_metrics:
        old_pf = float(champion_metrics.get("profit_factor", 0.0) or 0.0)
        if old_pf > 0 and pf < old_pf - policy.champion_pf_tolerance:
            return _verdict(False, "WORSE_THAN_CHAMPION",
                            f"PF={pf:.3f} أسوأ من النموذج العامل PF={old_pf:.3f} — "
                            "لا ترقية بتراجع")

    if champion_metrics is None:
        return _verdict(True, "FIRST_CHAMPION",
                        f"لا نموذج عامل سابق؛ اجتاز العتبات المطلقة (PF={pf:.3f})")

    return _verdict(True, "BEATS_CHAMPION",
                    f"PF={pf:.3f} ≥ العامل {champion_metrics.get('profit_factor', 0):.3f} "
                    "واجتاز العتبات المطلقة")


def promote_if_better(
    champion_path: Path,
    challenger_path: Path,
    metrics: dict[str, Any],
    model_type: str = "ml",
    policy: GatePolicy | None = None,
    base_dir: Path | None = None,
) -> GateVerdict:
    """الحكم ثم — عند النجاح فقط — استبدال الإنتاج مع أرشفة السابق.

    عند الرفض: ملف الإنتاج يبقى كما هو، ويبقى المرشّح في challenger/ للمراجعة.
    """
    champion_path = Path(champion_path)
    challenger_path = Path(challenger_path)
    policy = policy or GatePolicy()
    ledger_dir = Path(base_dir) if base_dir else champion_path.parent

    champion_metrics = _champion_metrics(champion_path)
    verdict = evaluate(metrics, champion_metrics, policy, model_type)
    verdict.model_path = str(champion_path)

    if not challenger_path.exists():
        verdict.promoted = False
        verdict.code = "CHALLENGER_MISSING"
        verdict.reason = f"ملف المرشّح غير موجود: {challenger_path}"
        _append_ledger(ledger_dir, verdict)
        logger.warning("champion_gate: %s", verdict.reason)
        return verdict

    if not verdict.promoted:
        _append_ledger(ledger_dir, verdict)
        logger.warning(
            "champion_gate: رفض ترقية %s (%s) — %s | PF=%.3f trades=%d",
            model_type, verdict.code, verdict.reason,
            verdict.metrics.get("profit_factor", 0.0),
            int(verdict.metrics.get("total_trades", 0)),
        )
        return verdict

    try:
        champion_path.parent.mkdir(parents=True, exist_ok=True)
        if champion_path.exists():
            archived = archive_path_for(champion_path)
            archived.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(champion_path, archived)
            verdict.reason += f" | أُرشف السابق في {archived.name}"
        shutil.move(str(challenger_path), str(champion_path))
    except OSError as exc:
        verdict.promoted = False
        verdict.code = "PROMOTION_IO_ERROR"
        verdict.reason = f"فشل استبدال النموذج: {exc}"
        _append_ledger(ledger_dir, verdict)
        logger.error("champion_gate: %s", verdict.reason, exc_info=True)
        return verdict

    _append_ledger(ledger_dir, verdict)
    logger.info(
        "champion_gate: ترقية %s (%s) PF=%.3f — %s",
        model_type, verdict.code, verdict.metrics.get("profit_factor", 0.0), verdict.reason,
    )
    return verdict


def gate_status(base_dir: Path) -> dict[str, Any]:
    """حالة البوابة لكل نموذج + آخر الأحكام (للاستخدام في API/اللوحة)."""
    base_dir = Path(base_dir)
    policy = GatePolicy()
    champions = sorted(p.name for p in base_dir.glob("*.pkl") if p.is_file())
    challengers = sorted(p.name for p in (base_dir / CHALLENGER_DIR).glob("*") if p.is_file())
    archived = sorted(p.name for p in (base_dir / "archive").glob("*") if p.is_file())
    return {
        "enabled": policy.enabled,
        "policy": policy.to_dict(),
        "champions": champions,
        "pending_challengers": challengers,
        "archived": archived[-10:],
        "recent_verdicts": read_ledger(base_dir, limit=20),
    }


def _main() -> int:  # pragma: no cover - CLI رقيق
    import argparse

    ap = argparse.ArgumentParser(description="بوابة جودة النماذج (champion gate)")
    ap.add_argument("--dir", default=os.getenv("NEXUS_TRADERS_DIR", "models_store/traders"))
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--evaluate", action="store_true",
                    help="احكم على مرشّح موجود بلا ترقية")
    ap.add_argument("--model", default=None, help="اسم ملف النموذج (مثال XGB_LGBM_SLTP.pkl)")
    args = ap.parse_args()

    base = Path(args.dir)
    if args.status or not args.evaluate:
        print(json.dumps(gate_status(base), ensure_ascii=False, indent=1))
        return 0

    if not args.model:
        raise SystemExit("--model مطلوب مع --evaluate")
    champion = base / args.model
    challenger = challenger_path_for(champion)
    metrics = _champion_metrics(challenger) or {}
    verdict = evaluate(metrics, _champion_metrics(champion), model_type=args.model)
    print(json.dumps(verdict.to_dict(), ensure_ascii=False, indent=1))
    return 0 if verdict.promoted else 1


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(_main())
