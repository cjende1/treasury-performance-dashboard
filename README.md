# Treasury Performance Dashboard

An offline, dark-mode, fully interactive **Treasury — 2026 Performance Desk** built with
**Python + Apache ECharts 5.6.0 bundled inline** (zero CDN / network requests) and a drop-in
**Streamlit** page. Performance is measured with a Clearwater-style methodology and compared
against the benchmark **SOFR − 5 bps** (NY Fed SOFR).

The dashboard is a **pure view**: it renders one JSON payload (see [`DATA_CONTRACT.md`](DATA_CONTRACT.md)).
You can keep your own data loaders and Python calculation engine and simply map their output
to that contract — the included `perf_engine.py` is only an optional reference implementation.

## Features

- Portfolio-view pills: **Combined**, **Onshore (4ZT2)**, **Offshore (4ZT1)**, **All CP**, **4ZT2 MMF**, **4ZT1 LVNAV** — clicking re-slices the whole desk instantly.
- KPI strip: annualized TWR vs benchmark, excess spread (bps), dollar alpha, weighted book yield (Act/360), average daily balance, earned income, WAM.
- Main chart toggles: **Book Yield vs Bench** (with shaded spread band), **Cumulative TWR**, **Cumulative $ Alpha** — synced crosshair hover shows portfolio, benchmark, SOFR, spread, daily $ alpha and book value.
- Daily book value & sleeve allocation (stacked area).
- Monthly spread heatmap (slice × month) with hover details; click a row to switch view.
- CP execution analytics by **tenor**, **dealer**, **issuer** (purchase volume bars + spread line).
- Monthly performance attribution table with quarterly and full-year subtotals.
- Header title, subtitle and benchmark label are configurable from `meta` in the JSON.

## Files

| File | Purpose |
|---|---|
| `perf_dashboard_template.html` | Self-contained offline dashboard (ECharts inline). Contains the placeholder `/*__PERF_DATA_JSON__*/null`. |
| `page_treasury_perf.py` | Drop-in Streamlit page: `render_treasury_performance_page(data_dict=None)`. |
| `perf_engine.py` | **Optional** reference Clearwater-style engine + SOFR − 5 bps loader that writes the contract JSON. |
| `sample_data.json` | Synthetic 2026 sample payload (issuer and dealer names anonymized). |
| `DATA_CONTRACT.md` | Exact JSON schema, units, and a Python adapter skeleton. |
| `.gitignore` | Ignores caches, OS files and Excel blotters. |

## Quick start

```bash
pip install streamlit
streamlit run page_treasury_perf.py
```

With no data passed in, the page shows the synthetic `sample_data.json`.

## Plug into an existing Streamlit app

```python
from page_treasury_perf import render_treasury_performance_page

# your_payload: dict produced by YOUR calculation engine, mapped to DATA_CONTRACT.md
render_treasury_performance_page(your_payload)
```

Or render without Streamlit by injecting the JSON into the template (see §10 of `DATA_CONTRACT.md`).

## Optional reference engine

```bash
python perf_engine.py --blotters ./blotters --sofr ./sofr_rates.csv --out ./perf_data.json
```

Expects monthly workbooks named `Trading Blotter (MM.YYYY ...).xlsx` with one sheet per business day
named `MMDD`, MMF/LVNAV balances in `K11:N19` and CP trades in `D27:K66`, plus a SOFR CSV with columns
`date,sofr_pct,sofr_minus_5_pct,published_date,is_carried_forward`. Skip this entirely if you already
have your own engine.

## Ready-to-Paste Prompt for Your Local AI Agent

```text
Please add the Treasury Performance Dashboard from this repository to our existing Streamlit app.

Rules:
1. Keep our existing shared-drive folder loaders and our existing Python calculation logic exactly
   as they are. Do NOT replace them with perf_engine.py (that file is only an optional reference).
2. Use perf_dashboard_template.html (offline dark-mode Apache ECharts) and page_treasury_perf.py
   as the visual layer.
3. Write a small adapter (see the skeleton in DATA_CONTRACT.md, section 9) that converts the output
   of OUR engine into the JSON payload described in DATA_CONTRACT.md: meta, metadata, dates,
   sofr_daily_pct, bench_daily_pct, summary, daily, monthly, quarterly, cp_analytics. Watch the units:
   summary/monthly/quarterly yields are decimals (0.0441), daily and benchmark series are percent
   (4.41), spreads are basis points, dollar amounts are dollars, daily.*.bv_m is in millions.
4. Benchmark is SOFR minus 5 bps, carried across weekends and holidays. Use our own SOFR source if we
   already have one.
5. Validate with validate_payload(payload) from page_treasury_perf.py (it must return an empty list),
   then call render_treasury_performance_page(payload) from the new page in our app.
6. Set the header locally via payload["meta"]["title"], ["subtitle"] and ["benchmark_label"].
7. Keep everything offline: do not add CDN links or network calls to the dashboard.
```

## Methodology (sample / reference)

- CP: straight-line discount amortization; book value = amortized cost; held on `Trade_Date <= t < Maturity_Date`.
- CP measured on money-market (book) yield, weighted by book value.
- MMF/LVNAV Act/365 rates converted to Act/360 (`× 360 / 365`), weighted by balance.
- Calendar-day basis: balances and holdings carry across weekends and holidays.
- Daily TWR = daily income / daily book value, geometrically linked for MTD / QTD / YTD.
- Benchmark: NY Fed SOFR − 5 bps (Act/360).

## Data

`sample_data.json` is fully synthetic. No real blotters are included in this repository.

