# DATA CONTRACT — Executive Dashboard (`executive_dashboard/v1`)

Additive contract for `executive_dashboard/executive_dashboard_template.html`
(placeholders: `/*__EXEC_DASHBOARD_JSON__*/null` and `<!--__CASHFLOW_TABLE_FRAGMENT__-->`).
Follows `FORECAST_DASHBOARD_BUILD_BRIEF.md` Golden Rules:
- Synthetic data only in public repo.
- Dynamic keys: waterfall renders whatever `flow_keys` / `flows` arrive in the payload (never hard-coded).
- Signs never flipped by the template: inflows positive, outflows negative, balances positive.
- Entity normalization: `4ZT1` accepted on ingest, displayed as `4ZTI`; never emit `"Domestic"`.

## Top-Level Fields

| Field | Required | Type | Description / Fallback |
|---|---|---|---|
| `schema` | Required | string | Must equal `"executive_dashboard/v1"` |
| `meta` | Required | object | `title`, `subtitle`, `as_of`, `synthetic`, `entity_labels`, `account_labels`, `scopes`, `benchmarks` (`["SOFR−5bps", "DCPF3M", "DTB3", "4ZTI Sleeve Blend"]`), `default_benchmark`, `nav_drift_flag_bps` (10.0) |
| `compliance_rules` | Required | object | `daily_master_total_cash_usd`, `tier1_cap_usd` (= `3% * daily_master_total_cash_usd - $10M`), `tier2_per_issuer_usd` ($25M), `tier2_max_maturity_months` (3), `tier2_portfolio_cap_pct` (5.0, confirmed by Christian Dec 27, 2026; `tier2_portfolio_cap_status` text; read from `config/executive_config.json` → `compliance`), `direct_bank_limits` (`{status: "awaiting_source", message: "Waiting for direct bank limits file"}`) |
| `scopes` | Required | object | Keyed by `"combined"`, `"onshore"`, `"offshore"` |
| `market_policy` | Optional | object | Full `market_policy/v1` payload (drives landing strip + Market & Policy tab; degrades cleanly if omitted) |
| `bank_exposure` | Optional | object | Full `bank_exposure/v1` payload (drives 4 exposure tabs + exceptions + bank exposure KPI; degrades cleanly if omitted) |
| `cashflow_table` | Optional | object | Full `cashflow_table.v1` payload (embedded inline full-width below waterfall + limit bars row via `render_cashflow_table_fragment(payload)`) |

## Scope Object (`scopes[scope]`)
- `kpis`: `total_portfolio_usd`, `book_yield_pct`, `benchmarks` (map of benchmark name -> `{rate_pct, spread_bps}`), `wam_days`, `wal_days`, `bank_exposure_usd`, `bank_exposure_pct`, `compliance_status` (`PASS|WARN|BREACH`), `exception_count`
- `exceptions`: list of `{severity, category, title, detail, account}` (breaches, within 20% of cap, unclassified issuers, stale fund holdings)
- `maturity_ladder`: `{buckets: [{label, cp_usd, mmf_usd, lvnav_usd, total_usd, count}], total_maturing_7d_usd, total_maturing_30d_usd}`
- `blotter`: `{as_of, executed_count, planned_count, executed_usd, planned_usd, trades[]}`
- `waterfall`: `{unit, opening_cash, after_actuals_cash, inflows, outflows, projected_ending_cash, flow_keys[], flows[{key, label, amount, stage}]}` — validated identity: `opening_cash + sum(flows) == projected_ending_cash` (tol 0.05)
- `limit_utilization`: list of `{issuer, tier, exposure_usd, cap_usd, utilization_pct, status, account}` (amber >= 80%, red >= 100%)
- `lvnav_stability`: list of `{fund_name, account, balance_usd, mtm_nav, par_nav: 1.0, drift_bps, flagged}` (`flagged` true when `|drift_bps| >= 10`)
- `rate_sensitivity_100bp`: `{portfolio_impact_25bp_usd, portfolio_impact_50bp_usd, portfolio_impact_100bp_usd, cp_opportunity_cost_100bp_usd, lvnav_nav_impact_100bp_usd, by_bucket[]}`


## Business-Day Noon Lock Metadata (`meta`, additive optional fields)

| Field | Required | Type | Description |
|---|---|---|---|
| `meta.last_updated` | Optional | string (ISO-8601 w/ tz) | Snapshot generation timestamp with explicit timezone offset (e.g. `2026-12-28T12:05:00-05:00`). Validated by `validate_payload()` when present. |
| `meta.today_status` | Optional | `"preliminary" \| "locked"` | `"preliminary"` before configured `lock_time`, on weekends, or on configured holidays; `"locked"` at/after `lock_time` on business days. |
| `meta.lock_time` | Optional | string (`HH:MM`) | Configured 24-hour business-day lock cutoff (default `"12:05"`, timezone configurable in `config/executive_config.json`, default `"America/New_York"`). |


## Approved Landing Page Contract Additions (Dec 27, 2026)

- **Removed (deprecated & rejected by `validate_payload()`):** `scopes[scope].blotter.planned_count` and `scopes[scope].blotter.planned_usd` ("Executed vs Plan" and "Volume vs target" are removed — there is no daily trade plan).
- **`scopes[scope].kpis.yield_windows`** *(optional object)*: `today`, `mtd`, `ytd` entries, each with annualized balance-weighted blended `yield_pct` (covering sweep, Gov MMFs, LVNAVs & CP) and `period_label` (`"Today · annualized"`, `"MTD (Dec 1–27) · annualized"`, `"YTD 2026 · annualized"`).
- **`scopes[scope].blotter.pending_count`** *(optional int)* and **`scopes[scope].blotter.income_today_vs_budget`** *(optional object)*: `actual_usd`, `budget_usd`, `variance_usd`, `pct_of_budget`, `annualized_yield_pct`, `mtd_actual_usd`, `mtd_budget_usd`, `mtd_pct_of_budget`, `annual_budget_usd` (~400,000,000), `budget_basis` (`"rate_curve_x_projected_avg_balance"`), `coverage` (`"all_in_sweep_gov_mmf_lvnav_cp"`). Combined = exact sum of Onshore 4ZT2 + Offshore 4ZTI.
- **`scopes[scope].maturity_ladder`** *(extended)*: `max_maturity_date` (`YYYY-MM-DD`), `max_maturity_days`, `bucketing_mode` (`"weekly"` when max ≤ ~13 weeks, else `"weekly_then_monthly"` for W1–W8 weekly then monthly through max maturity; no 6-month fixed horizon; Tier 2 ≤ 90 days), `subtitle`.
- **`scopes[scope].industry_breakdown`** *(optional object)*: `rows` of `{group, exposure_usd, pct_of_portfolio}` sorted descending by `exposure_usd`, `total_usd` tying 100% to `total_portfolio_usd`, and `direct_bank_tie_note` reconciling Direct Banks vs LVNAV look-through.

## Confirmed Compliance Answers (Dec 27, 2026)

- **Tier 2 CP portfolio cap = 5% of total portfolio** (confirmed by Christian; replaces the former 3% placeholder). Tier 2 per-issuer cap stays $25M and max maturity stays 3 months. The Tier 1 rule is unchanged: 3% of Daily Master total cash minus the $10mm buffer.
  - `executive_dashboard/config/executive_config.json` → `compliance.tier2_portfolio_cap_pct = 5.0` (percent points). `build_executive_payload()` now reads the compliance rules from this config.
  - `bank_exposure/config/limits.json` → `tier2.combined_cap_pct = 0.05` (fraction), `combined_cap_placeholder = false`.
  - Payload: `compliance_rules.tier2_portfolio_cap_pct = 5.0` with `tier2_portfolio_cap_status`; the former `tier2_portfolio_cap_label` / `tier2_portfolio_cap_note` placeholder fields are no longer emitted. `bank_exposure.compliance.scopes[*].tier2_combined` has `limit_pct = 5.0`, `placeholder = false`, `placeholder_label = null`.
- **SSB DIR = State Street USD Liquidity LVNAV Fund (IE00BBT33N09)** (confirmed). `ssb_dir_treatment = "fund"`; the `ssb_dir_ambiguity` warning is no longer emitted. `"bank_deposit"` / `"direct_deposit"` remain in code only as an override.
- **State Street look-through** now uses the sector weights from the fund's monthly report provided Dec 27, 2026 (public fund data): unsecured bank **62.36%** = TD 19.42 + CD 18.30 + 75% × CP 30.50 + 50% × Corporate and Bank Notes 3.53; repo 7.40% reported separately; ABCP + collateralised CP 13.94% excluded. Previous estimate (30-Nov-2026): 65.0935%. Source and as-of label are data-driven via `bank_exposure/sector_manual_input.json` (`use_manual_input: true`).

## Per-Bank 'Bank Exposure Allocation' Limits (open item #2 RESOLVED, Dec 27, 2026)

Christian confirmed the per-bank limits come from his Excel workbook on his work computer (OneDrive). **The workbook stays local and must NEVER be committed** (`.xlsx` / `.xlsm` are git-ignored).

- **Location (relative to OneDrive):** `Documents - GCM/Month End/Cash and CP Forecast/Cash_Forecast_Manager/inputs/Bank Allocation for dashboard/`
- **File:** latest `Bank Allocation for Dashboard - <Mon YYYY>.xlsx` (the month rolls over). The reader picks the file with the newest month/year in its name (then newest modification time); an explicit path overrides the folder.
- **Layout (defaults, all configurable in `bank_exposure/config/limits.json` → `direct_bank_limits`):** sheet `Bank Allocations`; A1 title, A2 `Bank Exposure Allocation`; A3 `As of`, **B3 = as-of date/month**; **C5 = units label** (`$Millions`); header row 6: A `Country`, B `Bloomberg Bank Name`, C `Total`, D `Comments`; data from row 7 until the first fully blank row.
- **As-of check:** B3 is surfaced in `compliance.direct_bank_limits.as_of` and in the footnote. If the B3 month differs from the month in the filename (the Dec 2026 file showed `December 2024` in B3), `as_of_mismatch = true`, a warning is added, and an exceptions entry `Bank allocation 'As of' differs from filename month` is raised.
- **Reader:** `bank_exposure/adapters/bank_limits_excel.py` (openpyxl, `read_only=True`, `data_only=True`). Configure `direct_bank_limits_source` (explicit file) or `direct_bank_limits_folder` (local folder) in `limits.json`. `direct_bank_limits_override` on `build_executive_payload()` still works.
- **Name matching:** normalized exact match (uppercase, punctuation removed, `&` → `AND`) between `Bloomberg Bank Name` and the exposure parent (PM export `FullPCname` / Issuer rolled up to parent), then the alias map `bank_exposure/config/bank_limit_aliases.json` (names only, no limits).
- **Zero limits:** a limit of 0 is a hard limit — any exposure to that bank is a BREACH; the row's comment (e.g. `Allocation reduced to 0`) is carried into the payload.
- **Basis — OPEN QUESTION for Christian:** `bank_limit_basis` = `"direct"` (default: CDs + time deposits + bank CP held directly) or `"direct_plus_lookthrough"` (adds BlackRock line-level LVNAV look-through; State Street / JPM publish sector data only, so their look-through cannot be allocated to banks). Default `"direct"` **needs Christian's confirmation**.
- **Thresholds:** `direct_bank_limits.warn_utilization` 0.90, `breach_utilization` 1.00.

### Payload fields (additive, optional)
- `bank_exposure.compliance.direct_bank_limits` (summary): `status` (`loaded` | `awaiting_source` | `source_missing` | `unreadable`), `message`, `source_file`, `sheet_name`, `as_of`, `as_of_month`, `filename_month`, `as_of_mismatch`, `units_label`, `unit`, `basis`, `basis_label`, `basis_status`, `warn_utilization`, `breach_utilization`, `row_count`, `warnings[]`, `footnote`.
- `bank_exposure.compliance.scopes[scope].direct_bank_limits[]`: `name`, `amount` (exposure on the chosen basis, firm-wide), `direct`, `lookthrough`, `limit`, `headroom`, `utilization` (ratio; null when limit is 0), `utilization_pct`, `status` (`PASS` | `WARN` | `BREACH` | `NO_ALLOCATION` | `PENDING` when no file), `comment`, `country`, `limit_bank_name`, `match_method` (`normalized_exact` | `alias`), `zero_limit`, `note`, `accounts`, `basis`.
- `bank_exposure.compliance.scopes[scope].bank_limit_rows_without_exposure[]`: limit rows with no current exposure (information only).
- `bank_exposure.compliance.bank_limit_exceptions[]`: `scope`, `severity`, `category` (`bank_limit_breach` | `bank_limit_near` | `no_allocation` | `bank_limits_as_of_mismatch`), `title`, `detail`, `bank`, `accounts`. The executive builder appends the entries for each scope to `scopes[scope].exceptions`.
- `executive_dashboard.compliance_rules.direct_bank_limits`: the summary above when the bank payload has a loaded file (unless `direct_bank_limits_override` is passed).
- Bank exposure per bank is firm-wide (combined), as for the Tier 1 / Tier 2 issuer checks; a scope view lists the banks held in that account.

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


## Additive Data-Driven Panel Fields (A3 — `executive_dashboard/v1`)

All fields below are **optional** and **additive** (schema remains `"executive_dashboard/v1"`). Every field is type-checked by `validate_payload()` when present. When a field is omitted or `null`, the template renders `"—"` with `"awaiting source"` (never falling back to hardcoded constants and never inventing or flipping signs).

### Nullable Awaiting-Source Fields (G5)

| Field | Nullable? | Description |
|---|---|---|
| `scopes[s].kpis.benchmarks[name].rate_pct` / `spread_bps` (+ optional `status`) | Yes (`null`) | Benchmark rate and spread may be `null` (with optional `status: "awaiting_source"`) when benchmark feed is unavailable. |
| `scopes[s].kpis.wal_days` | Yes (`null`) | Portfolio WAL may be `null` when WAL is not yet supplied; template renders `"—"`. |
| `scopes[s].blotter.income_today_vs_budget.budget_usd` / `annual_budget_usd` / `variance_usd` / `pct_of_budget` | Yes (`null`) | Budget fields may be `null` before annual budget curve is loaded; template renders `"Budget: awaiting source"` with no variance or %. |

### Optional Additive Fields (G7)

| Panel | Field | Type | Fallback when omitted |
|---|---|---|---|
| P2 | `scopes[s].kpis.yield_windows[today|mtd|ytd].benchmarks[name]` | `{rate_pct: number|null, spread_bps: number|null, status?: string}` | Falls back to `scopes[s].kpis.benchmarks[name]`; never invents per-window rates. |
| P3 | `scopes[s].kpis.composition` | `Array<{label: string, usd: number}>` | Falls back to onshore/offshore split sub-line (for combined) or `"—"`. |
| P5 | `scopes[s].kpis.wam_breakdown` | `Array<{label: string, wam_days: number|null}>` | Renders `"—"` (awaiting source). |
| P9 | `scopes[s].maturity_ladder.buckets[].tier1_cp_usd`, `tier2_cp_usd`, `avg_yield_pct` | `number | null` | If absent, renders single CP series (no guessed tier split) and omits avg yield tooltip line. |
| P12 | `scopes[s].waterfall.horizon_label` | `string | null` | Omits parenthetical horizon suffix in waterfall title. |
| P17 | `bank_exposure.funds[].holdings_as_of_date` | `string (YYYY-MM-DD) | null` | Displays `holdings_as_of` text; ISO date enables deterministic staleness checks even when `holdings_as_of` is descriptive text. |
| P18 | `scopes[s].lvnav_stability[].history` | `Array<{date: string, mtm_nav: number}>` | Plots the latest single point per fund only. |
| P19 | `scopes[s].rate_sensitivity_100bp.by_bucket[].impact_minus_100bp_usd` | `number | null` | Renders `+100 bps Shock` bar series only; never flips signs in JavaScript. |
