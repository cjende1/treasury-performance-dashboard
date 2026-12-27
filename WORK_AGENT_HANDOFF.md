# WORK AGENT HANDOFF — Merck Treasury Performance, Exposure, Cash Flow & Executive Dashboard

**CRITICAL VISUAL PRESERVATION RULE — READ FIRST**
1. **Take the approved template files verbatim.**
2. **Verify each template against its listed SHA-256 hash below before installing.**
3. **Make NO visual, CSS, layout, or chart edits.**
4. **ONLY wire data** (build payloads from internal sources, run `validate_payload()`, and inject via the provided page helpers).

> **Provisional Landing Page Note:** `executive_dashboard/executive_dashboard_template.html` visuals are **provisional** while Christian reviews the visual mockup at `mockups/exec_dashboard_mockup.html` (**pending Christian's approval**). Once Christian approves the mockup, its visual shell will replace `executive_dashboard/executive_dashboard_template.html` verbatim while keeping the exact same `/*__EXEC_DASHBOARD_JSON__*/null` and `<!--__CASHFLOW_TABLE_FRAGMENT__-->` payload contract.

---

## SHA-256 Manifest (Verify Before Installing)

| File | Status | SHA-256 |
|---|---|---|
| `perf_dashboard_template.html` | Original (byte-identical to `8cc091e`) | `68a03573bce9c60ebe6c5f9527f2aa5913afaeb158dd983a660c44dbeeabf5e1` |
| `bank_exposure/bank_exposure_template.html` | Approved module template | `4200b0f8f24d5b5b6e7874e1815f37c58e22ae057e12c699beae82dea6d2fa0d` |
| `cashflow_table/cashflow_table_template.html` | Approved module template (latest, investment exclusion + footnotes) | `62532c76d522ef1b9572cad996466df199e61b95fd1f874bd4e8ea58e3f0bccc` |
| `market_policy/market_policy_template.html` | Market & Policy standalone template | `34326f72e41dfc6adbd721cc24cf5c8aef1b4a3e7bea9a9bfb3412e7bdf112be` |
| `executive_dashboard/executive_dashboard_template.html` | Landing page template (**provisional** pending mockup approval) | `e49ed311d9916c348e53d1a25b36314980dac18af07e2b12585ff7bf1fcf9bdc` |
| `mockups/exec_dashboard_mockup.html` | Visual reference mockup (**pending Christian's approval**) | `9c93031f2491e03809121c428a0d38004225545eb35c51b082bbe5e0a0898d35` |

Verification command (PowerShell / Bash):
```bash
sha256sum perf_dashboard_template.html \
  bank_exposure/bank_exposure_template.html \
  cashflow_table/cashflow_table_template.html \
  market_policy/market_policy_template.html \
  executive_dashboard/executive_dashboard_template.html \
  mockups/exec_dashboard_mockup.html
```

---

## OPEN ITEMS FOR THE WORK AGENT (non-blocking)

These items are also mirrored as config comments in `executive_dashboard/config/executive_config.json`, `bank_exposure/config/limits.json`, and `bank_exposure/config/fund_map.json`:

1. **Tier 2 Portfolio Cap (3% PLACEHOLDER):** The Tier 2 combined portfolio cap is currently configured as a **3% PLACEHOLDER**. Christian's December 22 notes stated **5%**. Verify with Christian and update `tier2_portfolio_cap_pct` in `executive_dashboard/config/executive_config.json` and `tier2_combined_cap_pct` in `bank_exposure/config/limits.json`.
2. **Per-Bank Direct CP Limits (empty slot):** The per-bank direct CP limits slot is currently empty and displays `"Waiting for direct bank limits file"`. When Christian provides his source Excel file, wire it into `direct_bank_limits_source` (and pass `direct_bank_limits_override` into `build_executive_payload()`).
3. **SSB DIR Classification:** Confirm with Christian whether `SSB DIR` on the Trading Blotter represents the **State Street USD Liquidity LVNAV fund** or a **State Street Bank direct deposit account**, and set `ssb_dir_treatment` (`"fund"` vs `"direct_deposit"`) accordingly (currently defaults to `"fund"` with a warning).

---

## Data Wiring Guide (Data Only — No Visual Edits)

1. **Breakeven Analysis Engine (`app/ui_trading.py`):**
   Replace the reference Act/360 adapter in `market_policy/calc/breakeven.py` by registering Christian's existing Breakeven Analysis engine:
   ```python
   from market_policy.calc.breakeven import BreakevenAdapter, register_breakeven_adapter
   from app.ui_trading import compute_breakeven_rate  # existing Streamlit engine

   class UiTradingBreakevenAdapter(BreakevenAdapter):
       engine_name = "app.ui_trading"
       def breakeven_rate(self, holding, scenario):
           return compute_breakeven_rate(holding, scenario)

   register_breakeven_adapter(UiTradingBreakevenAdapter())
   ```
2. **Market & Policy Inputs:**
   - Daily Bloomberg WIRP export (CSV/Excel): pass path to `market_policy.build_payload.build_market_policy_payload(wirp_path=..., pm_holdings_path=...)`. Adjust column headers in `market_policy/config/wirp_columns.json` if needed.
   - Optional CME FedWatch EOD API (~$25/mo, OAuth2): disabled by default in `market_policy/config/cme_fedwatch_config.json`. Set `enabled: true` and export `CME_FEDWATCH_CLIENT_ID` / `CME_FEDWATCH_CLIENT_SECRET` to enable.
3. **Cash Flow Table (`cashflow_table/`):**
   - Primary forecast input is the saved forecast snapshot via `cashflow_table.loaders.forecast.load_forecast_snapshot()` and `cashflow_table.build_payload.build_from_files(daily_master_path=..., snapshot_path=...)`.
   - `executive_dashboard/page_executive_dashboard.py` automatically embeds `render_cashflow_table_fragment(payload)` inline in the page markup (full width below the waterfall + limit bars row, above the exposure tabs) so scripts run cleanly and follow the host Print Ready `light` class.
4. **Bank Exposure (`bank_exposure/`):**
   - Build via `bank_exposure.build_payload.build_bank_exposure_payload(...)` and pass into `build_executive_payload(..., bank_exposure=be_payload)`.
   - Full standalone view is also available via `bank_exposure.page_bank_exposure.render_bank_exposure_section(be_payload)`.
5. **Existing Performance Files (DO NOT MODIFY):**
   - `perf_dashboard_template.html`, `page_treasury_perf.py`, `perf_engine.py`, `DATA_CONTRACT.md`, `README.md`, and `sample_data.json` remain byte-identical to commit `8cc091e`.
