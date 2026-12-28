# WORK AGENT HANDOFF — Merck Treasury Performance, Exposure, Cash Flow & Executive Dashboard

**CRITICAL VISUAL PRESERVATION RULE — READ FIRST**
1. **Copy the approved template files verbatim.**
2. **Verify every template against its listed SHA-256 hash below BEFORE AND AFTER copying.**
3. **Make NO visual, CSS, chart, layout, or text edits — zero.**
4. **ONLY wire data** through the JSON payload (build payloads from internal sources, ensure `validate_payload()` returns `[]`, and inject via the provided page helpers).
5. **Report back with SHA-256 verification output, `validate_payload()` output (`[]`), and side-by-side screenshots compared against `mockups/exec_dashboard_mockup.html`.**
6. **DO NOT TOUCH** the existing Performance (Clearwater tie-out) page, the CP Tie-Out Bridge, or any other local Streamlit app upgrades.

> **Executive Dashboard Landing Page — APPROVED Visual Baseline (`44f151fa`, Dec 27, 2026) + A3 Data-Driven Wiring (`cac39895`, Dec 28, 2026):** Christian approved the visual design at `44f151fa` (`mockups/exec_dashboard_mockup.html`) and approved the A3 data-driven panel wiring merged on `main` at `cac39895b34e384bb124086e18175dd1ee3af3ed`. All 19 panels (P1–P19) in `executive_dashboard/executive_dashboard_template.html` now read strictly from `INJECTED_PAYLOAD` (`executive_dashboard/v1`) with zero visual, CSS, chart, or layout changes vs `44f151fa`, only the two approved G3 text updates (confirmed 5% Tier 2 cap wording; payload-driven annual budget text), P14 legacy cash-flow hiding, P17 fund look-through as-of footnote, and all 5 other templates byte-identical.

---

## SHA-256 Manifest (Verify BEFORE and AFTER Copying)

| File | Status | SHA-256 |
|---|---|---|
| `perf_dashboard_template.html` | Original (byte-identical to `8cc091e`) — **DO NOT TOUCH** | `68a03573bce9c60ebe6c5f9527f2aa5913afaeb158dd983a660c44dbeeabf5e1` |
| `bank_exposure/bank_exposure_template.html` | Approved module template | `4200b0f8f24d5b5b6e7874e1815f37c58e22ae057e12c699beae82dea6d2fa0d` |
| `cashflow_table/cashflow_table_template.html` | Approved module template (investment exclusion + footnotes) | `62532c76d522ef1b9572cad996466df199e61b95fd1f874bd4e8ea58e3f0bccc` |
| `market_policy/market_policy_template.html` | Approved Market & Policy standalone template | `34326f72e41dfc6adbd721cc24cf5c8aef1b4a3e7bea9a9bfb3412e7bdf112be` |
| `executive_dashboard/executive_dashboard_template.html` | **APPROVED (Dec 28, 2026, A3 data-driven, `cac39895`; visual baseline `44f151fa`)** — raw & LF-normalized | `37bfc84807e4e0cbb4811abd9b1e796588d68335183dd948e5d11b010de62627` |
| `mockups/exec_dashboard_mockup.html` | **APPROVED (Dec 27, 2026)** Visual reference mockup | `02353a62aa978b211a93579b39242e74a412f78dea4fbf177a0a2d9f0c2e29ba` |

Verification command (Bash / Git Bash):
```bash
sha256sum perf_dashboard_template.html \
  bank_exposure/bank_exposure_template.html \
  cashflow_table/cashflow_table_template.html \
  market_policy/market_policy_template.html \
  executive_dashboard/executive_dashboard_template.html \
  mockups/exec_dashboard_mockup.html
```

PowerShell equivalent:
```powershell
Get-FileHash perf_dashboard_template.html, `
  bank_exposure/bank_exposure_template.html, `
  cashflow_table/cashflow_table_template.html, `
  market_policy/market_policy_template.html, `
  executive_dashboard/executive_dashboard_template.html, `
  mockups/exec_dashboard_mockup.html -Algorithm SHA256 | Format-Table -AutoSize
```

---

## Approved Payload Contract Updates (Dec 27, 2026)

- **Removed (rejected by `validate_payload()`):** `scopes[s].blotter.planned_count` and `scopes[s].blotter.planned_usd`. There is **no daily trade plan** — do not emit "Executed vs Plan" or "Volume vs target".
- **Added / Active fields:**
  - `meta.last_updated` (ISO-8601 timestamp with timezone), `meta.today_status` (`"preliminary"` | `"locked"`), `meta.lock_time` (`"12:05"`).
  - `scopes[s].kpis.yield_windows`: `today`, `mtd`, `ytd` annualized balance-weighted blended yields (all-in: sweep, Gov MMFs, LVNAVs, CP).
  - `scopes[s].blotter.pending_count` and `scopes[s].blotter.income_today_vs_budget`: `actual_usd`, `budget_usd`, `variance_usd`, `pct_of_budget`, `annualized_yield_pct`, `mtd_actual_usd`, `mtd_budget_usd`, `mtd_pct_of_budget`, `annual_budget_usd` (`400_000_000`, 2027 annual budget where daily slice = rate curve × projected avg balance, all-in sweep/Gov MMFs/LVNAVs/CP). Combined = exact sum of 4ZT2 + 4ZTI.
  - `scopes[s].maturity_ladder.max_maturity_date`, `max_maturity_days`, `bucketing_mode` (`"weekly"` when max ≤ ~13 weeks, else `"weekly_then_monthly"` with W1–W8 weekly then monthly through max maturity; no 6-month fixed horizon; Tier 2 ≤ 90 days).
  - `scopes[s].industry_breakdown`: `rows` sorted descending by `exposure_usd`, totaling 100.00% of `total_portfolio_usd`, with `Banks` direct exposure tying to the Bank Exposure tab (LVNAV look-through inside `LVNAV Funds Look-Through`).

---

## OPEN ITEMS FOR THE WORK AGENT (Non-Blocking) — #1, #2 and #3 RESOLVED Dec 27, 2026; #4 still open; NEW: confirm bank_limit_basis

Do NOT block delivery on these items — keep current defaults and flag them in your handoff report for Christian:

1. **RESOLVED (Dec 27, 2026) — Tier 2 Portfolio Cap = 5%:** Christian confirmed the Tier 2 combined portfolio cap is **5%** of total portfolio. Configured as `tier2_portfolio_cap_pct = 5.0` in `executive_dashboard/config/executive_config.json` and `tier2_combined_cap_pct = 0.05` in `bank_exposure/config/limits.json`; placeholder labels removed. Tier 2 per-issuer $25M and 3-month max maturity unchanged. Tier 1 stays 3% of Daily Master total cash − $10mm buffer.
2. **RESOLVED (Dec 27, 2026) — Per-Bank Limits = Bank Exposure Allocation workbook.** Read it locally from OneDrive: `Documents - GCM/Month End/Cash and CP Forecast/Cash_Forecast_Manager/inputs/Bank Allocation for dashboard/`, latest file matching `Bank Allocation for Dashboard - *.xlsx` (explicit path override allowed). Set `direct_bank_limits_folder` (or `direct_bank_limits_source`) in `bank_exposure/config/limits.json` to the LOCAL path. Sheet `Bank Allocations`; B3 = as-of; C5 = units (`$Millions`); header row 6 (A Country, B Bloomberg Bank Name, C Total, D Comments); data from row 7 to the first blank row. **The workbook stays on OneDrive and must NEVER be committed or copied to GitHub.** Check the B3 `As of` value against the filename month and report any mismatch (`as_of_mismatch`). **NEW OPEN QUESTION:** confirm `bank_limit_basis` — `"direct"` (default) or `"direct_plus_lookthrough"`.
3. **RESOLVED (Dec 27, 2026) — SSB DIR = State Street USD Liquidity LVNAV Fund (IE00BBT33N09):** Christian confirmed `SSB DIR` on the offshore 4ZTI Trading Blotter is the State Street USD Liquidity LVNAV Fund. `ssb_dir_treatment = "fund"`; the ambiguity warning has been removed. The State Street look-through now uses the fund's monthly report sector weights (provided Dec 27, 2026): unsecured bank 62.36%.
4. **"Investment income" Lines in Cash Flow Table:** Investment principal/trade lines (CP maturities/purchases, MMF/LVNAV subscriptions/redemptions) are excluded from the Past Week / Week Ahead operating cash flow tables. Confirm with Christian whether `"Investment income"` (interest/dividend coupon receipt) lines should remain in the cash flow table or also be excluded.

---

## Data Wiring Guide (Data Only — No Visual Edits)

1. **Snapshot Columns & Entity Prefixes:**
   - Forecast snapshot columns use `T2_` (Onshore `4ZT2`) and `TI_` (Offshore `4ZTI`) prefixes — **never** emit `"Domestic"`; normalize all entity labels to `Combined`, `4ZT2`, `4ZTI`.
   - Primary forecast input is the saved forecast snapshot via `cashflow_table.loaders.forecast.load_forecast_snapshot()` and `cashflow_table.build_payload.build_from_files(daily_master_path=..., snapshot_path=...)`.
2. **PM Export Columns:**
   - Wire Bloomberg PM Export holdings (Account/Entity, Issuer, Instrument Type, Bloomberg Industry Group, Par/Market Value, Yield, Maturity Date, Rating/Tier, MTM NAV for LVNAVs) into `bank_exposure` and `executive_dashboard` builders.
3. **Bloomberg WIRP & Breakeven Analysis Engine (`app/ui_trading.py`):**
   - Pass daily Bloomberg WIRP export (CSV/Excel) to `market_policy.build_payload.build_market_policy_payload(wirp_path=..., pm_holdings_path=...)` (adjust column headers in `market_policy/config/wirp_columns.json` if needed).
   - Register Christian's existing Breakeven Analysis engine from `app/ui_trading.py` into `market_policy/calc/breakeven.py`:
     ```python
     from market_policy.calc.breakeven import BreakevenAdapter, register_breakeven_adapter
     from app.ui_trading import compute_breakeven_rate  # existing Streamlit engine

     class UiTradingBreakevenAdapter(BreakevenAdapter):
         engine_name = "app.ui_trading"
         def breakeven_rate(self, holding, scenario):
             return compute_breakeven_rate(holding, scenario)

     register_breakeven_adapter(UiTradingBreakevenAdapter())
     ```
   - Optional CME FedWatch EOD API (~$25/mo, OAuth2) stays disabled by default in `market_policy/config/cme_fedwatch_config.json`.
4. **2027 $400mm Annual Income Budget:**
   - Daily budget slice = `budget rate curve × projected average balance` (all-in: sweep, Gov MMFs, LVNAVs & CP), summing to ~$400mm annual 2027 budget; Combined = exact sum of 4ZT2 + 4ZTI.
5. **Business-Day Noon Lock (12:05 `America/New_York`):**
   - Config: `executive_dashboard/config/executive_config.json` → `noon_lock` (`lock_time: "12:05"`, `timezone: "America/New_York"`, `business_days: ["Mon".."Fri"]`, optional `holidays_path`).
   - Helper: `executive_dashboard/noon_lock.py` → `run_noon_lock_refresh(payload_builder=..., snapshot_dir=...)` stamps `meta.last_updated`, `meta.today_status` (`"preliminary"` before 12:05 ET or non-business days; `"locked"` at/after 12:05 ET on business days), and `meta.lock_time`, validates via `validate_payload()`, and persists the locked daily snapshot locally.
   - Schedule at 12:05 `America/New_York` Mon–Fri via:
     - **Windows Task Scheduler:** Mon–Fri `12:05` running `python -m executive_dashboard.noon_lock --snapshot-dir <internal_dir>`
     - **Cron:** `5 12 * * 1-5` (`TZ=America/New_York`)
     - **Databricks Job:** Quartz cron `0 5 12 ? * MON-FRI` (`America/New_York`)
6. **Existing Performance & Local Upgrades (DO NOT TOUCH):**
   - Do **not** modify `perf_dashboard_template.html`, `page_treasury_perf.py`, `perf_engine.py`, `DATA_CONTRACT.md`, `README.md`, `sample_data.json`, the existing **Performance (Clearwater tie-out)** page, the **CP Tie-Out Bridge**, or any other local Streamlit app upgrades.
7. **Synthetic-Only Public Repo Rule:**
   - **NEVER** commit real Merck data, balances, account numbers, counterparties, Excel workbooks (`.xlsx`/`.xlsm`), `.env` files, or proprietary data to `cjende1/treasury-performance-dashboard`.

## Input File Locations (OneDrive for Business, read-only) — added Dec 27, 2026

Christian's live operational files are on OneDrive for Business. The paths below are config defaults in `executive_dashboard/config/executive_config.json` → `input_paths` (override `onedrive_root`, or pass `root=` / folder overrides to the resolver). Resolved by `common/input_paths.py`.

**OneDrive root:** `OneDrive - Merck Sharp & Dohme LLC` (Explorer shows *OneDrive > Christian - Merck Sharp & Dohme LLC*). On disk usually `%USERPROFILE%\OneDrive - Merck Sharp & Dohme LLC\...`. **Resolve the real root on your machine; do not hardcode a user profile.** Resolution order: explicit override → `input_paths.onedrive_root` → `%OneDriveCommercial%` / `%OneDrive%` (if the folder name matches) → `%USERPROFILE%\OneDrive - Merck Sharp & Dohme LLC` (or `~/...`).

**Live folder:** `<OneDrive root>\Documents - GCM\Daily Trading\01 - Operational Files\`
- **Daily Master:** `Daily_Master 2026.xlsm`; year-roll pattern `Daily_Master YYYY.xlsm` (latest year, or a requested year). **Exclude** copies with anything after the year, e.g. `Daily_Master 2026 - Forecast as of 12-4.xlsm`.
- **Current-month Trading Blotter:** `Trading Blotter (12.2026 December).xlsm`; pattern `Trading Blotter (MM.YYYY <Month>).xlsm`. Pick the latest MM.YYYY in the live folder.
- **Ignore:** `2026 and 2027 Offshore Activity.xlsx`, `New TSAPI_2026.xlsm`, `GCM IC Loans as of 9_15_26.xlsx`, and all subfolders except as noted.
- **Breakeven:** subfolder `Breakeven Trade Analysis\`. The repo's Breakeven adapter (`market_policy/calc/breakeven.py`) takes no file path — it calls Christian's engine from `app/ui_trading.py` — so this folder is recorded only as the likely location of Breakeven files, **for Christian to confirm**.

**Archive of past monthly blotters:** `<OneDrive root>\Documents - GCM\Daily Trading\01 - Operational Files\adhoc\Monthly Trading Blotters\`
- Names vary: `Trading Blotter (02.2026 February) v1.xlsm`, `Trading Blotter (02.2025 Feb).xlsm`, `Trading Blotter (05.2025 May) MMF Calcs.xlsm`, `(03.2025 Mar)`, `(04.2025 Apr)`, `(01.2025 Jan)`. Only the `(MM.YYYY` part is parsed. Coverage runs from 01.2025 to 12.2026; a Dec 2026 copy is also in the archive.
- **Rule:** the live folder always wins for the current month; the archive is used only for prior months (history, MTD/YTD).
- Several archive files for one month (e.g. a `v1` and the base file): prefer the base name `Trading Blotter (MM.YYYY Month).xlsm`, then the latest modified time, and log a warning.

**Read-only handling:** treat every file as read-only and never write to them. Open with openpyxl `read_only=True, data_only=True`, or copy to a temp file first (`common.input_paths.open_readonly()` copies to a temporary folder and deletes the copy afterwards) because OneDrive / Excel may have them open or locked. Skip `~$` lock files. Never commit any `.xlsx` / `.xlsm`.

**Bank Allocation (per-bank limits):** `<OneDrive root>\Documents - GCM\Month End\Cash and CP Forecast\Cash_Forecast_Manager\inputs\Bank Allocation for dashboard\`, latest `Bank Allocation for Dashboard - *.xlsx` (see open item #2 above). Also recorded in `input_paths.bank_allocation_folder`.

**Resolver API (`common/input_paths.py`):** `resolve_onedrive_root()`, `find_daily_master()`, `find_current_blotter()`, `list_archive_blotters()`, `blotter_for_month(month)`, `resolve_all()`, `open_readonly(path)`.
**Wiring:** `cashflow_table.build_payload.build_from_files(..., resolve_daily_master=True, onedrive_root=...)` locates the live Daily Master when no `daily_master_path` is given; `bank_exposure.build_bank_exposure_payload(..., daily_master="auto")` does the same for the Tier 1 cap. The Daily Master readers (`cashflow_table/loaders/daily_master.py`, `bank_exposure/calc/compliance.py`) read through a temporary copy. Calculation logic is unchanged; explicit paths still work as before. No payload contract change.

## Sidebar: Copy latest blotter — added Dec 27, 2026

Christian wants a Streamlit **sidebar** button that copies the latest live trading blotter into the archive folder so the Python engine reads fresh data.

**Placement (strict):** the button goes in the **Streamlit sidebar only**, rendered with `st.sidebar`. Do **not** put it on the locked landing page, and make **no edits** to any approved HTML template or mockup (the six SHA-256 values stay unchanged). It is a Streamlit widget outside the templates.

**Files**
- `common/blotter_sync.py` → `sync_latest_blotter(config=None, dry_run=False, *, confirm_overwrite=False, onedrive_root=None, source_folder=None, dest_folder=None) -> dict` (pure logic, no Streamlit import).
- `executive_dashboard/sidebar_blotter_sync.py` → `render_blotter_sync_button(config=None, onedrive_root=None)` (thin Streamlit component).
- `executive_dashboard/config/executive_config.json` → `blotter_sync`: `enabled` (true), `source_glob` (`Trading Blotter (*.xlsm`), `backup_subdir` (`_backup`), `backup_timestamp_format`, `require_overwrite_confirmation` (true), `button_label`. Folders come from the `input_paths` block.

**Behaviour**
- Source folder: the live folder `...\Documents - GCM\Daily Trading\01 - Operational Files\`, resolved with the `common/input_paths.py` OneDrive root logic.
- Picks the newest file **by modified time** among names matching `Trading Blotter (*.xlsm` only. `Daily_Master*` and every other file are excluded (the Daily Master can carry the same timestamp as the blotter). Not tied to the current month. `~$` lock files are skipped.
- Destination: `...\01 - Operational Files\adhoc\Monthly Trading Blotters\`, same filename. If that file exists, it is backed up first to `...\Monthly Trading Blotters\_backup\<name>.<timestamp>.xlsm`, then overwritten. With `require_overwrite_confirmation` true (default), the first click stops with `needs_confirmation` and the sidebar asks for a checkbox plus **Confirm overwrite** (or Cancel).
- The write is atomic: `shutil.copy2` to a temp name in the destination folder, then `os.replace`. The source is never modified. If the source cannot be read (locked by Excel / OneDrive), it is copied to a temp folder first and that copy is used; if that fails too, the sidebar shows a clear error.
- The sidebar then shows the source file and its modified time, the destination, and whether an existing file was overwritten (plus the backup path). After a successful copy it calls `st.cache_data.clear()` and `st.rerun()` so the payload rebuilds; the result is kept in `st.session_state` so the confirmation stays visible after the rerun. Every copy is logged (logger `common.blotter_sync`).
- The resolver rule is unchanged: the live folder still wins for the current month; the archive is used for prior months.

**How to wire it** (in the Streamlit app, not in any template):
```python
from executive_dashboard.sidebar_blotter_sync import render_blotter_sync_button

render_blotter_sync_button()          # renders inside st.sidebar; call it from the app's sidebar code
```
Pass `onedrive_root=...` if the OneDrive root on the machine needs an explicit override. Preview safely with `sync_latest_blotter(dry_run=True)`, which writes nothing. No payload contract change.
