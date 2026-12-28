# Copy-Paste Prompt for Merck Work Agent — Executive Dashboard Integration

> **Paste everything below the horizontal rule into your Merck work agent.**

---

You are integrating the newly approved **Merck Treasury Executive Dashboard** into our local Streamlit Cash Forecast Manager app. Follow every rule below **strictly and in order**. Losing approved visuals is my #1 concern — treat every approved HTML template as an immutable binary artifact.

### 1. Pull the Public Repo & Confirm `HEAD`
1. Run `git pull origin main` in `cjende1/treasury-performance-dashboard` and confirm `git rev-parse HEAD` is on `main` at or after the A3 data-driven panels commit **`cac39895b34e384bb124086e18175dd1ee3af3ed`** (this docs update commit is the latest `main` `HEAD`; approved visual baseline remains **`44f151fa`**).
2. Before touching any code, read in full:
   - `FORECAST_DASHBOARD_BUILD_BRIEF.md` (Golden Rules, dynamic payload contract, synthetic-only public repo rule, Section 10 delivery checklist)
   - `WORK_AGENT_HANDOFF.md`
   - `executive_dashboard/DATA_CONTRACT_EXECUTIVE.md`

### 2. Verify Every SHA-256 Hash BEFORE and AFTER Copying
Verify every template and mockup against this exact SHA-256 manifest **before** copying into the local app, and run the exact same hash check **after** copying to prove zero bytes changed:

| File | Expected SHA-256 |
|---|---|
| `perf_dashboard_template.html` | `68a03573bce9c60ebe6c5f9527f2aa5913afaeb158dd983a660c44dbeeabf5e1` |
| `bank_exposure/bank_exposure_template.html` | `4200b0f8f24d5b5b6e7874e1815f37c58e22ae057e12c699beae82dea6d2fa0d` |
| `cashflow_table/cashflow_table_template.html` | `62532c76d522ef1b9572cad996466df199e61b95fd1f874bd4e8ea58e3f0bccc` |
| `market_policy/market_policy_template.html` | `34326f72e41dfc6adbd721cc24cf5c8aef1b4a3e7bea9a9bfb3412e7bdf112be` |
| `executive_dashboard/executive_dashboard_template.html` | `37bfc84807e4e0cbb4811abd9b1e796588d68335183dd948e5d11b010de62627` *(raw & LF-normalized; A3 data-driven P1–P19 at `cac39895`, visuals identical to approved `44f151fa`, only G3 text updates; other 5 templates unchanged)* |
| `mockups/exec_dashboard_mockup.html` | `02353a62aa978b211a93579b39242e74a412f78dea4fbf177a0a2d9f0c2e29ba` |

### 3. Strict Visual Preservation Rules
- **Copy the approved templates verbatim.** Do **NOT** make any visual, CSS, chart, layout, color, font, or text edits.
- **Wire data ONLY through the JSON payload** (`/*__EXEC_DASHBOARD_JSON__*/null` and `<!--__CASHFLOW_TABLE_FRAGMENT__-->`).
- Run `validate_payload(payload)` on every generated payload (including real data and all synthetic samples) and confirm it returns `[]`.
- Confirm zero external network calls (ECharts 5.6.0 is bundled inline; works 100% offline) and that **Print Ready** light mode and `@media print` both render cleanly in light theme.
- **Never** emit `"Domestic"` anywhere — entity labels must be `Combined`, `4ZT2` (Onshore), and `4ZTI` (Offshore).

### 4. Approved Visual Checklist (Verify Your Screenshots Against `mockups/exec_dashboard_mockup.html`)
Every single item below was reviewed and approved by Christian and must appear identically in your rendered screenshots:
1. **Left Sidebar & Top Bar:**
   - Sidebar navigation sections: `Executive Dashboard`, `Forecast`, `Analytics`, `Exposure + Compliance`.
   - Top bar: As-of date, `Combined / 4ZT2 / 4ZTI` scope toggle, 4-option **Benchmark dropdown** (`SOFR−5bps`, `DCPF3M`, `DTB3`, `4ZTI Sleeve Blend`), `Print Ready` light toggle, and **Last updated + Preliminary / Locked badge** (`PRELIMINARY · intraday snapshot HH:MM ET` before 12:05 ET vs `LOCKED · noon close 12:05 ET` at/after 12:05 ET on business days).
2. **KPI Cards Row:**
   - 5 executive KPI cards including **Total Portfolio**, **Yield vs Benchmark** with interactive `Today / MTD / YTD` toggle (annualized balance-weighted blend across sweep, Gov MMFs, LVNAVs & CP; subtle `PRELIM` badge on `Today` when preliminary), **WAM / WAL**, **Bank Exposure**, and **Compliance Status / Exceptions**.
3. **Thin Market & Policy Strip (and Market & Policy Tab):**
   - Next FOMC meeting date, Hold / Cut / Hike implied probabilities, +25bp / +50bp portfolio impact, top 3 rate-sensitive names with break-even rates, and Bloomberg WIRP source note; full breakdown in the Market & Policy tab/view.
4. **Maturity Ladder (Dynamic Max Maturity — NOT Fixed 6-Month) + Exceptions Panel:**
   - Titled **Maturity Ladder** (zero `6-month` wording).
   - Dynamic horizon through each scope's actual max maturity: `W1–W8` weekly then monthly through max maturity (e.g., `Mar '27`, `Apr '27`) when max > ~13 weeks (Combined / 4ZTI, Tier 2 ≤ 90 days), or weekly through max maturity when shorter (4ZT2).
   - Paired side-by-side with the **Exceptions & Alerts** panel.
5. **Thin Today's Blotter Strip (Plan-Free):**
   - Shows **Executed & Pending trade counts** (e.g., `6 Trades Executed · 2 Pending`), trade chips, and **Income Today vs Daily Budget** (actual $ vs daily budget $, variance $ & %, annualized yield %, `PRELIM` badge when preliminary, MTD actual vs budget pace, and 2027 `$400mm` annual budget footnote).
   - **NO plan metrics:** `Executed vs Plan`, `Volume vs target`, `planned_count`, and `planned_usd` are **completely removed** and rejected by `validate_payload()`.
6. **Two-Stage Cash Forecast Waterfall + Counterparty Limit-Utilization Bars:**
   - Two-stage waterfall (Actuals | Forecast) paired with horizontal Counterparty Limit-Utilization bars (Tier 1 cap = `3% of Daily Master total cash − $10mm buffer`; Tier 2 = `$25mm/issuer`).
7. **Past Week / Week Ahead Cash Flow Tables:**
   - Compact Past Week & Week Ahead operating cash flow tables with **investment principal/trade rows excluded** (CP maturities/purchases, MMF/LVNAV subscriptions/redemptions) and explanatory footnotes.
8. **Industry Breakdown Panel (Immediately Above the 4 Exposure Tabs) + 4 Exposure Tabs:**
   - Dedicated **Industry Breakdown — Bloomberg Industry Group (PM Export)** card directly above the 4 exposure tabs: horizontal ECharts bar chart + `$` and `%` table sorted descending, totaling `100.00%`, with `Banks` direct exposure tying to the Bank Exposure tab and LVNAV bank look-through footnoted inside `LVNAV Funds Look-Through`.
   - Four Exposure tabs below it: `Bank`, `Industry` (synced with the breakdown above), `Top 10 Counterparties`, and `Ratings` (Tier 2 combined portfolio cap 5%, confirmed Dec 27, 2026).
9. **LVNAV NAV Stability + ±100bp Rate Sensitivity:**
   - **LVNAV MTM NAV Stability** panel showing each offshore LVNAV fund against the ±10bp collar (`0.9990–1.0010`, flagging ≥10bp drift).
   - **±100bp Rate Sensitivity** panel breaking down CP opportunity cost, LVNAV NAV drift, and Onshore Govt MMF impact.

### 5. Data Wiring Requirements (Data Only)
1. **Forecast Snapshot & `T2_` / `TI_` Prefixes:**
   - Map snapshot columns using `T2_` for Onshore (`4ZT2`) and `TI_` for Offshore (`4ZTI`). Load via `cashflow_table.loaders.forecast.load_forecast_snapshot()` and `cashflow_table.build_payload.build_from_files(daily_master_path=..., snapshot_path=...)`.
2. **PM Export Columns:**
   - Wire Bloomberg PM Export holdings (Account/Entity, Issuer, Instrument Type, Bloomberg Industry Group, Market/Par Value, Yield, Maturity Date, Rating/Tier, MTM NAV) into `bank_exposure` and `executive_dashboard` payload builders.
3. **Bloomberg WIRP:**
   - Feed daily Bloomberg WIRP export (CSV/Excel) into `market_policy.build_payload.build_market_policy_payload(wirp_path=..., pm_holdings_path=...)` (map headers in `market_policy/config/wirp_columns.json` if needed). Leave CME FedWatch disabled by default.
4. **Breakeven Adapter in `app/ui_trading.py`:**
   - Register Christian's existing Breakeven Analysis engine from `app/ui_trading.py` via `register_breakeven_adapter()` in `market_policy/calc/breakeven.py` so break-even rates come from the live trading engine rather than the Act/360 reference stub.
5. **2027 `$400mm` Income Budget:**
   - Compute daily budget slice = `budget rate curve × projected average balance` (all-in: sweep, Gov MMFs, LVNAVs & CP), summing to ~$400mm for 2027. Populate `blotter.income_today_vs_budget` so `Combined = 4ZT2 + 4ZTI` exactly.
6. **Business-Day Noon Lock (12:05 `America/New_York`):**
   - Wire `executive_dashboard/noon_lock.py` (`run_noon_lock_refresh`) with `executive_dashboard/config/executive_config.json` (`lock_time: "12:05"`, `timezone: "America/New_York"`) and schedule Mon–Fri at `12:05 America/New_York` via Windows Task Scheduler, cron (`5 12 * * 1-5`), or a Databricks Job (`0 5 12 ? * MON-FRI`).

### 6. What NOT to Touch
- **DO NOT** modify the existing **Performance (Clearwater tie-out)** page (`perf_dashboard_template.html`, `page_treasury_perf.py`, `perf_engine.py`, `DATA_CONTRACT.md`, `sample_data.json`).
- **DO NOT** modify the **CP Tie-Out Bridge**.
- **DO NOT** alter, overwrite, or regress any other local Streamlit app upgrades.

### 7. Synthetic-Only Public Repo Rule (Zero Real Data)
- **NEVER** commit real Merck data, balances, account numbers, counterparties, Excel files (`.xlsx`/`.xlsm`), `.env` files, or proprietary workbooks to `cjende1/treasury-performance-dashboard` or any public repository. All real data stays strictly inside the local Merck environment.

### 8. Open Items (Non-Blocking — Keep Defaults & Flag in Report)
Items #1, #2 and #3 were RESOLVED by Christian on Dec 27, 2026; item #4 remains open. New open question: confirm `bank_limit_basis`.
Do not block integration on these four items; keep current defaults and list their status in your final report:
1. **RESOLVED (Dec 27, 2026) — Tier 2 portfolio cap = `5%`** of total portfolio (confirmed by Christian). Tier 2 per-issuer `$25mm` and 3-month max maturity unchanged; Tier 1 remains `3% of Daily Master total cash − $10mm buffer`.
2. **RESOLVED (Dec 27, 2026) — Per-bank limits come from the "Bank Exposure Allocation" workbook.**
   - Path (relative to OneDrive): `Documents - GCM/Month End/Cash and CP Forecast/Cash_Forecast_Manager/inputs/Bank Allocation for dashboard/`
   - Use the latest file matching `Bank Allocation for Dashboard - *.xlsx` (the month in the name rolls over), or an explicit path if given. Set `direct_bank_limits_folder` (folder) or `direct_bank_limits_source` (explicit file) in `bank_exposure/config/limits.json` to the LOCAL path.
   - Layout: sheet `Bank Allocations`; A3 `As of`, B3 = as-of date/month; C5 = units label (`$Millions`); header row 6: A `Country`, B `Bloomberg Bank Name`, C `Total`, D `Comments`; data from row 7 until the first fully blank row. Limits are in $ millions.
   - Reader: `bank_exposure/adapters/bank_limits_excel.py` (openpyxl, read-only, `data_only=True`); layout is configurable under `direct_bank_limits` in `limits.json`. `direct_bank_limits_override` still works.
   - **The workbook stays local on OneDrive. NEVER commit it, copy it into the repo, or push it to GitHub** (`.xlsx`/`.xlsm` are git-ignored). Do not paste its limit values into code, docs, or reports that leave the Merck environment.
   - **As-of check:** surface B3 in the payload/footnote and check it against the month in the filename (the Dec 2026 file showed `December 2024` in B3). Report `as_of_mismatch` and the warning in your report.
   - A limit of 0 is a hard limit (any exposure = BREACH); carry the Comments text through.
   - **NEW OPEN QUESTION — `bank_limit_basis`:** default `"direct"` (CDs + time deposits + bank CP held directly) vs `"direct_plus_lookthrough"`. Keep `"direct"` and ask Christian to confirm.
3. **RESOLVED (Dec 27, 2026) — `SSB DIR` = State Street USD Liquidity LVNAV Fund (IE00BBT33N09)** (confirmed by Christian). `ssb_dir_treatment = "fund"`; ambiguity warning removed. State Street look-through uses the fund monthly report sector weights provided Dec 27, 2026 (unsecured bank 62.36%).
4. **`"Investment income"` lines in cash flow table:** investment principal/trade rows are excluded; confirm with Christian whether interest/dividend `"Investment income"` rows stay in the cash flow table.

### 9. Required Report-Back Format (Build Brief Section 10 Delivery Checklist)
End your work with a structured report containing **all** of the following:
1. **Pulled Commit Hash** (`git rev-parse HEAD`) and local branch/integration summary.
2. **Changed Files** (`git diff --stat` in the local app — confirming existing Performance page, CP Tie-Out Bridge, and local upgrades are untouched).
3. **Before & After SHA-256 Hash Verification Output** for all 6 template/mockup files (must match the manifest byte-for-byte).
4. **`validate_payload()` Output** returning `[]` on the real wired payload AND on `sample_executive_dashboard.json` and `sample_executive_generic_keys.json`.
5. **Unit Test Results** across `executive_dashboard/tests/` (all tests passing) + `window.__drill.check()` (zero failures where applicable) + confirmation of zero console/page errors and zero external network requests.
6. **Side-by-Side Screenshots** of the live rendered Executive Dashboard (desktop + Print Ready light mode; Combined, 4ZT2, 4ZTI; Preliminary & Locked states; Yield Today/MTD/YTD; Industry Breakdown + Exposure tabs) compared against `mockups/exec_dashboard_mockup.html`.
7. **Adapter / Wiring Summary & Open-Items Status** (confirming snapshot `T2_`/`TI_`, PM export, WIRP, `app/ui_trading.py` Breakeven adapter, 2027 `$400mm` daily budget curve, noon-lock schedule, and the 4 non-blocking open items).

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
