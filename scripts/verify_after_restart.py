"""NEXUS post-restart verification.

Pure ASCII. Run from the project root with:
    .venv\\Scripts\\python.exe verify_after_restart.py

Exit code 0 = all checks passed, 1 = something failed.
"""

from __future__ import annotations

import json
import subprocess
import sys
import urllib.error
import urllib.request

ML = "http://127.0.0.1:9003"
DASH = "http://127.0.0.1:3100"
# Fix commits that must exist in HEAD's history. Checked with
# `git merge-base --is-ancestor` (not an exact HEAD match) so the script
# keeps working after any later commit.
REQUIRED_COMMITS = {
    "dd3c351": "SL/TP calibration + profit_factor undefined",
    "b418d4a": "/comparison zero-pnl crash fix",
    "dcd5393": "dashboard null-profit_factor crash fix",
}
EXPECTED_SL = "100.0-1200.0"
EXPECTED_TP = "200.0-2400.0"
OLD_SL = "50.0-2500.0"

failures: list[str] = []


def line(char: str = "-", width: int = 62) -> None:
    print(char * width)


def head(text: str) -> None:
    print()
    print(text)


def ok(msg: str) -> None:
    print("      [OK]   " + msg)


def bad(msg: str) -> None:
    print("      [FAIL] " + msg)
    failures.append(msg)


def warn(msg: str) -> None:
    print("      [WARN] " + msg)


def get(url: str, timeout: float = 10.0):
    """Return (status_code, body_text). Never raises."""
    req = urllib.request.Request(url, headers={"Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status, resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        return exc.code, ""
    except Exception as exc:  # noqa: BLE001 - connection refused, timeout, ...
        return None, f"{type(exc).__name__}: {exc}"


def git_sha() -> str:
    try:
        out = subprocess.run(
            ["git", "rev-parse", "--short=7", "HEAD"],
            capture_output=True, text=True, timeout=20,
        )
        return out.stdout.strip()
    except Exception:  # noqa: BLE001
        return ""


def is_ancestor(sha: str) -> bool:
    """True when `sha` is present in the history of HEAD."""
    try:
        out = subprocess.run(
            ["git", "merge-base", "--is-ancestor", sha, "HEAD"],
            capture_output=True, timeout=20,
        )
        return out.returncode == 0
    except Exception:  # noqa: BLE001
        return False


def main() -> int:
    line("=")
    print("  NEXUS - POST-RESTART VERIFICATION")
    print("  SL/TP calibration + profit_factor fixes")
    line("=")

    # 1 -- are the fix commits present in history?
    head("[1/6] Are the three fix commits in your history?")
    sha = git_sha()
    print("      HEAD = " + (sha or "(cannot read - not a git repo?)"))
    if not sha:
        bad("cannot read HEAD -> run this from the project root")
    else:
        for csha, desc in REQUIRED_COMMITS.items():
            if is_ancestor(csha):
                ok(csha + "  " + desc)
            else:
                bad(csha + " MISSING (" + desc + ") -> run: git pull origin main")

    # 2 -- nexus-ml alive
    head("[2/6] nexus-ml listening on 9003?")
    code, body = get(ML + "/health", 5.0)
    print("      GET /health -> " + str(code))
    if code == 200:
        ok("service is up")
    elif code is None:
        bad("connection failed -> START-NEXUS.ps1 has not been run")
        print("             " + body)
        line("=")
        print("  RESULT: cannot continue - the service is not running.")
        line("=")
        return 1
    else:
        bad("health returned " + str(code) + " (expected 200)")

    # 3 -- the actual clamp values
    head("[3/6] Are the NEW SL/TP limits live?")
    code, body = get(ML + "/api/traders/mode", 10.0)
    if code != 200:
        bad("/api/traders/mode returned " + str(code))
    else:
        try:
            data = json.loads(body)
        except ValueError:
            data = {}
        cfg = data.get("config") or {}
        sl = str(cfg.get("sl_range", "?"))
        tp = str(cfg.get("tp_range", "?"))
        print("      mode    : " + str(data.get("current_mode")))
        print("      session : " + str(data.get("session")))
        print("      sl_range: " + sl)
        print("      tp_range: " + tp)
        if sl == EXPECTED_SL and tp == EXPECTED_TP:
            ok("new limits are active")
        elif sl == OLD_SL:
            bad("OLD limits still loaded (" + sl + ") -> git pull + restart")
        else:
            bad("unexpected limits: sl=" + sl + " tp=" + tp)

    # 4 -- /comparison must not 500 AND must not crown an untraded model
    head("[4/6] /comparison: no crash, and best_model is not an untraded model?")
    code, body = get(ML + "/api/traders/comparison", 20.0)
    print("      GET /api/traders/comparison -> " + str(code))
    if code == 200:
        ok("no crash")
        try:
            data = json.loads(body)
        except ValueError:
            data = {}
        print("      best_model: " + str(data.get("best_model")))
        for entry in data.get("leaderboard") or []:
            pf = entry.get("profit_factor")
            pf_txt = "undefined (no losing trades)" if pf is None else str(pf)
            print(
                "      %-30s PF=%-28s WR=%-7s trades=%s"
                % (
                    str(entry.get("name"))[:30],
                    pf_txt[:28],
                    str(entry.get("win_rate")),
                    entry.get("total_trades"),
                )
            )
        print("      note: PF showing 'undefined' is CORRECT, not a bug.")

        # F-stale-code (2026-12-04): the commit check is not enough.
        # Seen for real: a service running old code while every commit is
        # present in history (report 6.txt: best_model = GenAI Agents after
        # pulling 03a5764 with no restart). This behavioural check catches
        # the stale process. The new code never crowns a model with 0 trades.
        board = {str(e.get("name")): e for e in (data.get("leaderboard") or [])}
        best_name = str(data.get("best_model") or "")
        if not best_name:
            ok("no model crowned (correct when nobody has trades)")
        elif best_name in board and int(board[best_name].get("total_trades") or 0) <= 0:
            bad(
                "best_model='" + best_name + "' has 0 trades -> "
                "the service is running STALE code. Restart: "
                "STOP-NEXUS.bat then START-NEXUS.ps1"
            )
        else:
            ok("best_model='" + best_name + "' has real trades")
    elif code == 500:
        bad("/comparison still returns 500 -> fix b418d4a did not load")
    else:
        bad("/comparison returned " + str(code))

    # 5 -- dashboard
    head("[5/6] Dashboard on 3100?")
    code, _ = get(DASH, 15.0)
    print("      GET / -> " + str(code))
    if code == 200:
        ok("dashboard is up")
    elif code is not None and 300 <= code < 400:
        ok("dashboard is up (HTTP " + str(code) + " redirect - normal for Next.js)")
    elif code is None:
        warn("no answer on 3100 - Next.js dev may still be compiling, retry in 60s")
    else:
        warn("dashboard returned " + str(code) + " - retry in 60s")

    # 6 -- loaded code freshness
    head("[6/6] Is the running service newer than the code on disk?")
    import os
    import time

    src = os.path.join("services", "nexus_ml", "traders_api.py")
    if not os.path.isfile(src):
        warn("cannot find " + src + " - run from the project root")
    else:
        age_min = (time.time() - os.path.getmtime(src)) / 60.0
        print("      last change to trades_api.py: %.1f min ago" % age_min)
        if age_min < 30:
            warn(
                "code changed recently. If checks 3-4 failed, the service "
                "process is older than the code -> restart it."
            )
        else:
            ok("code has been stable for a while")

    # verdict
    print()
    line("=")
    if failures:
        print("  RESULT: " + str(len(failures)) + " CHECK(S) FAILED")
        for i, msg in enumerate(failures, 1):
            print("    " + str(i) + ". " + msg)
    else:
        print("  RESULT: ALL CHECKS PASSED")
        print()
        print("  NOTE: live signals still use OLD SL/TP until you retrain.")
        print("  Next: python scripts\\build_dataset.py  then retrain.")
    line("=")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
