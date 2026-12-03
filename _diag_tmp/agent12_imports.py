import importlib, sys, json, time

mods = ['numpy','pandas','sklearn','lightgbm','xgboost','torch','duckdb','optuna','mlflow',
        'scipy','polars','transformers','stable_baselines3','gymnasium','hmmlearn','ta',
        'quantstats','redis','fastapi','uvicorn','redis','MetaTrader5','ib_insync','ccxt','yfinance',
        'prefect','structlog','prometheus_client','python_jose','passlib','websockets','orjson',
        'pydantic','python_dotenv','yaml','telegram','httpx','aiohttp','pydantic_settings']

results = {}
for m in mods:
    key = m
    start = time.time()
    try:
        mod = importlib.import_module(m)
        v = getattr(mod, '__version__', 'N/A')
        dt = round(time.time() - start, 2)
        results[key] = {'status': 'OK', 'version': v, 'secs': dt}
    except Exception as e:
        results[key] = {'status': 'FAIL', 'error': f'{type(e).__name__}: {e}', 'secs': round(time.time() - start, 2)}

out = json.dumps(results, indent=2, default=str)
with open(r'D:\Nexus-Trading-System-MT5_CLEAN\_diag_tmp\import_results.json', 'w') as f:
    f.write(out)
for k, v in results.items():
    print(f"{v['status']:4s} {k:26s} {v.get('version','')} ({v.get('secs')}s) {v.get('error','')}")
