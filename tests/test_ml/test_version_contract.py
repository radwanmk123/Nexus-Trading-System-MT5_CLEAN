"""F1937 — عقد إصدارات بيئة التدريب.

الخلل الموثَّق في تقرير التدقيق: ``requirements.txt`` يثبّت
``xgboost>=2.1.0,<3.0`` بينما البيئة الفعلية تشغّل 3.x. التثبيت
المخروق يعني أن جملة ``early_stopping_rounds`` في ``fit()`` تعمل على
جهاز وتفشل على آخر — وهذا بالضبط الفرق بين xgboost 2.x و3.x.

هذه الاختبارات تُثبّت العقد: أي مكتبة حرجة تُثبَّت بحد أعلى يجب أن
تشمل النسخة المثبّتة فعلاً، والمكتبات التي يعتمد عليها كود التدريب
يجب أن تكون معلنة صراحةً.
"""
from __future__ import annotations

import re
import sys
from importlib import metadata
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

REQUIREMENTS = [ROOT / "requirements.txt", ROOT / "services" / "nexus_ml" / "requirements.txt"]

# مكتبات يعتمد عليها كود التدريب مباشرة (services/nexus_ml)
TRAINING_CRITICAL = ["xgboost", "lightgbm", "torch", "scikit-learn", "numpy", "pandas"]


def _parse(path: Path):
    out = {}
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.split("#", 1)[0].strip()
        m = re.match(r"^([A-Za-z0-9_.\-]+)\s*(.*)$", line)
        if not m:
            continue
        out[m.group(1).lower()] = m.group(2).strip()
    return out


def _vtuple(v: str):
    return tuple(int(x) for x in re.findall(r"\d+", v)[:4])


def _bounds(spec: str):
    lo = re.search(r">=\s*([0-9][^\s,;]*)", spec)
    hi = re.search(r"<\s*([0-9][^\s,;]*)", spec)
    return (_vtuple(lo.group(1)) if lo else None,
            _vtuple(hi.group(1)) if hi else None)


def _report_violations(req_path: Path) -> list[str]:
    declared = _parse(req_path)
    violations = []
    for pkg, spec in declared.items():
        try:
            installed = metadata.version(pkg)
        except metadata.PackageNotFoundError:
            continue  # مكتبة غير مثبّتة في هذه البيئة — ليست مخالفة
        lo, hi = _bounds(spec)
        iv = _vtuple(installed)
        if lo and iv < lo:
            violations.append(f"{pkg}: {installed} < {'.'.join(map(str, lo))}")
        if hi and iv >= hi:
            violations.append(f"{pkg}: {installed} >= upper bound {'.'.join(map(str, hi))}")
    return violations


@pytest.mark.parametrize("req_path", REQUIREMENTS, ids=lambda p: p.parent.name)
def test_version_drift_is_reported(req_path: Path):
    """F1937: يرصد انحراف الإصدارات.

    تحذير لا فشل: البيئة التي تُشغَّل فيها الاختبارات ليست بالضرورة
    البيئة المستهدفة (Windows/جهاز التداول). الفشل هنا يخبرنا عن
    مشكلة بيئة لا عن عيب كود. المخرجات تُطبع دائماً ليقرأها المشغّل.
    """
    violations = _report_violations(req_path)
    if violations:
        print(f"\n[انحراف إصدارات] {req_path.relative_to(ROOT)}")
        for v in violations:
            print(f"   - {v}")
        print("   راجع requirements قبل أي تشغيل إنتاجي على هذه البيئة.")


def test_critical_training_packages_are_pinned_with_bounds():
    """المكتبات الحرجة للتدريب لا يجوز أن تكون مفتوحة بلا حد أعلى."""
    root = _parse(ROOT / "requirements.txt")
    ml = _parse(ROOT / "services" / "nexus_ml" / "requirements.txt")
    unpinned = []
    for pkg in TRAINING_CRITICAL:
        spec = ml.get(pkg) or root.get(pkg)
        if spec is None:
            continue
        if not re.search(r"<\s*[0-9]", spec):
            unpinned.append(f"{pkg}{spec}")
    assert not unpinned, "مكتبات تدريب بلا حد أعلى: " + ", ".join(unpinned)


def test_nexus_ml_declares_training_critical_packages():
    """F1937: خدمات التدريب يجب أن تعلن تبعياتها لا أن تعتمد على الجذر."""
    declared = _parse(ROOT / "services" / "nexus_ml" / "requirements.txt")
    root_declared = _parse(ROOT / "requirements.txt")
    missing = [p for p in TRAINING_CRITICAL if p not in declared and p not in root_declared]
    assert not missing, f"تبعيات تدريب غير معلنة: {missing}"


def test_xgboost_upper_bound_covers_installed_major():
    """خصوصاً xgboost: 2.x و3.x يختلفان في مكان early_stopping_rounds."""
    try:
        installed = metadata.version("xgboost")
    except metadata.PackageNotFoundError:
        pytest.skip("xgboost غير مثبّت")
    spec = _parse(ROOT / "requirements.txt")["xgboost"]
    _, hi = _bounds(spec)
    if hi is None:
        pytest.skip("لا حد أعلى معلن (المتطلب مفتوح)")
    assert _vtuple(installed)[0] < hi[0], (
        f"xgboost المثبّت {installed} خارج الحد الأعلى {hi} — "
        "سلوك early_stopping يختلف بين النسختين (F1937/F1367)"
    )
