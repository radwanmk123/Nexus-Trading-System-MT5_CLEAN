# 04 — CSS Binding Fix (Dashboard YemenSmart NEXUS)

**Date:** 2026-11-27
**Scope:** UI-only change. No files in `services/`, `scripts/`, `shared/` were touched. No API endpoints, MT5 connections, or environment variables were modified.

## Problem (root cause)

The dashboard at `http://127.0.0.1:3100/dashboard` was serving **completely unstyled HTML**: the screenshot showed plain browser-default text in the top-left corner and a giant broken gauge, instead of the YemenSmart NEXUS redesign.

Verification evidence (before fix):

- `GET /dashboard` returned HTML with **zero** `<link rel="stylesheet">` and **zero** `<style>` tags.
- `.next/static/css/` did not exist after `next build` — no CSS was emitted at all.
- `dashboard/src/app/layout.tsx` contained **no CSS import**. An earlier edit had removed `import './styles/globals.css'` under the incorrect assumption that Next.js 14 auto-includes `src/app/globals.css`. Next.js does **not** auto-include it: every stylesheet must be explicitly imported from a layout.
- `dashboard/src/styles/globals.css` contained only the 4 theme mappings + font faces (1900 bytes) and a single `.ed-root` class — none of the ~92 `.ed-*` classes actually used by the new components had definitions.
- The full design system (718 `.ed-*` classes, embedded YSDesk fonts) exists in the reference template `C:\Users\rd66\Downloads\Nexus_Overview_Workspace (11).html`.

## Fix applied

1. Extracted the single `<style>` block (230,610 bytes, 718 `.ed-*` rules, embedded base64 YSDesk font) from the reference HTML template.
2. Merged it into `dashboard/src/styles/globals.css`, **prepending** the existing 4-theme mapping block (`.theme-editorial`, `.theme-midnight`, `.theme-emerald`, `.theme-sandstone`) and font-face declarations.
   - Result: 232,808 bytes, 721 `.ed-*` selectors.
3. Fixed `dashboard/src/app/layout.tsx` by adding explicit imports at the top:

   ```tsx
   import './globals.css';        // Tailwind base/components/utilities + original NEXUS dark vars
   import '../styles/globals.css'; // YemenSmart NEXUS design system (.ed-* classes, 4 themes, fonts)
   ```

4. Rebuilt the production bundle: `npx next build` in `dashboard/` — succeeded, 21/21 static pages, new `BUILD_ID = S3G0sEjkWnvpvIWRjL72J`.
5. Relaunched the production dashboard on `127.0.0.1:3100` via detached `npm run start -- --hostname 127.0.0.1`.

## Post-fix verification

- `.next/static/css/` now contains two files: `c9aafcbb368d2c38.css` (Tailwind, 36,780 bytes) and `cecee7e69500c877.css` (design system, 227,454 bytes, **765 `.ed-*` rules** including `.ed-head`, `.ed-wire`, `.ed-pnl-bars`, `.ed-session-bar`, `.ed-modbar`, `.ed-pos-guards`).
- `GET /dashboard` → HTTP 200, 167,203 bytes, **4 stylesheet references** (previously 0).
- Both CSS URLs return HTTP 200.
- All nine backend services remain `running` in `.nexus-runtime/state.json` (`nexus-api` health: `{"status":"healthy","redis":"connected","duckdb":"connected"}`), so API/DB connectivity is intact.

## Notes

- Redis in this environment runs natively inside WSL (`Ubuntu-24.04`). Windows maps `127.0.0.1:6379 → <WSL-IP>:6379` via `netsh interface portproxy`. Redis must be started with `--bind 0.0.0.0` inside WSL (binding to `127.0.0.1` only makes the Windows-side PING fail and aborts `run.py` prerequisite checks).
- To restart the full stack after a cold boot, use `START-NEXUS.bat` / `START-NEXUS.ps1`; ensure Redis is reachable from Windows before the manager launches `run.py`.
