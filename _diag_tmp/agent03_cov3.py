"""Agent 3 retry — parquet snapshot + training_dataset inspection."""
import json
from pathlib import Path
import pyarrow.parquet as pq
import duckdb

ROOT = Path(r"D:\Nexus-Trading-System-MT5_CLEAN")

parquets = sorted(ROOT.rglob("*.parquet"))
print("ALL_PQ:", [str(p.relative_to(ROOT)) for p in parquets], flush=True)

for p in parquets:
    try:
        pf = pq.ParquetFile(str(p))
        md = pf.metadata
        print(f"\n--- {p.relative_to(ROOT)} size={p.stat().st_size:,} rows={md.num_rows} rowgroups={md.num_row_groups}")
        print(f"    schema: {md.schema}")
        print(f"    created_by: {md.created_by}")
        for i in range(md.num_row_groups):
            rg = md.row_group(i)
            print(f"    RG{i}: rows={rg.num_rows} bytes={rg.total_byte_size}")
        t = pf.read()
        print(f"    cols: {t.column_names}")
        import datetime as _dt
        for c in t.column_names:
            col = t.column(c)
            if col.type.equals(__import__('pyarrow').libpa_type_for_alias) if False else False:
                pass
        # timestamp columns
        import pyarrow as pa
        for c in t.column_names:
            col = t.column(c)
            if pa.types.is_timestamp(col.type) or pa.types.is_date(col.type) or pa.types.is_int64(col.type):
                vals = col.to_pylist()
                if vals:
                    mn = min(v for v in vals if v is not None)
                    mx = max(v for v in vals if v is not None)
                    print(f"    col {c}: type={col.type} min={mn} max={mx} nulls={col.null_count}")
    except Exception as e:
        print(f"    !! PARQUET FAIL {p}: {e}")

print("\n\n############ training_dataset ############")
con = duckdb.connect(str(ROOT / "data" / "training.duckdb"), read_only=True)
tabs = con.execute("SELECT table_name FROM information_schema.tables").fetchall()
print("TABLES:", tabs)
for (tn,) in tabs:
    cols = con.execute(f'PRAGMA table_info("{tn}")').fetchall()
    cn = [c[1] for c in cols]
    print(f"  -- {tn}: cols={cn}")
    if "split" in cn and "timestamp" in cn:
        print("   by split:", con.execute(f'SELECT split, count(*) FROM "{tn}" GROUP BY 1 ORDER BY 1').fetchall())
        print("   ts range:", con.execute(f'SELECT min(timestamp), max(timestamp), count(*) FROM "{tn}"').fetchall())
        print("   ds:", con.execute(f'SELECT * FROM "{tn}" LIMIT 3').fetchall())
        print("   per split ts:", con.execute(f'SELECT split, min(timestamp), max(timestamp), count(*) FROM "{tn}" GROUP BY 1 ORDER BY 1').fetchall())
con.close()
print("DONE")
