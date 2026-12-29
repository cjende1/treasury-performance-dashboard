# Merck Work Agent Handoff — Command Center & Dark Shell (`app_shell/`)

> ## **CRITICAL RULE — DO NOT OVERWRITE LOCAL WORK**
> **Christian's local `Cash_Forecast_Manager` workspace contains newer local changes to dashboard wiring and Merck shared-drive data feeds (e.g., `executive_dashboard/`).**
> 1. **Back up first:** Before starting, run `git status` and commit or `git stash push -m "pre-app-shell-backup"` (or zip a backup) of all local work.
> 2. **Copy/update ONLY `app_shell/`** (and read `docs/command_center_screenshots/` as visual reference). **NEVER** re-vendor, `git reset`, `git checkout`, or overwrite `executive_dashboard/`, `bank_exposure/`, `cashflow_table/`, `market_policy/`, `common/`, loaders, or any data-feed code.
> 3. **Page migration is strictly wrapper-only:** Only add the 3–4 shell calls at the top of a page and move existing widgets into `with toolbar():` / `subview_tabs()` — **never** alter business logic, calculations, or data loaders.
> 4. **Prove scope afterward:** Run `git status` and `git diff --stat` after migrating and report the output to prove only `app_shell/` and the page-wrapper lines changed.

---

## Copy-Paste Prompt for Christian to Give the Merck Work Agent

> Pull the latest `main` from `https://github.com/cjende1/treasury-performance-dashboard.git` into a separate clone/folder (do **not** overwrite our local `Cash_Forecast_Manager` repo), then open and follow `app_shell/WORK_AGENT_SHELL_PROMPT.md` verbatim.
> **Hard rules:**
> 1. **Do NOT overwrite local work:** Back up our local changes first. Copy/update **only** `app_shell/` into `Cash_Forecast_Manager`. Never overwrite `executive_dashboard/`, `bank_exposure/`, `cashflow_table/`, `market_policy/`, `common/`, or any shared-drive loaders/data feeds.
> 2. Take `app_shell/` verbatim — zero visual, CSS, layout, or color edits to `app_shell/theme.css`, `app_shell/command_center.html`, `app_shell/shell.py`, or `app_shell/home.py`.
> 3. Do **not** touch any of the six approved dashboard HTML templates — verify all 7 SHA-256 (LF) hashes listed below before and after.
> 4. Migrate **one page at a time**, keeping all data wiring and widget logic unchanged; compare against `docs/command_center_screenshots/`.
> 5. Report back with `git status`, `git diff --stat`, before/after SHA-256 check output, and 1920×1080 screenshots of each migrated page.

---

## 1. Verify Approved Template Hashes (Before & After)

Run this exact SHA-256 (LF-normalized) check **before** and **after** migration. Every file must print `OK`:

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
    "app_shell/command_center.html": "d8876aa1b641f15daf622fd94a1cef8efacae05e2fd93b8c8f10e02ecc311e19",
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

---

## 2. Check `streamlit version` & Navigation Path

```bash
streamlit version
```

- **Streamlit `>= 1.36` (Recommended):** Use `app_shell.build_navigation(PAGE_CALLABLES)` which registers all 17 pages via `st.navigation(pages, position="hidden")`. Client-side navigation (`history.pushState` + `popstate`) keeps top-level Full Screen alive across page transitions.
- **Fallback for Streamlit `< 1.36`:** Pass `query_param_mode=True` to `render_top_nav()` and `render_home()`; `build_navigation()` automatically dispatches via `st.query_params.get("page", "command_center")`.
- **Dark theme config:** Merge `app_shell/config.toml.example` into `.streamlit/config.toml` without overwriting existing server/port settings.
- **Local Merck logo (NEVER commit):** Drop the official SVG locally at `assets/merck_logo.svg`. It is gitignored and auto-detected by `shell.py` and `home.py`.

---

## 3. Full-Screen Workspace Mode (Built-In)

`render_top_nav()` and `render_home()` automatically provide **top-level document Full-Screen Workspace Mode**:
- Clicking any workspace tile, mega-menu link, or `Ctrl+K` palette item from the Command Center calls `window.parent.document.documentElement.requestFullscreen()` **inside the click gesture** before navigating.
- Because the **entire app document** is full screen (not just an inner dashboard iframe), the shell header band, toolbar selectors, and **Refresh data** button stay visible and usable inside full screen.
- Preference is persisted in `localStorage["cc_fullscreen"]`. In Streamlit `>= 1.36`, client-side navigation preserves `document.fullscreenElement` across page switches. If a hard reload occurs (e.g., direct URL load or older Streamlit), a compact **"Enter full screen"** pill appears automatically in the top bar and re-requests full screen on the next click.
- The top bar always includes a **Full Screen / Exit Full Screen (Esc)** toggle. If the Fullscreen API is blocked (e.g., embedded iframe or iOS Safari), the shell falls back gracefully to `.tcc-fs-fallback` maximized-viewport CSS.

---

## 4. Deep Links (`?view=<slug>`) & Converting `st.tabs` to `subview_tabs`

Streamlit's native `st.tabs` cannot be selected programmatically via URL query params. To enable direct deep links from the Command Center and mega-menu (e.g., `/trading?view=cp-maturity-ladder`), replace only the `st.tabs(...)` switch with `subview_tabs(options, key=...)`. **Keep every tab's body code 100% unchanged.**

### Worked Example — `Daily Trading`

**Before:**
```python
tab1, tab2, tab3, tab4, tab5, tab6 = st.tabs([
    "Breakeven Analysis",
    "Breakeven Analysis (Enhanced)",
    "Horizon Analysis",
    "CP Maturity Ladder",
    "Show the Math",
    "Horizon Show the Math",
])
with tab1:
    render_breakeven()
with tab4:
    render_cp_maturity_ladder()
```

**After:**
```python
from app_shell import (
    TRADING_SUBVIEWS, apply_theme, render_top_nav,
    page_header, toolbar, subview_tabs, data_sources_pill,
)

apply_theme()
render_top_nav("trading")
page_header(
    title="Daily Trading",
    breadcrumbs=("Command Center", "Trading"),
    subtitle="Commercial paper screening, rate-path breakeven analytics, and maturity ladder execution.",
    chips=(f"{n_ranked} CP offerings ranked · {n_sb} Strong Buy · {n_buy} Buy", boom_ts, wirp_ts),
)

with toolbar():
    r1, r2, r3, r4, r5, r6 = st.columns([1.9, 1.0, 1.1, 1.0, 1.1, 0.9])
    # Move existing Rate Path radio, Threshold (%), Maturity Range, Cap at Ask, Allocation ($MM), Refresh data here unchanged

active_view = subview_tabs(TRADING_SUBVIEWS, key="trading_subview")
if active_view == "breakeven-analysis":
    render_breakeven()
elif active_view == "breakeven-analysis-enhanced":
    render_breakeven_enhanced()
elif active_view == "horizon-analysis":
    render_horizon()
elif active_view == "cp-maturity-ladder":
    render_cp_maturity_ladder()
elif active_view == "show-the-math":
    render_show_math()
elif active_view == "horizon-show-the-math":
    render_horizon_math()
```

*(If another page still keeps native `st.tabs`, `app_shell/theme.css` also styles `st.tabs` and `st.number_input` `+/-` steppers dark automatically.)*

---

## 5. Light Operational / Form-Heavy Pages (Worked Example: `Run Forecast`)

Operational pages like `Run Forecast` that previously used custom light HTML cards or navy bar headers can adopt the dark shell cleanly without touching any forecast calculation or file-generation logic. Swap custom light HTML blocks for these four helpers from `app_shell`:
- `kpi_strip(items, pill="Ready to run")` — replaces white summary header cards
- `section(title, badge="")` — replaces solid navy section bars with Merck-teal hairline headers inside `st.container(border=True)`
- `status_table(rows)` — renders the dark pipeline steps table (`Load`, `Validate`, `Calculate`, `Commentary`, `Generate outputs`, `Reconcile`)
- `deliverable_card(title, meta, badge)` — dark card paired with your existing `st.download_button(...)`

**After (wrapper excerpt for `Run Forecast`):**
```python
from app_shell import (
    apply_theme, render_top_nav, page_header,
    kpi_strip, section, status_table, deliverable_card,
)

apply_theme()
render_top_nav("run_forecast")
page_header(
    title="Run Forecast",
    breadcrumbs=("Command Center", "Forecast"),
    subtitle="Configure monthly cash forecast cycle, validate source workbooks, and generate official deliverables.",
)

kpi_strip(
    [
        ("Forecast Period", forecast_period),
        ("Current", current_label),
        ("Comparison", comparison_label),
        ("Budget", budget_label),
        ("Actuals Through", actuals_through_str),
        ("Readiness", f"{ready_count} / 4"),
    ],
    pill="Ready to run" if ready_count == 4 else "Action needed",
)

col_left, col_right = st.columns(2, gap="medium")
with col_left:
    with st.container(border=True):
        section("Forecast Context", badge="Cycle Inputs")
        # existing selectboxes unchanged
    with st.container(border=True):
        section("Run Parameters", badge="Controls")
        # existing date_inputs, P&L commentary threshold number_input, Advanced settings expander unchanged

with col_right:
    with st.container(border=True):
        section("Run Configuration", badge="Package Mode")
        # existing selects, st.info note, Analysis kit chips unchanged
    with st.container(border=True):
        section("Forecast Lifecycle", badge="Step 1 · Validate")
        # existing Regenerate Official Package button unchanged (type="primary")

section("Forecast Run — Pipeline Steps", badge="6 / 6 Complete")
status_table(pipeline_step_rows)

section("Deliverables", badge="5 Files Ready")
for col, item in zip(st.columns(5), deliverable_items):
    with col:
        deliverable_card(item["title"], meta=item["meta"], badge="Official")
        st.download_button("Download", data=item["bytes"], file_name=item["name"], use_container_width=True)
```

---

## 6. Print Ready Light View & `@media print` (Built-In on Every Page)

- Every page using `page_header()` automatically gets a **Print Ready** icon button on the right side of the header band.
- Clicking **Print Ready** switches the entire shell to a clean white executive print layout (light header, inputs, sections, KPI strip, status table, deliverable cards), hides the top nav bar and interactive-only buttons, and displays a sticky bar with **Print / Save as PDF** (`window.print()`) and **Back to Dark**.
- Native `@media print` rules in `app_shell/theme.css` enforce the same light print layout even if the user presses `Ctrl/Cmd+P` directly (standing rule: *screen stays dark, print is always light*).
- **Approved dashboard templates are NOT edited:** Each approved dashboard iframe already has its own Print Ready / `@media print` styling. Note that browser printing of the parent Streamlit page cannot reach inside cross-document iframe stylesheets unless the iframe itself triggers `@media print` (which modern Chrome/Edge do when printing the parent page, though for full multi-page dashboard PDF exports the dashboard's own Print Ready button remains available).

---

## 7. Reference Screenshots (`docs/command_center_screenshots/`)

Compare each migrated page at `1920×1080` against:
- `st_home.png`, `st_megamenu.png`, `st_megamenu_trading.png`, `st_palette.png`
- `st_fullscreen_state.png`
- `st_performance_analytics.png`, `st_exec_dashboard_new.png`
- `st_daily_trading_default.png`, `st_daily_trading_cp_ladder.png`
- `st_run_forecast.png`, `st_run_forecast_bottom.png`, `st_run_forecast_print_ready.png`
