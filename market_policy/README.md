# Market & Policy Module (`market_policy/`)

Daily Fed policy odds (Bloomberg WIRP CSV/Excel + optional CME FedWatch EOD API) paired with Bloomberg Portfolio Manager rate sensitivity and a pluggable Breakeven Analysis adapter.

## Key Components
- `ingest/wirp.py`: Reads daily Bloomberg WIRP CSV/Excel exports via configurable `config/wirp_columns.json`.
- `ingest/cme_fedwatch.py`: Optional CME FedWatch End-of-Day API adapter (~$25/mo, OAuth2). **Disabled by default** in `config/cme_fedwatch_config.json`.
- `ingest/pm_holdings.py`: Reads Bloomberg PM exports (`Name`, `FullPCname`, `Maturity (Days From Today)`, `MV(N)`, `Ask Yield Value`). Normalizes `4ZT1 -> 4ZTI` and never emits `Domestic`.
- `calc/rate_sensitivity.py`: Computes `-MV * (days/360) * Δy` for `-25/+25/+50/+100 bp`, rolls up by `FullPCname`, extracts top 3 rate-sensitive names, and estimates LVNAV WAM NAV drift. Explicitly notes that CP mark-to-market impacts under hikes are an **opportunity cost** when held to maturity.
- `calc/breakeven.py`: Defines `BreakevenAdapter` + `breakeven_rate(holding, scenario)` with a reference Act/360 implementation. In production, the work agent registers Christian's existing Breakeven Analysis engine from `app/ui_trading.py` via `register_breakeven_adapter()`.
- `build_payload.py`: Builds and validates `market_policy/v1` payloads and renders `market_policy_template.html`.

## Quick Start
```bash
python3 -m market_policy.build_payload
```
