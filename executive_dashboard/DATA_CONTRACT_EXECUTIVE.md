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
| `compliance_rules` | Required | object | `daily_master_total_cash_usd`, `tier1_cap_usd` (= `3% * daily_master_total_cash_usd - $10M`), `tier2_per_issuer_usd` ($25M), `tier2_max_maturity_months` (3), `tier2_portfolio_cap_pct` (3.0, `PLACEHOLDER`, note referencing Dec 22 5%), `direct_bank_limits` (`{status: "awaiting_source", message: "Waiting for direct bank limits file"}`) |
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
