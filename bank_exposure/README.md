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
| Direct bank CP limits per bank | `direct_bank_limits_source = null` | pending — UI shows "Waiting for direct bank limits file from Christian" in place of the per-bank checks; no bank-specific limits are hardcoded |

Status: `BREACH` if exposure > limit; `WARN` if utilization ≥ `warn_utilization` (0.90); else `PASS`.
The caps are firm-wide (total portfolio), so parent exposure is the combined onshore + offshore amount.

Tier derivation: Tier 1 = A-1/P-1 or better by both Moody's and S&P; Tier 2 = rated by both, not
Tier 1, and at least A-2/P-2; Below Tier 2 = A-3/P-3; otherwise Unrated / incomplete.

## Sample

```bash
python -m bank_exposure.make_sample
streamlit run bank_exposure/page_bank_exposure.py
```
