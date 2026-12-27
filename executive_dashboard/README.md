# Executive Dashboard Module (`executive_dashboard/`)

Offline, self-contained Apache ECharts 5.6.0 Executive Dashboard landing page and Streamlit page wrapper for Merck Treasury.

## Highlights
- **Dark navy default + Print Ready light mode** (screen stays dark; Print Ready & browser print/PDF are always light).
- **Zero external network calls** (ECharts 5.6.0 bundled inline).
- **Full integration** with sibling modules:
  - `market_policy/v1` (thin Market & Policy strip + dedicated Market & Policy tab)
  - `bank_exposure/v1` (four exposure tabs + exceptions + compliance badge)
  - `cashflow_table.v1` (embedded full-width below the waterfall + limit bars row via `render_cashflow_table_fragment(payload)`, following host `light` class)
- **Built-in reconciliation check**: `window.__exec.check()` validates waterfall identities, Tier 1 cap formula, and absence of forbidden "Domestic" wording.

## Quick Start
```bash
python3 executive_dashboard/make_sample.py
python3 -m unittest discover -s executive_dashboard/tests -v
streamlit run executive_dashboard/page_executive_dashboard.py
```


## Business-Day Noon Lock (`noon_lock.py`)

Configured in `config/executive_config.json` under `noon_lock`:
- `lock_time`: `"12:05"` (24-hour `HH:MM`)
- `timezone`: `"America/New_York"` (configurable IANA zone)
- `business_days`: `["Mon", "Tue", "Wed", "Thu", "Fri"]`
- `holidays_path`: optional path to a JSON list or CSV/text file of `YYYY-MM-DD` holiday dates

Run locally (synthetic/local snapshot only; never commit real snapshots):
```bash
python -m executive_dashboard.noon_lock --snapshot-dir /path/to/local/snapshots
```

### Scheduling Examples (12:05 Local Time, Mon–Fri)
- **Windows Task Scheduler:** Trigger Weekly (Mon–Fri) at `12:05`, Action `python.exe -m executive_dashboard.noon_lock --snapshot-dir C:\Treasury\Snapshots`
- **Linux/macOS cron:** `5 12 * * 1-5 cd /path/to/repo && python3 -m executive_dashboard.noon_lock --snapshot-dir /var/treasury/snapshots`
- **Databricks Job:** Quartz cron `0 5 12 ? * MON-FRI` in timezone `America/New_York`, running the internal wrapper that calls `run_noon_lock_refresh(payload_builder=..., snapshot_dir=...)`
