# Bank & Counterparty Exposure (additive module)

Direct + indirect **bank exposure** for the Treasury Performance dashboard, plus **Industry**,
**Concentration** and **Ratings** views and **compliance limit** checks. Everything lives in this
folder. The existing `perf_dashboard_template.html`, `page_treasury_perf.py` and `perf_engine.py`
are **not modified**, so pulling this module cannot conflict with local edits to those files.

The public repo contains **synthetic** Merck-side inputs only (`sample_inputs/`). Public fund
holdings data (BlackRock daily holdings, State Street / JPM sector breakdowns) is public and is
included as reference.

## Layers

```
bank_exposure/
  ingest/                     # Layer 1 - inputs
    blackrock.py              #   BlackRock ICS USD Liquidity: daily line-level holdings CSV
    ssga.py                   #   State Street USD Liquidity LVNAV: sector allocation on fund page
    jpm.py                    #   JPM USD Liquidity LVNAV: sector breakdown on .md fund page
    sectors.py                #   sector breakdown -> bank % estimate (shared by SSGA / JPM)
    portfolio_manager.py      #   Bloomberg Portfolio Manager export (Industry Group/Subgroup, FullPCname, ratings)
    blotter_funds.py          #   blotter fund balances + CP trades; account + fund-label mapping
    common.py                 #   parsing helpers
  classify/                   # Layer 2 - classification
    classifier.py             #   Bloomberg Industry Group -> Subgroup -> cp_issuer_map override/fallback
    bbg_industry_rules.csv    #   editable BICS rules (bank / non_bank / fund / abcp + display bucket)
    cp_issuer_map.csv         #   editable ticker / parent map (SYNTHETIC sample; real map stays local)
    issuer_overrides.csv      #   fund look-through: agencies / supras / sovereign-backed -> non-bank
  calc/                       # Layer 3 - calculations
    common.py                 #   prepare_holdings(): normalize + classify inputs
    bank_exposure.py          #   direct + indirect bank exposure, top bank names, footnotes
    industry.py               #   industry buckets, direct and with LVNAV look-through
    concentration.py          #   top 10 parents by MV, direct and + BlackRock look-through
    ratings.py                #   Moody's / S&P short-term distribution, Tier 1 / Tier 2
    compliance.py             #   limits loader + PASS / WARN / BREACH evaluation
  config/limits.json          #   compliance limits (editable)
  fund_lookthrough.py         # monthly batch CLI -> data/fund_bank_pct.json
  build_payload.py            # daily payload builder + validate_payload()
  bank_exposure_template.html # offline dark-mode ECharts (inline) template, placeholder /*__BANK_EXPOSURE_JSON__*/null
  page_bank_exposure.py       # Streamlit helper render_bank_exposure_section(payload)
  make_sample.py              # regenerates sample_bank_exposure.json from sample_inputs/
  sample_bank_exposure.json   # synthetic sample payload (with real public fund percentages)
  sample_inputs/              # synthetic PM export, blotter fund balances, blotter CP trades
  fund_map.json               # blotter fund label -> fund id, ssb_dir_treatment
  sector_assumptions.json     # bank-share assumptions for sector-estimate funds
  sector_manual_input.json    # manual fallback sector breakdowns
  data/fund_bank_pct.json     # stored look-through results (public data)
  data/reference/             # public BlackRock holdings CSV (fallback)
  data/inbox/                 # drop hand-downloaded files here
  WORK_AGENT_HANDOFF.md       # ready-to-paste instructions for the Merck work agent
```

## Accounts

Onshore = `4ZT2`; Offshore = `4ZTI` (letter I). The blotter sometimes prints the offshore account
as `4ZT1`; both are accepted. Display labels come from `meta.entity_labels`
(default `Onshore (4ZT2)` / `Offshore (4ZTI)`).

## Monthly refresh (fund look-through)

```bash
python -m bank_exposure.fund_lookthrough --out bank_exposure/data/fund_bank_pct.json
```

Options: `--offline` (no network: inbox / previous / manual files), `--only blackrock_ics_usd ...`.

| Fund | Source | Method |
|---|---|---|
| BlackRock ICS US Dollar Liquidity Fund | daily holdings CSV | `line_level` |
| State Street USD Liquidity LVNAV Fund (IE00BBT33N09) | sector allocation on fund page | `sector_estimate` |
| JPMorgan Liquidity Funds USD Liquidity LVNAV | sector breakdown on `.md` fund page | `sector_estimate` |

BlackRock line classification: CDs + time deposits = bank; Financial Company CP = bank unless the
issuer is listed in `classify/issuer_overrides.csv` (agencies, development banks, supranationals,
sovereign-backed, Toyota = corporate); Government Agency / Treasury repo = `bank_repo` (separate,
excluded from unsecured); ABCP separate; other CP / notes / Treasury = non-bank.

Sector estimates: CDs + time deposits are bank; the bank share of CP is an editable assumption
(`sector_assumptions.json`, default 75%); repo is reported separately (JPM repo is partly with
FICC, which is not a bank).

Network failures never crash the job: the previous stored value for that fund is kept and marked
`stale: true`. With no previous value, the bundled public BlackRock reference CSV or
`sector_manual_input.json` is used and marked stale.

**Trigger:** schedule Windows Task Scheduler on the Merck machine to run
`python -m bank_exposure.fund_lookthrough` on the 1st business day of each month (the BlackRock
file is daily, so weekly is also fine), and/or use the **Refresh fund look-through** button
(`render_bank_exposure_section(..., show_refresh_button=True)`). The Merck network/proxy may need
`blackrock.com`, `ssga.com` and `am.jpmorgan.com` allowlisted. Manual fallback: download the file
in a browser and drop it into `bank_exposure/data/inbox/` (BlackRock CSV with `blackrock` in the
name, saved State Street page with `ssga`/`state` in the name, saved JPM page with `jpm` in the
name), then run the job (it prefers inbox files).

**SSB DIR (confirmed Dec 27, 2026):** Christian confirmed that the offshore 4ZTI blotter line `SSB DIR`
is the State Street USD Liquidity LVNAV Fund (IE00BBT33N09). `fund_map.json` → `ssb_dir_treatment`:
`"fund"` (confirmed default; looked through as a fund; no ambiguity warning is emitted).
`"bank_deposit"` (alias `"direct_deposit"`; 100% direct unsecured exposure to State Street Bank) is
kept in code only as an override.

**State Street sector weights (monthly report provided Dec 27, 2026):** `sector_manual_input.json` →
`state_street_usd_lvnav` holds the sector weights from the fund's monthly report (net assets
26,259,144,984; WAM 45.22 days; WAL 75.89 days) with `"use_manual_input": true`, so the look-through
job uses these weights instead of fetching the fund page. `holdings_as_of` is the label
`"latest monthly report (provided Dec 27, 2026)"` (the report month was not shown) and flows into the
as-of footnote unchanged. Unsecured bank % = Time Deposits + Certificates of Deposit
+ 75% × Commercial Paper + 50% × Corporate and Bank Notes (bank-share assumptions in
`sector_assumptions.json`); repo is reported separately; ABCP, collateralised CP, agency/government
and cash are excluded.

## Daily dashboard

```python
from bank_exposure.build_payload import build_bank_exposure_payload, validate_payload
from bank_exposure.page_bank_exposure import render_bank_exposure_section

payload = build_bank_exposure_payload(
    fund_balances=fund_rows,          # [{"account": "4ZTI", "fund": "SSB DIR", "balance": <dollars>}, ...]
    portfolio_manager=pm_df,         # Bloomberg PM export (preferred: Industry Group, FullPCname, ratings)
    # or cp_trades=cp_rows,          # blotter CP trades: account, ticker, amount (dollars)
    as_of="YYYY-MM-DD",
    daily_master=daily_master_path,  # optional: Row 3 'Issuer Cap ($10mm Buffer)'
)
assert validate_payload(payload) == []
render_bank_exposure_section(payload)   # e.g. a new section or tab on Performance Analytics
```

Direct classification order: `cp_issuer_map.csv` rows with `is_override = Y` → Bloomberg Industry
Subgroup → Industry Group (`classify/bbg_industry_rules.csv`) → `cp_issuer_map.csv` fallback when
Industry Group is blank → `unmapped` (listed in the payload, excluded from bank exposure). Each
name carries its source: `BBG`, `override` or `unmapped`.

Views (tabs in the template):

| Tab | Payload key | Content |
|---|---|---|
| Bank Exposure | `bank_exposure` | KPIs, funds stacked by unsecured bank / repo / ABCP / non-bank, top 15 bank names (direct + BlackRock look-through), classification table, footnotes with per-fund as-of + method badges |
| Industry | `industry.direct` / `industry.lookthrough` | Industry buckets, % of portfolio; look-through toggle |
| Concentration | `concentration.direct` / `concentration.lookthrough`, `compliance` | Top 10 parents (FullPCname), 3% Tier 1 reference line, compliance table |
| Ratings | `ratings`, `compliance` | Moody's / S&P distributions, Tier split, Tier 2 combined vs limit, compliance table |

## Compliance limits (`config/limits.json`)

Applied to **direct holdings only**, rolled up to parent (`FullPCname`). LVNAV look-through is not tested.

| Rule | Setting | Status |
|---|---|---|
| Tier 1 CP (A-1/P-1) daily per-issuer cap | `tier1.issuer_cap_pct = 0.03` × total portfolio − `tier1.buffer_usd = 10,000,000` (buffer included). If a Daily Master workbook is passed, its Row 3 `Issuer Cap ($10mm Buffer)` is used (same approach as the CP maturity ladder engine). | active |
| Tier 2 CP (A-2/P-2) per issuer | `tier2.issuer_cap_usd = 25,000,000` | active |
| Tier 2 max maturity | `tier2.max_maturity_months = 3` (`max_days_remaining = 92`): flags days remaining > 92 or tenor from last trade to maturity > 92 | active |
| Tier 2 combined | `tier2.combined_cap_pct = 0.05` of total portfolio | active, confirmed by Christian Dec 27, 2026 (`combined_cap_placeholder: false`, no PLACEHOLDER tag) |
| Per-bank Bank Exposure Allocation limits | `direct_bank_limits_source` / `direct_bank_limits_folder` (null in repo) + `direct_bank_limits` layout block | resolved Dec 27, 2026 — read locally from Christian's workbook (never committed); basis `direct` pending confirmation; see section below |

Status: `BREACH` if exposure > limit; `WARN` if utilization ≥ `warn_utilization` (0.90); else `PASS`.
The caps are firm-wide (total portfolio), so parent exposure is the combined onshore + offshore amount.

Tier derivation: Tier 1 = A-1/P-1 or better by both Moody's and S&P; Tier 2 = rated by both, not
Tier 1, and at least A-2/P-2; Below Tier 2 = A-3/P-3; otherwise Unrated / incomplete.

## Sample

```bash
python -m bank_exposure.make_sample
streamlit run bank_exposure/page_bank_exposure.py
```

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
