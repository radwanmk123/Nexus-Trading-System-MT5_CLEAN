# UI Transition Documentation — Nexus Trading System

## Project: D:\Nexus-Trading-System-MT5_CLEAN
## Phase: Full UI Replacement with YemenSmart NEXUS Design
## Date: 2026-11-27

---

## 2. New Design Source (YemenSmart NEXUS)

### 2.1 Source Package Overview
- **Original ZIP**: `YemenSmart_Nexus_Complete_Package.zip`
- **Extracted Location**: `D:\Nexus-Trading-System-MT5_CLEAN\_design_package\YemenSmart_Nexus_Complete_Package\`
- **Extraction Date**: 2026-11-27

### 2.2 Directory Structure (Extracted)
```
YemenSmart_Nexus_Complete_Package/
├── index.html              ← Main HTML page (full design)
├── modular/index.html      ← Alternative modular layout
├── modular/css/            ← CSS stylesheets
│   ├── workspace.css       ← Main styles (~200+ lines)
│   ├── themes/             ← Theme JSON configs
│   │   └── themes.json     ← 4 theme configurations
├── assets/
│   ├── fonts/              ← YSDesk font files
│   │   ├── YSDesk-Bold.woff
│   │   └── YSDesk-Regular.woff
│   ├── brand/
│   │   └── yemen-smart-logo.svg
│   ├── diagrams/           ← Architecture diagrams
│   └── ... (other assets)
├── data/                   ← JSON data files
│   ├── strategies_886.json
│   ├── i18n_ar_en.json
│   ├── settings_11_sections.json
│   ├── rbac_roles_users.json
│   ├── agents_console_11_msgs.json
│   └── ... (more data files)
├── docs/                   ← Documentation files
│   ├── DESIGN_SYSTEM.md    ← Full design system (seen above)
│   └── MODULES_AND_API_GUIDE.md
├── tests/                  ← Test files (MJS, PY)
│   ├── sim_control_voice_tips.mjs
│   ├── sim_strategies.mjs
│   ├── verify_9views.py
│   └── ... (more tests)
├── README.md
└── tests/verify_*.py
```

### 2.3 Design System Specification (from DESIGN_SYSTEM.md)

#### Typography
- **Font Family**: `YSDesk`
- **Weights Available**: 
  - `400` → Regular
  - `600`, `700`, `900` → Bold variants
- **Font Format**: `WOFF` (Web Open Font Format)
- **Fallback Stack**: `'Segoe UI', Tahoma, sans-serif`
- **Monospace Usage**: `ui-monospace` with `font-variant-numeric: tabular-nums` for monetary/display values where alignment matters

#### Color System (4 Built-in Themes)
Themes are defined in `modular/css/themes/themes.json` and applied via CSS variables or Tailwind config.

**Theme 1: editorial**
- Background: `#f5f3eb`
- Primary text/panel: `#102e33`
- Accent: `#bc8448`

**Theme 2: midnight**
- Background: `#0b1a1f`
- Panel/secondary: `#11262c`
- Accent: `#34c5be` (cyan-teal)

**Theme 3: emerald**
- Background: `#eaf2ef`
- Cards/surfaces: `#ffffff`
- Accent: `#067a63` (emerald green)

**Theme 4: sandstone**
- Background: `#f6efe2`
- Panels: `#2b211a`
- (Accent not explicitly stated but likely from palette)

#### Color Variables (from index.html root)
Defined on the `:root` (`.ed-root`) element:
- `--ink`: `#17383c` (primary text)
- `--muted`: `#546965` (secondary text/metadata)
- `--paper`: `#f5f3eb` (general page bg - matches editorial bg)
- `--panel`: `#fffdf7` (card/window bg)
- `--edge`: `#ced4c8` (border/soft divider color)
- `--pine`: `#164844`
- `--green`: `#08665d`
- `--royal`: `#164c65`
- `--rust`: `#9e4234`
- `--gold`: `#bc8448` (matches editorial accent)
- `--pad`: `clamp(12px,1.2vw,24px)` (padding/responsive spacing)
- `--ys-font`: `YSDesk,'Segoe UI',Tahoma,sans-serif` (font family shout-out)

#### Core Component Selectors (HTML IDs/Classes)
- `.ed-root` ← Root with CSS vars
- `.ed-head` ← Top header bar
- `.ed-head-in` ← Header inner container
- `.ed-brand` ← Logo area
- `.ed-head-actions` ← Action buttons right side
- `.ed-head-pill` ← Balance/stat pill
- `.ed-modbar` ← Left module bar
- `.ed-modbar-in` ← Mod bar inner
- `.ed-modlist` ← Button list
- `.ed-modbtn` ← Module button
- `.ed-modmeta` ← Module metadata
- `.ed-wire` ← Ticker/wire area
- `.ed-wire-in` ← Wire inner
- `.ed-marquee` ← Moving ticker text
- `.ed-main` ← Main content grid
- `.ed-pop` ← Popover/drawer container
- `.ed-pop-card` ← Popup card
- `.ed-pop-item` ← Popup item list
- `.ed-session-bar` ← Session timeline
- `.ed-session-track` ← Session progress track
- `.ed-session-seg` ← Session segment
- `.ed-session-now` ← Current session marker
- `.ed-session-ticks` ← Time ticks
- `.ed-pnl-bars` ← P&L bars container
- `.ed-pnl-row` ← Individual P&L row
- `.ed-pnl-track` ← Progress track bar
- `.ed-pnl-fill` ← Fill portion of P&L
- `.ed-pos-guards` ← Position guard buttons (3-col grid)
- `.ed-svc-select` ← Service selector

#### Key Animations
- `.ed-marquee` → `animation: edmar 42s linear infinite` (marquee scroll)
- `.ed-focus-pulse` → `animation: edFocusPulse 1.3s ease-out` (focus ring pulse)
- Keyframes: `edmar` (0%→transformX(-50%)), `edFocusPulse` (box-shadow grow/shrink)

### 2.5 Asset Details

#### Fonts
| File | Weight | Purpose |
|------|--------|---------|
| YSDesk-Bold.woff | 600/900 (Bold) | Headings, active states |
| YSDesk-Regular.woff | 400 (Regular) | Body text, general use |

#### Logo
- `yemen-smart-logo.svg`
- Dimensions from CSS: `width:112px; height:36px`
- `object-fit: contain`

#### Themes JSON (structure insight)
```json
{
  "themes": {
    "editorial": { "bg": "#f5f3eb", "primary": "#102e33", "accent": "#bc8448" },
    "midnight": { "bg": "#0b1a1f", "panel": "#11262c", "accent": "#34c5be" },
    "emerald": { "bg": "#eaf2ef", "cards": "#ffffff", "accent": "#067a63" },
    "sandstone": { "bg": "#f6efe2", "panels": "#2b211a" }
  }
}
```
(Exact structure may need verification from the actual file.)

### 2.6 Data Files (Snapshot)
Key JSON data files found in `data/`:
- `strategies_886.json` — 886 strategies config
- `i18n_ar_en.json` — Arabic/English internationalization
- `settings_11_sections.json` — 11-section settings config
- `rbac_roles_users.json` — RBAC roles and users
- `agents_console_11_msgs.json` — Agent console messages (11 msgs)

These may be used by the dashboard for static data displays, strategy lists, user settings, etc.

### 2.7 Tests (Snapshot)
Test files indicate the design has verifiable behavior:
- `sim_control_voice_tips.mjs` — Voice control tips simulation
- `sim_strategies.mjs` — Strategy simulation
- `sim_audio_perms.mjs` — Audio permissions test
- `sim_9views.mjs` — 9-views test
- `sim_4mods.mjs` — 4 modules test
- `sim_models.mjs` — Model simulation
- `verify_9views.py` — Python verification
- `verify_4mods.py` — 4 modules verification
- `verify_models.py` — Model verification
- `verify_audio_perms.py` — Audio permissions verification
- `verify_strategies.py` — Strategy verification

These tests likely validate the UI interactions and data handling.

---

## 3. Transition Mapping (Current ↔ New)

### 3.1 Component-Level Mapping Table
| # | Current Component (Nexus) | New Design Equivalent | Status | Notes |
|---|---------------------------|-----------------------|--------|-------|
| 1 | `ed-root` / CSS vars | `.ed-root` | ⬜ Not started | Will map CSS variables |
| 2 | `ed-head` / header | `.ed-head` | ⬜ Not started | Same structural role |
| 3 | `ed-modbar` / module bar | `.ed-modbar` | ⬜ Not started | Vertical button bar |
| 4 | `ed-wire` / ticker | `.ed-wire` | ⬜ Not started | Marquee structure |
| 5 | `ed-main` / main area | `.ed-main` | ⬜ Not started | Grid layout |
| 6 | `ed-session-bar` | `.ed-session-bar` | ⬜ Not started | Timeline track |
| 7 | `ed-pnl-bars` | `.ed-pnl-bars` | ⬜ Not started | P&L visualization |
| 8 | `ed-session-track` | `.ed-session-track` | ⬜ Not started | Progress track |
| 9 | `ed-pos-guards` | `.ed-pos-guards` | ⬜ Not started | 3-button grid |
| 10 | `ed-pop` / popovers | `.ed-pop` | ⬜ Not started | Drawers/popups |
| 11 | `ed-pop-card` | `.ed-pop-card` | ⬜ Not started | Card modal |
| 12 | `ed-pop-item` | `.ed-pop-item` | ⬜ Not started | Item lists |

### 3.2 Color Mapping (Current → New)
| Current Theme | Current Hex | New Target (from design) | Mapping Action |
|---------------|-------------|--------------------------|----------------|
| editorial | `#f5f3eb` → bg, `#102e33` → primary, `#bc8448` → accent | Map to new theme system | Extract Hex → update Next.js/Tailwind config |
| midnight | `#0b1a1f` → bg, `#11262c` → panel, `#34c5be` → accent | Same | |
| emerald | `#eaf2ef` → bg, `#ffffff` → cards, `#067a63` → accent | Same | |
| sandstone | `#f6efe2` → bg, `#2b211a` → panels | Same | |

### 3.3 Typography Mapping
| Aspect | Current | New | Action |
|--------|---------|-----|--------|
| Font family | `YSDesk` / `Segoe UI` / system | `YSDesk` (WOFF files) | Add font files to `/public/fonts/` or `next/font` |
| Font weights | 400, 600, 700, 900 | Same 4 weights from YSDesk | Ensure all 4 weights are loaded |
| Monospace usage | `ui-monospace`, `tabular-nums` | May need to preserve or map | Check if P&L displays need tabular-nums |
| Base size | 14px, line-height 1.5 | Likely same | Verify in new design CSS |

### 3.4 Data Connectivity Mapping
| Data Source | Current Implementation | New Implementation Needed | Priority |
|-------------|------------------------|---------------------------|----------|
| MT5 connection | `services/nexus_data/mt5_*.py` | **Unchanged** — keep exactly as-is | 🔒 Critical |
| API endpoints | `services/nexus_api/routers/*.py` | **Unchanged** — same paths | 🔒 Critical |
| Dashboard data fetch | `next/config` / `src/pages/api/...` | **Must map to same endpoints** | 🔒 Critical |
| Static data (strategies, settings) | `data/` folder JSON + API | May keep same files or map | 📋 Medium |
| Theming | CSS variables / Tailwind | Map new Hex values to config | 📋 Medium |

### 3.5 Critical Preservation Checklist (Must-Not-Touch)
- [ ] All `services/nexus_data/` files (MT5 connector, worker)
- [ ] All `services/nexus_api/routers/*.py` (endpoints)
- [ ] Any WebSocket connections for real-time data
- ] State management store/config (Redux, Context, etc.)
- ] API keys / authentication tokens (if any)
- ] Database connection strings
- ] Environment variables (`*.env` files)
- ] Test scripts that exercise data flows

---

## 4. Execution Roadmap (Next 7 Days)

### Day 1-2: Asset Integration (Completed partly)
- [x] Create `_docs/ui_transition/` folder
- [x] Snapshot current state (00_current_state_snapshot.md)
- [x] Snapshot new design source (02_new_design_source.md) ← **Just created**
- [ ] Extract YSDesk fonts → Place in `dashboard/public/fonts/` or `src/assets/`
- ] Extract 4 theme Hex values → Update `tailwind.config.ts` or CSS variables
- ] Place `yemen-smart-logo.svg` → Replace current logo

### Day 3-4: Component Skeleton
- [ ] Create new Next.js components matching `ed-*` structure
- ] Set up `_app.tsx` / `layout.tsx` with new CSS variables
- ] Migrate static header structure from `index.html` to Next.js page/component
- ] Wire up navigation/routing if changed

### Day 5-6: Core Panel Migration
- ] Rebuild `ed-session-bar` → session timeline component
- ] Rebuild `ed-pnl-bars` → P&L bars component (ensure real data feeds)
- ] Rebuild `ed-session-track` → progress track component
- ] Rebuild `ed-pos-guards` → position guard buttons

### Day 7: Testing & Documentation
- [ ] Test: all buttons interact, data displays real values
- [ ] Test: theme toggling works (4 themes)
- [ ] Update documentation with actual changes made
- [ ] Final snapshot of "post-transition" state

---

## 5. Success Criteria (Definition of Done)

✅ **Visual**: Dashboard UI looks "YemenSmart NEXUS style" (correct fonts, colors, layout)
✅ **Functional**: All buttons work, modals open, navigation functions
✅ **Data**: Real market data displays correctly (no broken API connections)
✅ **Themes**: 4 theme options toggle and show proper color schemes
✅ **Performance**: Page load time similar or better than before
✅ **Documentation**: All changes recorded in `_docs/ui_transition/`
✅ **Backup**: Original dashboard backed up and recoverable

---

*Documentation version: 0.2 — Created 2026-11-27. Will be updated iteratively through transition phase.*