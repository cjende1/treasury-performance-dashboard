# Merck Work Agent Handoff — Command Center & Dark Shell (`app_shell/`)

## Copy-Paste Prompt for Christian to Give the Merck Work Agent

> Pull the latest `main` from `https://github.com/cjende1/treasury-performance-dashboard.git`, then open and follow `app_shell/WORK_AGENT_SHELL_PROMPT.md` verbatim.
> Implement the approved Merck Global Treasury Command Center homepage and dark top-navigation shell (`app_shell/`) in `Cash_Forecast_Manager`.
> Rules:
> 1. Take `app_shell/` verbatim — make **zero** visual, CSS, layout, or color edits to `app_shell/theme.css`, `app_shell/command_center.html`, `app_shell/shell.py`, or `app_shell/home.py`.
> 2. Do **not** touch any of the six approved dashboard HTML templates — verify all 7 SHA-256 (LF) hashes listed in `app_shell/WORK_AGENT_SHELL_PROMPT.md` before and after.
> 3. Keep every page's existing selectors, buttons, data wiring, and business logic intact — only move existing selector widgets into `with toolbar():` and status/debug text into `data_sources_pill([...])`.
> 4. Migrate **one page at a time**, comparing each migrated page against the reference screenshots in `docs/command_center_screenshots/`.
> 5. Report back with the before/after SHA-256 check output and a 1920×1080 screenshot of each migrated page.

---

## 1. Pull Latest `main` & Verify Template Hashes (Before)

```bash
git pull origin main
```

Run this exact SHA-256 (LF-normalized) verification script **before** making any edits, and again **after** finishing:

```bash
python3 - <<'PY'
import hashlib, pathlib

EXPECTED = {
    "perf_dashboard_template.html": "68a03573bce9c60ebe6c5f9527f2aa5913afaeb158dd983a660c44dbeeabf5e1",
    "bank_exposure/bank_exposure_template.html": "4200b0f8f24d5b5b6e7874e1815f37c58e22ae057e12c699beae82dea6d2fa0d",
    "cashflow_table/cashflow_table_template.html": "62532c76d522ef1b9572cad996466df199e61b95fd1f874bd4e8ea58e3f0bccc",
    "market_policy/market_policy_template.html": "34326f72e41dfc6adbd721cc24cf5c8aef1b4a3e7bea9a9bfb3412e7bdf112be",
    "mockups/exec_dashboard_mockup.html": "02353a62aa978b211a93579b39242e74a412f78dea4fbf177a0a2d9f0c2e29ba",
    "executive_dashboard/executive_dashboard_template.html": "37bfc84807e4e0cbb4811abd9b1e796588d68335183dd948e5d11b010de62627",
    "app_shell/command_center.html": "0911257fd68f7e84d0c99f5264c4b9a60a35a2a5e6034589b7eea49ed33bb971",
}

ok = True
for rel, want in EXPECTED.items():
    p = pathlib.Path(rel)
    if not p.exists():
        print(f"MISSING  {rel}")
        ok = False
        continue
    got = hashlib.sha256(p.read_bytes().replace(b"\r\n", b"\n")).hexdigest()
    status = "OK" if got == want else "MISMATCH"
    if status != "OK":
        ok = False
    print(f"{status:8s} {rel}  {got}")

raise SystemExit(0 if ok else 1)
PY
```

Every single file above must print `OK`. Never modify any of them.

---

## 2. Check `streamlit version` & Choose Navigation Path

```bash
streamlit version
```

### Path A — Streamlit `>= 1.36` (Recommended)
Use `st.navigation(pages, position="hidden")` via `app_shell.build_navigation(PAGE_CALLABLES)` in your entrypoint (e.g., `app.py`):

```python
import streamlit as st
from app_shell import build_navigation
from app_shell.home import render_home

st.set_page_config(
    page_title="MERCK · Global Treasury — Command Center",
    layout="wide",
    initial_sidebar_state="collapsed",
)

PAGE_CALLABLES = {
    "command_center": lambda: render_home(as_of="Dec 28, 2026", status="Live · Official"),
    "executive_dashboard": page_executive_dashboard,
    "executive_dashboard_new": page_executive_dashboard_new,
    "project_overview": page_project_overview,
    "run_forecast": page_run_forecast,
    "results": page_results,
    "reconciliation": page_reconciliation,
    "reports": page_reports,
    "week_ahead": page_week_ahead,
    "variance_analysis": page_variance_analysis,
    "forecast_vs_prior": page_forecast_vs_prior,
    "forecast_revisions": page_forecast_revisions,
    "ic_funding": page_ic_funding,
    "performance": page_performance,
    "performance_analytics": page_performance_analytics,
    "trading": page_trading,
    "exposure_compliance": page_exposure_compliance,
}

nav = build_navigation(PAGE_CALLABLES)
nav.run()
```

Because `position="hidden"` suppresses Streamlit's default sidebar navigation and `app_shell/theme.css` hides the Streamlit header/toolbar/sidebar/footer, the native parent-DOM top mega-menu bar (`render_top_nav()`) and `Ctrl/Cmd+K` palette navigate directly across URL paths (`/performance_analytics`, `/executive_dashboard_new`, etc.) with zero white strip.

### Path B — Fallback for Streamlit `< 1.36`
1. `apply_theme()` already hides the Streamlit sidebar and default multipage nav via CSS.
2. Pass `query_param_mode=True` to `render_top_nav(active_page, query_param_mode=True)` and `render_home(..., query_param_mode=True)`.
3. `build_navigation(PAGE_CALLABLES)` automatically falls back to `st.query_params.get("page", "command_center")` and dispatches the selected page callable (or you can wire `st.page_link` inside a hidden router if using `pages/`).

---

## 3. Copy `app_shell/` & Configure Dark Theme

1. Copy the entire `app_shell/` directory verbatim into `Cash_Forecast_Manager/app_shell/`.
2. Merge `app_shell/config.toml.example` into `Cash_Forecast_Manager/.streamlit/config.toml` (do **not** overwrite existing server/port/auth settings — only add/update the `[theme]` and `[ui]` blocks).
3. **Optional local Merck logo (NEVER commit):**
   - Drop the official Merck SVG logo locally at `assets/merck_logo.svg` on the work machine.
   - `app_shell/shell.py` and `app_shell/home.py` detect `assets/merck_logo.svg` automatically and render it in both the top bar and Command Center hero. If absent, the clean `MERCK` wordmark renders automatically.
   - Confirm `assets/merck_logo.svg` is listed in `.gitignore` before any `git commit`.

---

## 4. Per-Page Migration Recipe (3–4 Lines)

For each page, keep all existing data loaders, selector widgets, buttons, and dashboard HTML rendering **100% unchanged**. Only wrap the chrome:

1. Call `apply_theme()` and `render_top_nav("<page_id>")` at the top of the page.
2. Replace any ad-hoc `st.title(...)` / white header banner with `page_header(title, breadcrumbs, subtitle)`.
3. Move existing selector widgets (`st.date_input`, `st.selectbox`, `st.button`, etc.) inside `with toolbar():`.
4. Move gray status/debug lines (`st.caption`, `st.info`, sync timestamps, file paths) into `data_sources_pill([...])`.

### Before / After Example (`Performance Analytics`)

**Before:**
```python
import streamlit as st

st.title("Performance Analytics")
st.caption("Loaded synthetic_perf.json · Clearwater tie-out untouched")

c1, c2, c3, c4 = st.columns([1.2, 1.1, 1.3, 0.8])
with c1:
    as_of = st.date_input("As-of date", value=default_date)
with c2:
    period = st.selectbox("Period", ["MTD", "QTD", "YTD", "Trailing 12M"])
with c3:
    portfolio = st.selectbox("Portfolio", ["Consolidated", "Onshore", "Offshore (4ZTI)"])
with c4:
    refresh = st.button("Refresh")

render_perf_dashboard(as_of, period, portfolio, refresh)
```

**After:**
```python
import streamlit as st
from app_shell import apply_theme, render_top_nav, page_header, toolbar, data_sources_pill

apply_theme()
render_top_nav("performance_analytics")
page_header(
    title="Performance Analytics",
    breadcrumbs=("Command Center", "Performance"),
    subtitle="Portfolio yield attribution, benchmark spreads, and income vs budget.",
)

with toolbar():
    c1, c2, c3, c4 = st.columns([1.2, 1.1, 1.3, 0.8])
    with c1:
        as_of = st.date_input("As-of date", value=default_date)
    with c2:
        period = st.selectbox("Period", ["MTD", "QTD", "YTD", "Trailing 12M"])
    with c3:
        portfolio = st.selectbox("Portfolio", ["Consolidated", "Onshore", "Offshore (4ZTI)"])
    with c4:
        st.markdown("<div style='height:26px'></div>", unsafe_allow_html=True)
        refresh = st.button("Refresh", type="primary", use_container_width=True)

data_sources_pill([
    "Loaded latest performance payload",
    "Clearwater Performance page remains untouched on /performance",
])

render_perf_dashboard(as_of, period, portfolio, refresh)
```

---

## 5. Migrate ONE Page at a Time & Verify Visually

Recommended rollout order:
1. `command_center` (Command Center homepage via `app_shell.home.render_home`)
2. `executive_dashboard_new` (Executive Dashboard (New) — Copy latest blotter + Reload Daily Master in `toolbar()`, sync lines in `data_sources_pill()`)
3. `performance_analytics` (Performance Analytics — As-of date / Period / Portfolio + Refresh in `toolbar()`)
4. Remaining pages one by one: `results`, `exposure_compliance`, `trading`, `run_forecast`, `reconciliation`, `reports`, `week_ahead`, `variance_analysis`, `forecast_vs_prior`, `forecast_revisions`, `ic_funding`, `performance`, `executive_dashboard`, `project_overview`.

After each page:
- Compare at `1920×1080` against the reference screenshots in `docs/command_center_screenshots/`:
  - `st_home.png`
  - `st_megamenu.png`
  - `st_palette.png`
  - `st_performance_analytics.png`
  - `st_exec_dashboard_new.png`
  - `desktop_home_v3.png` (approved v3 standalone reference)
- Confirm **zero white top strip**, dark-styled Streamlit widgets, working mega-menu hover dropdowns, and working `Ctrl/Cmd+K` jump palette.

---

## 6. Hard Guardrails

- **No visual/CSS edits** to `app_shell/theme.css`, `app_shell/command_center.html`, or any of the six approved dashboard templates.
- **No real Merck data, account codes, counterparties, `.xlsx`/`.xlsm`, or logo files** committed to any public repository.
- Use **"Onshore"** (never "Domestic") and **"4ZTI"** for the offshore pool.
- Re-run the Section 1 SHA-256 verification script after migration and report back with the hash check output and screenshots of every migrated page.
