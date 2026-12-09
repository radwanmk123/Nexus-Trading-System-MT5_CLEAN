@echo off
chcp 65001 >nul
setlocal
cd /d D:\Nexus-Trading-System-MT5_CLEAN

echo ============================================================
echo   NEXUS - التحقق بعد سحب إصلاحات التدريب
echo ============================================================
echo.

echo [1/6] هل الـcommit موجود محلياً؟
git log --oneline -3
echo.

echo [2/6] هل الملفات الجديدة موجودة؟
for %%F in (services\nexus_ml\champion_gate.py services\nexus_ml\fold_schedule.py migrations\approve_dataset.py) do (
  if exist "%%F" (echo   OK   %%F) else (echo   MISSING  %%F)
)
echo.

echo [3/6] تحقق من مسار الحفظ (الإصلاح العاجل ff7fb81)
.venv\Scripts\python.exe -c "from pathlib import Path; from services.nexus_ml.traders.ml_trader import MLTrader; from services.nexus_ml.traders.dl_trader import DLTrader; from services.nexus_ml.traders.rl_trader import RLTrader; d=Path('models_store/traders'); print('  MLTrader ->', MLTrader(model_dir=d)._default_path().name); print('  DLTrader ->', DLTrader(model_dir=d)._default_path().name); print('  RLTrader ->', RLTrader(model_dir=d)._default_path().name)"
echo   المتوقع: XGB_LGBM_SLTP.pkl و dl_transformer.pkl و rl_ppo.pkl
echo.

echo [4/6] اختبارات التدريب والبوابة
.venv\Scripts\python.exe -m pytest tests\test_ml\test_champion_gate.py tests\test_ml\test_fold_schedule.py tests\test_ml\test_approve_dataset.py tests\test_ml\test_walkforward_unified.py -q
echo.

echo [5/6] هل الخدمة تعمل وهل تُظهر مفتاح gate؟
curl -s -m 5 http://127.0.0.1:8003/api/traders/status > "%TEMP%\nexus_gate.json" 2>nul
if errorlevel 1 (
  echo   الخدمة لا تستجيب على 8003 - شغّل START-NEXUS.bat أولاً
) else (
  .venv\Scripts\python.exe -c "import json,os,sys; p=os.path.join(os.environ['TEMP'],'nexus_gate.json'); d=json.load(open(p,encoding='utf-8')); g=d.get('gate'); print('  gate موجود:', bool(g)); print('  enabled:', (g or {}).get('enabled')); print('  policy:', (g or {}).get('policy')); print('  آخر الأحكام:', len((g or {}).get('recent_verdicts') or []))" 2>nul || echo   تعذّر تحليل الرد - تحقق يدوياً من http://127.0.0.1:8003/api/traders/status
)
echo.

echo [6/6] عبر البوابة (nexus-api :9000)
curl -s -m 5 -o nul -w "  HTTP %%{http_code}\n" http://127.0.0.1:9000/api/ml/traders/status
echo.

echo ============================================================
echo  اكتمل الفحص. إن ظهرت MISSING أو فشل اختبار، أرسل النص كما هو.
echo ============================================================
pause
