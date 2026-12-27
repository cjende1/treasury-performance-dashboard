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
