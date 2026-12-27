"""Render preview HTMLs: the standalone component and a landing-page placement mockup.

    python -m cashflow_table.render_previews
"""
from __future__ import annotations

import json
from pathlib import Path

from .build_payload import build_component_html, build_from_files, render_cashflow_table_fragment, validate_payload

ROOT = Path(__file__).resolve().parent.parent
MOD = ROOT / "cashflow_table"
PREV = ROOT / "previews"

PLACEMENT_CSS = """
<style>
.lp{max-width:1600px;margin:0 auto;padding:14px 16px 30px;font-family:Inter,-apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;color:#f3f4f6}
html.light .lp{color:#0f172a}
.lp-top{display:flex;justify-content:space-between;align-items:center;margin-bottom:12px;gap:12px;flex-wrap:wrap}
.lp-top h1{font-size:18px;margin:0;font-weight:650}
.lp-note{font-size:11.5px;color:#9ca3af}
html.light .lp-note{color:#475569}
.ph{border:1px dashed #334155;border-radius:12px;background:rgba(17,24,39,.55);display:flex;align-items:center;justify-content:center;text-align:center;color:#9ca3af;font-size:12px;padding:10px;min-height:64px}
html.light .ph{border-color:#c9d3e0;background:#fff;color:#475569}
.ph b{display:block;color:#cbd5e1;font-size:12.5px;margin-bottom:2px}
html.light .ph b{color:#0f172a}
.lp-kpis{display:grid;grid-template-columns:repeat(5,1fr) 1.4fr;gap:12px;margin-bottom:12px}
.lp-kpis .ph{min-height:84px}
.lp-ladder{margin-bottom:12px}.lp-ladder .ph{min-height:230px}
.lp-blotter{margin-bottom:12px}.lp-blotter .ph{min-height:54px}
.lp-two{display:grid;grid-template-columns:1.3fr 1fr;gap:12px;margin-bottom:12px}
.lp-two .ph{min-height:250px}
.lp-slot{position:relative;margin-bottom:12px}
.lp-slot .cf-wrap{padding:0;max-width:none}
.lp-flag{position:absolute;top:-10px;right:14px;font-size:10px;font-weight:700;letter-spacing:.08em;padding:2px 8px;border-radius:999px;background:#38bdf8;color:#062033}
.lp-rest{display:grid;grid-template-columns:repeat(3,1fr);gap:12px}
.lp-rest .ph{min-height:120px}
</style>
"""

PLACEMENT_BODY = """
<div class="lp">
  <div class="lp-top"><h1>Executive Dashboard · placement mockup</h1><div class="lp-note">Grey dashed blocks are placeholders for sections that are not part of this component. Only the highlighted Cash Flow table is built here. Synthetic sample data.</div></div>
  <div class="lp-kpis">
    <div class="ph"><div><b>Total portfolio</b>headline card</div></div>
    <div class="ph"><div><b>Yield vs benchmark</b>headline card</div></div>
    <div class="ph"><div><b>WAM / WAL</b>headline card</div></div>
    <div class="ph"><div><b>Total bank exposure</b>headline card</div></div>
    <div class="ph"><div><b>Compliance status</b>headline card</div></div>
    <div class="ph"><div><b>Exceptions panel</b>breaches · near cap · unclassified · stale</div></div>
  </div>
  <div class="lp-ladder"><div class="ph"><div><b>Maturity ladder</b>6 months by week, stacked by Tier 1, Tier 2 and funds</div></div></div>
  <div class="lp-blotter"><div class="ph"><div><b>Today's blotter strip</b>executed vs plan</div></div></div>
  <div class="lp-two">
    <div class="ph"><div><b>Two-stage cash forecast waterfall</b>opening balance → inflows / outflows → projected ending cash</div></div>
    <div class="ph"><div><b>Counterparty limit use</b>amber within 20% of cap, red at breach</div></div>
  </div>
  <div class="lp-slot"><span class="lp-flag">NEW · CASH FLOW TABLE</span>__COMPONENT__</div>
  <div class="lp-rest">
    <div class="ph"><div><b>Exposure tabs</b>Bank · Industry · Top 10 · Ratings</div></div>
    <div class="ph"><div><b>LVNAV NAV stability</b></div></div>
    <div class="ph"><div><b>Rate sensitivity</b>100 bp move</div></div>
  </div>
</div>
"""


def _component_fragment(component_html: str) -> str:
    """Take the component's <style>, body markup and <script> so it can sit inside the mockup page."""
    style = component_html[component_html.index("<style>"):component_html.index("</style>") + len("</style>")]
    body = component_html[component_html.index("<body>") + len("<body>"):component_html.index("</body>")]
    return style + body


def main() -> None:
    PREV.mkdir(exist_ok=True)
    sample = json.loads((MOD / "sample_cashflow_table.json").read_text(encoding="utf-8"))
    comp = build_component_html(sample)
    (PREV / "cashflow_table_preview.html").write_text(comp, encoding="utf-8")

    monthly = build_from_files(daily_master_path=MOD / "sample_inputs" / "daily_master_transactions_synthetic.csv",
                               forecast_path=MOD / "sample_inputs" / "forecast_payload_monthly_only_synthetic.json",
                               mapping_path=MOD / "config" / "daily_master_mapping_transactions_account_P_synthetic.json")
    (MOD / "sample_cashflow_table_monthly_only.json").write_text(json.dumps(monthly, indent=2) + "\n", encoding="utf-8")
    (PREV / "cashflow_table_monthly_only_preview.html").write_text(build_component_html(monthly), encoding="utf-8")

    frag = render_cashflow_table_fragment(sample)
    host = ('<!DOCTYPE html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n'
            '<meta name="viewport" content="width=device-width, initial-scale=1">\n'
            '<title>Executive Dashboard placement mockup</title>\n'
            '<style>html,body{margin:0;background:#0b0f17;color:#f3f4f6}html.light,html.light body{background:#f6f8fb;color:#0f172a}</style>\n'
            + PLACEMENT_CSS + '</head>\n<body>\n' + PLACEMENT_BODY.replace("__COMPONENT__", frag)
            + '<script>if(/[?&]theme=light/.test(location.search)){document.documentElement.classList.add("light")}</script>\n'
            '</body>\n</html>\n')
    (PREV / "landing_placement_preview.html").write_text(host, encoding="utf-8")
    print(json.dumps({"sample_problems": validate_payload(sample), "monthly_only_problems": validate_payload(monthly),
                      "monthly_only_warnings": monthly["warnings"]}))


if __name__ == "__main__":
    main()
