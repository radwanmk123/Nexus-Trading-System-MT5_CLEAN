import runpy, sys, io
sys.argv = [r"_diag_tmp/agent03_cov2.py"]
buf = io.StringIO()
g = runpy.run_path(r"_diag_tmp/agent03_cov2.py", run_name="__main__")
