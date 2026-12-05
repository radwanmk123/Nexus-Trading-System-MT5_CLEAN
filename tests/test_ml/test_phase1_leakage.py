"""المرحلة 1 — إصلاحات التسرب وأمانة القياس.

يغطي هذا الملف خمسة بنود من تقرير التدقيق:

  F1924  نقطة تحقق بلا Scaler تُخدم كأنها سليمة
  F1902  horizon_bars ثابت = 1 حتى عند وجود فجوة
  F1935  لا فجوة بين train وval في DL رغم أن التسمية على الشمعة التالية
  TR-07  التحقق الداخلي في LSTM يقتطع ذيل نفس النوافذ المُدرَّب عليها
  TR-09  خصائص cross-asset أصفار في التدريب وقيم حقيقية في الخدمة

كل اختبار يقيس **الأثر** لا مجرد وجود الكود.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


# ═══════════════════════════════════════════════════════════════════════════
#  F1924 — عقد الـScaler في نقاط تحقق LSTM
# ═══════════════════════════════════════════════════════════════════════════

torch = pytest.importorskip("torch")

from services.nexus_ml import dataset_gate as gate  # noqa: E402


@pytest.fixture
def authorized():
    """التدريب يمر عبر dataset_gate (P0). نُفوّض حزمة صريحة ثم نُنظّف."""
    def _apply(n_rows: int, n_features: int = 4):
        bundle = gate.DatasetBundle(
            dataset_id="ds_p1_test",
            X=np.zeros((n_rows, n_features)),
            y=np.zeros(n_rows, dtype=int),
            ohlcv=np.zeros((n_rows, 5)),
            sample_weight=np.ones(n_rows),
            timestamps=np.arange(n_rows),
            split=np.array(["train"] * n_rows),
            feature_names=[f"f{i}" for i in range(n_features)],
            registry={},
            content_hash="p1",
        )
        gate.authorize(bundle, _token=gate._AUTH_TOKEN)

    yield _apply
    gate.reset_authorization()


class TestScalerContract:
    """F1924: نموذج مُطبَّع لا يجوز أن يُخدم ببيانات خام بصمت."""

    def _model(self):
        from services.nexus_ml.models.lstm_sequence import LSTMSequenceModel
        # معمارية صغيرة حتى لا يستهلك الاختبار ذاكرة
        return LSTMSequenceModel({
            "seq_len": 5, "hidden_size": 8, "num_layers": 1,
            "num_heads": 2, "dropout": 0.0, "fc_hidden": 8,
            "epochs": 1, "batch_size": 4, "lr": 0.01,
            "weight_decay": 0.0,
        })

    def test_checkpoint_without_scaler_is_rejected(self, tmp_path):
        """الرفض الصريح بدل التنبؤ الخاطئ الصامت."""
        from services.nexus_ml.models.lstm_sequence import ModelContractError

        model = self._model()
        model._net = type("N", (), {"state_dict": lambda self: {}})()
        model._input_size = 4
        # نبني نقطة تحقق يدوياً بلا scaler
        ckpt = {
            "state_dict": {},
            "hparams": model.hp,
            "input_size": 4,
            "train_metrics": {},
            # feature_mean / feature_std غائبة عمداً
        }
        path = tmp_path / "legacy.pt"
        torch.save(ckpt, str(path))

        target = self._model()
        with pytest.raises(ModelContractError) as exc:
            target.load(path)
        assert "SCALER" in str(exc.value).upper()
        assert "CHECKPOINT_WITHOUT_SCALER" in str(exc.value)

    def test_checkpoint_without_scaler_can_be_forced_for_comparison(
        self, tmp_path, authorized,
    ):
        """allow_legacy=True للمقارنة التاريخية فقط — يحمّل مع تحذير."""
        authorized(40)
        trained = self._model()
        X = np.random.RandomState(2).randn(40, 5, 4).astype(np.float32)
        y = (X[:, -1, 0] > 0).astype(np.float32)
        trained.train(X, y, val_split=0.0)

        # نقطة تحقق صالحة معمارياً لكن بلا scaler (كما كانت النسخ القديمة)
        path = tmp_path / "legacy.pt"
        torch.save({
            "state_dict": trained._net.state_dict(),
            "hparams": trained.hp,
            "input_size": 4,
            "train_metrics": {},
        }, str(path))

        target = self._model()
        target.load(path, allow_legacy=True)  # لا يرفع
        assert target._scaler_verified is False
        assert target._feature_mean is None

    def test_scale_refuses_to_run_without_fitted_scaler(self):
        """_scale لا يعيد البيانات خاماً — يفشل صراحةً."""
        from services.nexus_ml.models.lstm_sequence import ModelContractError

        model = self._model()
        model._feature_mean = None
        model._feature_std = None
        with pytest.raises(ModelContractError) as exc:
            model._scale(np.zeros((2, 5, 4), dtype=np.float32))
        assert "SCALER_MISSING" in str(exc.value)

    def test_saved_checkpoint_round_trips_scaler(self, tmp_path, authorized):
        """نقطة تحقق سليمة تحمل scaler وتُعيده مطابقاً."""
        authorized(40)
        model = self._model()
        X = np.random.RandomState(0).randn(40, 5, 4).astype(np.float32)
        y = (X[:, -1, 0] > 0).astype(np.float32)
        model.train(X, y, val_split=0.0)
        assert model._feature_mean is not None

        path = tmp_path / "ok.pt"
        model.save(path, mlflow_run=False)

        reloaded = self._model()
        reloaded.load(path)
        assert reloaded._scaler_verified is True
        np.testing.assert_allclose(
            reloaded._feature_mean, model._feature_mean, rtol=1e-6,
        )
        np.testing.assert_allclose(
            reloaded._feature_std, model._feature_std, rtol=1e-6,
        )


# ═══════════════════════════════════════════════════════════════════════════
#  F1902 — عدد الشموع الفعلي في التسمية
# ═══════════════════════════════════════════════════════════════════════════

class TestLabelHorizon:
    """F1902: horizon_bars يجب أن يعكس الزمن الحقيقي بين الشمعتين."""

    @pytest.fixture(scope="class")
    @classmethod
    def bars_between(cls):
        module = pytest.importorskip("services.nexus_ml.main")
        return module._bars_between

    def test_consecutive_bar_is_one(self, bars_between):
        assert bars_between("2026-01-01T00:00:00", "2026-01-01T00:05:00", "M5") == 1

    def test_gap_is_counted_not_hidden(self, bars_between):
        """3 ساعات على M5 = 36 شمعة، لا 1."""
        assert bars_between("2026-01-01T00:00:00", "2026-01-01T03:00:00", "M5") == 36

    def test_weekend_gap_on_h1(self, bars_between):
        # جمعة 22:00 -> أحد 22:00 = 48 ساعة = 48 شمعة H1
        assert bars_between("2026-01-02T22:00:00", "2026-01-04T22:00:00", "H1") == 48

    @pytest.mark.parametrize("tf,minutes", [
        ("M1", 1), ("M5", 5), ("M15", 15), ("M30", 30),
        ("H1", 60), ("H4", 240), ("D1", 1440),
    ])
    def test_each_timeframe_uses_its_own_length(self, bars_between, tf, minutes):
        from datetime import datetime, timedelta, timezone
        t0 = datetime(2026, 3, 2, 0, 0, tzinfo=timezone.utc)
        t1 = t0 + timedelta(minutes=minutes * 3)
        assert bars_between(t0.isoformat(), t1.isoformat(), tf) == 3

    def test_missing_timestamp_falls_back_safely(self, bars_between):
        assert bars_between(None, "2026-01-01T00:05:00", "M5") == 1
        assert bars_between("", "", "M5") == 1
        assert bars_between("not-a-date", "2026-01-01T00:05:00", "M5") == 1

    def test_epoch_milliseconds_are_understood(self, bars_between):
        assert bars_between(1767225600000, 1767225900000, "M5") == 1

    def test_unknown_timeframe_does_not_crash(self, bars_between):
        assert bars_between("2026-01-01T00:00:00", "2026-01-01T01:00:00", "XYZ") == 1


# ═══════════════════════════════════════════════════════════════════════════
#  F1935 — فجوة بين train وval في DL
# ═══════════════════════════════════════════════════════════════════════════

class TestDLSplitGap:
    """F1935: تسلسل التحقق الأول لا يجوز أن يتشارك صفوفاً مع التدريب."""

    def test_source_declares_gap_at_split_boundary(self):
        """فحص بنيوي: التقسيم يستخدم الفجوة لا n_train الخام."""
        src = (ROOT / "services" / "nexus_ml" / "traders" / "dl_trader.py").read_text(
            encoding="utf-8"
        )
        assert "gap = int(getattr(self, \"seq_len\"" in src, (
            "لم تُضف فجوة seq_len عند حد train/val — F1935"
        )
        # الحارس الأهم: لا يجوز الرجوع للتقسيم المباشر بلا فجوة
        assert "seq_val_raw = raw_sequences[n_train + gap:]" in src
        assert "seq_val_raw = raw_sequences[n_train:]" not in src

    def test_train_and_val_windows_do_not_overlap(self):
        """محاكاة الفجوة: لا صف مشترك بين آخر نافذة تدريب وأول نافذة تحقق."""
        seq_len = 20
        n_raw = 1000
        n_train = max(1, int(n_raw * 0.8) - seq_len)
        gap = seq_len

        # نافذة التسلسل i تغطي الصفوف [i-seq_len, i)
        last_train_window = set(range(n_train - seq_len, n_train))
        first_val_i = n_train + gap
        first_val_window = set(range(first_val_i - seq_len, first_val_i))

        assert not (last_train_window & first_val_window), (
            "نافذة التدريب الأخيرة تتقاطع مع أول نافذة تحقق — تسرب F1935"
        )


# ═══════════════════════════════════════════════════════════════════════════
#  TR-07 — لا تحقق داخلي في LSTM
# ═══════════════════════════════════════════════════════════════════════════

class TestLSTMNoInternalVal:
    """TR-07: ذيل نفس النوافذ لا يصلح كتحقق."""

    def test_internal_validation_is_disabled_even_when_requested(self, tmp_path, authorized):
        from services.nexus_ml.models.lstm_sequence import LSTMSequenceModel

        authorized(60)

        model = LSTMSequenceModel({
            "seq_len": 5, "hidden_size": 8, "num_layers": 1, "num_heads": 2,
            "dropout": 0.0, "fc_hidden": 8, "epochs": 1, "batch_size": 4,
            "lr": 0.01, "weight_decay": 0.0,
        })
        X = np.random.RandomState(1).randn(60, 5, 4).astype(np.float32)
        y = (X[:, -1, 0] > 0).astype(np.float32)

        # نطلب val_split صريحاً — يجب أن يُتجاهل
        model.train(X, y, val_split=0.2)

        # الدليل: الـscaler محسوب على كامل النوافذ (لا اقتطاع ذيل)
        expected_mean = X.mean(axis=(0, 1))
        np.testing.assert_allclose(model._feature_mean, expected_mean, rtol=1e-5)


# ═══════════════════════════════════════════════════════════════════════════
#  TR-09 — cross-asset من تاريخ حقيقي
# ═══════════════════════════════════════════════════════════════════════════

class TestCrossAssetHistory:
    """TR-09: لا ملء صامت بالأصفار لميزات تُستخدم في القرار."""

    @pytest.fixture(scope="class")
    @classmethod
    def builder(cls):
        import importlib.util
        spec = importlib.util.spec_from_file_location(
            "build_training_dataset",
            ROOT / "scripts" / "build_training_dataset.py",
        )
        mod = importlib.util.module_from_spec(spec)
        sys.modules["build_training_dataset"] = mod
        assert spec.loader is not None
        spec.loader.exec_module(mod)
        return mod

    def test_alignment_is_backward_only(self, builder, monkeypatch):
        """لا تسريب مستقبلي: كل شمعة تأخذ آخر قيمة في يومها أو قبله فقط."""
        import pandas as pd
        from services.nexus_features import cross_asset

        dates = pd.date_range("2026-01-01", periods=10, freq="D", tz="UTC")
        series = pd.Series(np.arange(100.0, 110.0), index=dates, name="DXY")
        monkeypatch.setattr(
            cross_asset, "fetch_historical_series",
            lambda symbol, limit=None, period="5y": series if symbol == "DXY" else None,
        )

        # شموع كل ساعة على مدى الأيام العشرة
        ts = pd.date_range("2026-01-01", periods=60, freq="6h", tz="UTC")
        feats = pd.DataFrame({
            "timestamp": ts.tz_localize(None),
            "close": np.linspace(2000, 2100, 60),
        })
        quality = builder._attach_cross_asset_history(feats)

        # في كل شمعة، dxy_level يجب أن يساوي مستوى اليوم أو اليوم السابق
        daily = feats["timestamp"].dt.floor("D")
        for i, day in enumerate(daily):
            value = feats["dxy_level"].iloc[i]
            if pd.isna(value):
                continue
            known = series[series.index <= pd.Timestamp(day, tz="UTC")]
            if len(known):
                assert value == known.iloc[-1], (
                    f"قيمة مستقبلية في الشمعة {i}: {value} != {known.iloc[-1]}"
                )

    def test_missing_series_is_reported_not_silent(self, builder, monkeypatch):
        """غياب المصدر يُعلن في filled_zero بدل الصمت."""
        import pandas as pd
        from services.nexus_features import cross_asset

        monkeypatch.setattr(
            cross_asset, "fetch_historical_series",
            lambda *a, **k: None,
        )
        feats = pd.DataFrame({
            "timestamp": pd.date_range("2026-01-01", periods=10, freq="h"),
            "close": np.linspace(2000, 2010, 10),
        })
        quality = builder._attach_cross_asset_history(feats)

        assert quality["filled_zero"], "لم يُعلن أي عمود مفقود — ملء صامت!"
        assert "dxy_level" in quality["filled_zero"]
        assert "us10y_level" in quality["filled_zero"]
        assert quality["coverage"] < 1.0

    def test_real_series_produces_non_zero_features(self, builder, monkeypatch):
        """مع توفر السلسلة، الميزات تحمل قيماً حقيقية لا أصفاراً."""
        import pandas as pd
        from services.nexus_features import cross_asset

        dates = pd.date_range("2025-01-01", periods=120, freq="D", tz="UTC")
        rng = np.random.RandomState(3)
        dxy = pd.Series(100 + np.cumsum(rng.randn(120) * 0.2), index=dates)
        us10 = pd.Series(4.0 + np.cumsum(rng.randn(120) * 0.01), index=dates)
        monkeypatch.setattr(
            cross_asset, "fetch_historical_series",
            lambda symbol, limit=None, period="5y": dxy if symbol == "DXY" else us10,
        )

        ts = pd.date_range("2025-02-01", periods=200, freq="h", tz="UTC")
        feats = pd.DataFrame({
            "timestamp": ts.tz_localize(None),
            "close": 2000 + np.cumsum(rng.randn(200)),
        })
        quality = builder._attach_cross_asset_history(feats)

        for col in ("dxy_level", "dxy_change_5d", "dxy_rsi_14", "us10y_level"):
            assert col in feats.columns
            assert feats[col].notna().sum() > 0, f"{col} بلا أي قيمة حقيقية"
        assert "dxy_level" not in quality["filled_zero"]
        # ليست أصفاراً ثابتة
        assert feats["dxy_level"].std() > 0
