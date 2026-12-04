"""اختبارات توحيد مسار قاعدة بيانات التدريب (TR-01 / F1899)."""
from __future__ import annotations

import importlib
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from shared import training_paths as tp  # noqa: E402


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    for name in ("NEXUS_TRAINING_DB", "NEXUS_DATASET_DB", "NEXUS_SOURCE_DB", "DUCKDB_PATH"):
        monkeypatch.delenv(name, raising=False)


def test_default_training_db_is_single_canonical_path():
    assert tp.training_db_path() == str(ROOT / "data" / "training.duckdb")


def test_training_path_prefers_training_env(monkeypatch):
    monkeypatch.setenv("NEXUS_TRAINING_DB", "/tmp/train.duckdb")
    monkeypatch.setenv("NEXUS_DATASET_DB", "/tmp/dataset.duckdb")
    assert tp.training_db_path() == "/tmp/train.duckdb"


def test_training_path_accepts_legacy_dataset_env(monkeypatch):
    monkeypatch.setenv("NEXUS_DATASET_DB", "/tmp/legacy.duckdb")
    assert tp.training_db_path() == "/tmp/legacy.duckdb"


def test_explicit_argument_wins(monkeypatch):
    monkeypatch.setenv("NEXUS_TRAINING_DB", "/tmp/train.duckdb")
    assert tp.training_db_path("/tmp/explicit.duckdb") == "/tmp/explicit.duckdb"


def test_mismatch_warning_only_when_both_set_and_different(monkeypatch):
    assert tp.path_mismatch_warning() is None
    monkeypatch.setenv("NEXUS_TRAINING_DB", "/tmp/a.duckdb")
    assert tp.path_mismatch_warning() is None  # واحد فقط
    monkeypatch.setenv("NEXUS_DATASET_DB", "/tmp/a.duckdb")
    assert tp.path_mismatch_warning() is None  # نفس الملف
    monkeypatch.setenv("NEXUS_DATASET_DB", "/tmp/b.duckdb")
    assert tp.path_mismatch_warning() is not None  # مختلفان -> تحذير


def test_source_db_is_separate_from_training_db():
    """الفصل مقصود: الشموع تُقرأ من nexus.duckdb والـDataset يُكتب إلى training.duckdb."""
    assert tp.source_db_path() != tp.training_db_path()


def test_source_db_env(monkeypatch):
    monkeypatch.setenv("NEXUS_SOURCE_DB", "/tmp/src.duckdb")
    assert tp.source_db_path() == "/tmp/src.duckdb"


def test_dataset_gate_uses_shared_path(monkeypatch):
    """البوابة يجب أن تقرأ من المسار الموحّد لا من افتراضي خاص بها."""
    monkeypatch.setenv("NEXUS_TRAINING_DB", "/tmp/gate.duckdb")
    from services.nexus_ml import dataset_gate as dg

    importlib.reload(dg)
    assert dg.default_training_db() == "/tmp/gate.duckdb"


def test_dataset_gate_and_builder_agree(monkeypatch):
    """TR-01 الحقيقي: نفس المدخل -> نفس المسار في الطرفين."""
    from services.nexus_ml import dataset_gate as dg

    for value in ("/tmp/one.duckdb", None):
        if value:
            monkeypatch.setenv("NEXUS_TRAINING_DB", value)
        else:
            monkeypatch.delenv("NEXUS_TRAINING_DB", raising=False)
            monkeypatch.delenv("NEXUS_DATASET_DB", raising=False)
        importlib.reload(dg)
        assert dg.default_training_db() == tp.training_db_path()
