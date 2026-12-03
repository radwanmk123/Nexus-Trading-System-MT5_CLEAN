# UI Transition Documentation — Nexus Trading System

## Project: D:\Nexus-Trading-System-MT5_CLEAN
## Phase: Full UI Replacement with YemenSmart NEXUS Design
## Date: 2026-11-27

### 1.1 Current UI Structure (Before Transition) — UPDATED

#### 1.1.1 Assets Inventory (UPDATED)

**Fonts:**
- `YSDesk-Bold.woff` — Added to `public/fonts/` from YemenSmart package
- `YSDesk-Regular.woff` — Added to `public/fonts/` from YemenSmart package
- **Source**: `YemenSmart_Nexus_Complete_Package/assets/fonts/`
- **Weights**: 400 (Regular), 600/700/900 (Bold variants)
- **Fallback**: `'Segoe UI', Tahoma, sans-serif`

**Logo:**
- `logo.svg` — Added to `public/images/` from YemenSmart package
- **Source**: `YemenSmart_Nexus_Complete_Package/assets/brand/`
- **Dimensions**: 112px × 36px (from design CSS)
- **Format**: SVG (vector, scalable)

**Color Palette (from DESIGN_SYSTEM.md & index.html root vars):**
- `--ink`: `#17383c` (primary text)
- `--muted`: `#546965` (secondary text)
- `--paper`: `#f5f3eb` (page bg — matches editorial theme bg)
- `--panel`: `#fffdf7` (card/window bg)
- `--edge`: `#ced4c8` (borders/soft dividers)
- `--pine`: `#164844`
- `--green`: `#08665d`
- `--royal`: `#164c65`
- `--rust`: `#9e4234`
- `--gold`: `#bc8448` (matches editorial accent)
- `--pad`: `clamp(12px,1.2vw,24px)` (responsive padding)
- `--ys-font`: `YSDesk,'Segoe UI',Tahoma,sans-serif` (font family shout-out)

**4 Built-in Themes (from DESIGN_SYSTEM.md):**
1. **editorial**: bg `#f5f3eb`, primary `#102e33`, accent `#bc8448`
2. **midnight**: bg `#0b1a1f`, panel `#11262c`, accent `#34c5be`
3. **emerald**: bg `#eaf2ef`, cards `#ffffff`, accent `#067a63`
4. **sandstone**: bg `#f6efe2`, panels `#2b211a`

---