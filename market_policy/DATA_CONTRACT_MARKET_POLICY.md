# DATA CONTRACT — Market & Policy (`market_policy/v1`)

Additive contract for `market_policy/market_policy_template.html` (placeholder `/*__MARKET_POLICY_JSON__*/null`).
All public samples use synthetic data only.

## Top-Level Fields

| Field | Required | Type | Description / Fallback |
|---|---|---|---|
| `schema` | Required | string | Must equal `"market_policy/v1"` |
| `meta` | Required | object | `title`, `as_of`, `generated_at`, `source` (`"bloomberg_wirp"` | `"cme_fedwatch_api"`), `synthetic`, `entity_labels`, `scopes`, `breakeven_engine`, `cp_opportunity_cost_note` |
| `policy` | Required | object | `current_rate_pct` (float, %), `next_meeting` (meeting object), `meetings` (ordered list of FOMC meetings) |
| `scopes` | Required | object | Keyed by `"combined"`, `"onshore"`, `"offshore"` |
| `strip` | Required | object | Pre-computed compact landing-page strip summary per scope |
| `warnings` | Optional | list | List of `{level, code, text}` (defaults to `[]`) |

## Meeting Object (`policy.meetings[]`)
- `meeting_date` (`"YYYY-MM-DD"`), `days_away` (int), `implied_rate_pct` (float, %), `prob_cut_pct` / `prob_hold_pct` / `prob_hike_pct` (float, 0–100), `implied_change_bps` (float), `num_hikes_cuts` (float).

## Scope Object (`scopes[scope]`)
- `portfolio_mv_usd` (float, USD), `weighted_wam_days` (float), `holding_count` (int)
- `impacts`: `{"-25bp": float, "+25bp": float, "+50bp": float, "+100bp": float}` in USD (`-MV * (days/360) * Δy`)
- `top3_sensitive`: top 3 rate-sensitive CP parent roll-ups (falls back to all parents if no CP in scope)
- `by_parent`: parent roll-ups keyed by `FullPCname` with `mv_usd`, `weighted_days`, `weighted_yield_pct`, `impacts`, `breakeven_overnight_pct`, `cushion_25bp_bps`
- `holdings`: holding-level rows from Bloomberg PM export (`Name`, `FullPCname`, `Maturity (Days From Today)`, `MV(N)`, `Ask Yield Value`)
- `lvnav_nav_drift`: per-LVNAV fund WAM and parallel shock NAV drift (`-(WAM/360) * Δy` in bps and USD)

## Entity Normalization
- Accepts `4ZT1` on ingest and always emits `4ZTI`.
- Never emits `"Domestic"`; onshore account is `4ZT2` / `Onshore (4ZT2)`.
