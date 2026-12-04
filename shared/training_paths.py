"""T-paths (2026-12-04) — مصدر واحد لمسار قاعدة بيانات التدريب.

الخلل الذي يعالجه (TR-01 في docs/TRAINING_REVIEW_2026-12-04.md):
- ``scripts/build_training_dataset.py`` كان يكتب افتراضياً إلى
  ``data/nexus.duckdb`` عبر متغيّر ``NEXUS_DATASET_DB``.
- ``services/nexus_ml/dataset_gate.py`` كان يقرأ افتراضياً من
  ``data/training.duckdb`` عبر متغيّر ``NEXUS_TRAINING_DB``.
لا شيء كان يوحّدهما ⇒ إمّا فشل ``dataset_registry``، أو — أخطر — تحقّق على
قاعدة وتدريب على بيانات قاعدة أخرى.

العقد الجديد:
- ``training_db_path()`` هي الطريقة الوحيدة لمعرفة مسار قاعدة التدريب.
- الأولوية: ``NEXUS_TRAINING_DB`` ثم ``NEXUS_DATASET_DB`` (للتوافق مع أي
  تشغيل قديم) ثم الافتراضي ``data/training.duckdb``.
- ``source_db_path()`` لمسار OHLCV الخام (``nexus.duckdb``) — منفصل عمداً
  لأن الباني يقرأ الشموع من هناك ويكتب Dataset هنا.
"""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

DEFAULT_TRAINING_DB = ROOT / "data" / "training.duckdb"
DEFAULT_SOURCE_DB = ROOT / "data" / "nexus.duckdb"


def training_db_path(explicit: str | os.PathLike[str] | None = None) -> str:
    """مسار قاعدة التدريب (الكتابة والقراءة) — نقطة الحقيقة الوحيدة."""
    if explicit:
        return str(explicit)
    for env_name in ("NEXUS_TRAINING_DB", "NEXUS_DATASET_DB"):
        value = os.getenv(env_name)
        if value:
            return value
    return str(DEFAULT_TRAINING_DB)


def source_db_path(explicit: str | os.PathLike[str] | None = None) -> str:
    """مسار قاعدة OHLCV الخام التي يقرأ منها الباني الشموع."""
    if explicit:
        return str(explicit)
    value = os.getenv("NEXUS_SOURCE_DB") or os.getenv("DUCKDB_PATH")
    return value or str(DEFAULT_SOURCE_DB)


def path_mismatch_warning() -> str | None:
    """تحذير صريح إذا ضُبط المتغيّران بقيمتين مختلفتين (سبب TR-01 الأصلي)."""
    a = os.getenv("NEXUS_TRAINING_DB")
    b = os.getenv("NEXUS_DATASET_DB")
    if a and b and Path(a).resolve() != Path(b).resolve():
        return (
            "تحذير: NEXUS_TRAINING_DB وNEXUS_DATASET_DB يشيران إلى ملفين "
            f"مختلفين ({a} ≠ {b}). البوابة تقرأ الأولى والباني كان يكتب الثانية. "
            "وحّدهما أو احذف NEXUS_DATASET_DB."
        )
    return None
