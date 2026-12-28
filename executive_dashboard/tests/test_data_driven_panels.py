"""Tests for A3 data-driven Executive Dashboard panels (P1-P19, G1-G7, F1-F2).

Covers:
  (a) With a payload present, no panel reads the G1 demo constants (DEMO === null at runtime + static check).
  (b) Marker test: unique values across P1-P19 render in a real browser (headless Chrome) and every panel shows its marker.
  (c) Legacy Past Week / Week Ahead panels (#legacyCashflowSection) are hidden when a payload or fragment is present (P14),
      and #lockDemoSwitch is hidden when a payload is present (P1).
  (d) Both sample_executive_dashboard.json and sample_executive_dashboard_awaiting_source.json validate to [],
      F1/F2 inconsistencies are resolved, and the awaiting-source null sample renders "awaiting source" (no constants).
"""

from __future__ import annotations

import copy
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from executive_dashboard.build_payload import (
    AWAITING_SOURCE_SAMPLE_PATH,
    SAMPLE_PATH,
    TEMPLATE_PATH,
    load_sample_data,
    validate_payload,
)
from executive_dashboard.page_executive_dashboard import build_dashboard_html


def _has_chrome_and_node() -> bool:
    return bool(shutil.which("google-chrome") and shutil.which("node"))


def _eval_in_chrome(html: str, eval_js: str, clicks: list[str] | None = None) -> dict:
    """Render HTML in headless Google Chrome via CDP (Node 24 built-in WebSocket) and return evaluated JSON."""
    with tempfile.TemporaryDirectory(prefix="exec_dash_test_") as td:
        html_path = Path(td) / "page.html"
        html_path.write_text(html, encoding="utf-8")
        runner = Path(td) / "run.mjs"
        runner.write_text(
            """
import { spawn } from "node:child_process";
import fs from "node:fs";

const htmlPath = process.argv[2];
const clicks = JSON.parse(process.argv[3]);
const evalJs = process.argv[4];

function startChrome() {
  return new Promise((resolve, reject) => {
    const userDataDir = fs.mkdtempSync("/tmp/chrome-test-");
    const proc = spawn("google-chrome", [
      "--headless=new", "--no-sandbox", "--disable-gpu", "--disable-dev-shm-usage",
      "--disable-extensions", "--remote-debugging-port=0", "--user-data-dir=" + userDataDir,
      "--window-size=1440,1200", "about:blank"
    ], { stdio: ["ignore", "pipe", "pipe"] });
    let stderr = "";
    const timer = setTimeout(() => reject(new Error("Chrome timeout: " + stderr)), 15000);
    proc.stderr.on("data", c => {
      stderr += c.toString();
      const m = stderr.match(/DevTools listening on (ws:\/\/[^\s]+)/);
      if (m) { clearTimeout(timer); resolve({ proc, port: Number(m[1].match(/:(\d+)\//)[1]), userDataDir }); }
    });
  });
}

const sleep = ms => new Promise(r => setTimeout(r, ms));
const { proc, port, userDataDir } = await startChrome();
try {
  const pages = await (await fetch("http://127.0.0.1:" + port + "/json/list")).json();
  const ws = new WebSocket((pages.find(t => t.type === "page") || pages[0]).webSocketDebuggerUrl);
  await new Promise((res, rej) => { ws.onopen = res; ws.onerror = rej; });
  let cid = 1;
  const pending = new Map();
  ws.onmessage = ev => {
    const msg = JSON.parse(ev.data);
    if (msg.id && pending.has(msg.id)) {
      const { resolve, reject } = pending.get(msg.id);
      pending.delete(msg.id);
      msg.error ? reject(new Error(JSON.stringify(msg.error))) : resolve(msg.result);
    }
  };
  const send = (method, params = {}) => new Promise((resolve, reject) => {
    const id = cid++;
    pending.set(id, { resolve, reject });
    ws.send(JSON.stringify({ id, method, params }));
  });
  await send("Page.enable");
  await send("Runtime.enable");
  await send("Page.navigate", { url: "file://" + htmlPath });
  await sleep(650);
  for (const sel of clicks) {
    await send("Runtime.evaluate", {
      expression: `document.querySelector(${JSON.stringify(sel)}).click()`,
      returnByValue: true
    });
    await sleep(250);
  }
  const ev = await send("Runtime.evaluate", { expression: evalJs, returnByValue: true });
  if (ev.exceptionDetails) {
    throw new Error("JS exception: " + JSON.stringify(ev.exceptionDetails));
  }
  console.log(JSON.stringify(ev.result ? ev.result.value : null));
  ws.close();
} finally {
  proc.kill("SIGKILL");
  fs.rmSync(userDataDir, { recursive: true, force: true });
}
""",
            encoding="utf-8",
        )
        proc = subprocess.run(
            ["node", str(runner), str(html_path), json.dumps(clicks or []), eval_js],
            capture_output=True,
            text=True,
            check=True,
            timeout=30,
        )
        return json.loads(proc.stdout.strip())


def _build_marker_payload() -> dict:
    """Build a valid executive_dashboard/v1 payload with unique marker values across P1-P19."""
    p = copy.deepcopy(load_sample_data())
    p["meta"]["as_of"] = "2099-07-04"
    p["meta"]["today_status"] = "locked"
    p["meta"]["lock_time"] = "13:15"
    p["meta"]["synthetic"] = False
    p["meta"]["entity_labels"] = {
        "combined": "MK_COMBINED_LABEL",
        "onshore": "MK_ONSHORE_LABEL",
        "offshore": "MK_OFFSHORE_LABEL",
    }
    p["compliance_rules"]["daily_master_total_cash_usd"] = 12_345_678_901.0
    p["compliance_rules"]["tier1_cap_usd"] = round(12_345_678_901.0 * 0.03 - 10_000_000.0, 2)

    sc = p["scopes"]["combined"]
    sc["kpis"]["total_portfolio_usd"] = 12_345_678_901.0
    sc["kpis"]["book_yield_pct"] = 8.76
    sc["kpis"]["yield_windows"]["today"]["yield_pct"] = 8.76
    sc["kpis"]["yield_windows"]["today"]["period_label"] = "MK_TODAY_PERIOD"
    sc["kpis"]["yield_windows"]["today"]["benchmarks"]["SOFR−5bps"] = {"rate_pct": 8.11, "spread_bps": 65.0}
    sc["kpis"]["benchmarks"]["SOFR−5bps"] = {"rate_pct": 8.11, "spread_bps": 65.0}
    sc["kpis"]["composition"] = [{"label": "MK_COMP_SLEEVE", "usd": 12_345_678_901.0}]
    sc["kpis"]["wam_days"] = 41.5
    sc["kpis"]["wal_days"] = 77.5
    sc["kpis"]["wam_breakdown"] = [{"label": "MK_WAM_PART", "wam_days": 42.0}]
    sc["kpis"]["bank_exposure_usd"] = 3_333_000_000.0
    sc["kpis"]["bank_exposure_pct"] = 27.0
    sc["kpis"]["compliance_status"] = "WARN"
    sc["kpis"]["exception_count"] = 1

    sc["exceptions"] = [
        {
            "severity": "WARN",
            "category": "mk_exc_cat",
            "title": "MK_EXC_TITLE_88",
            "detail": "MK_EXC_DETAIL_88",
            "account": "4ZTI",
        }
    ]
    sc["maturity_ladder"]["subtitle"] = "MK_LADDER_SUBTITLE"
    sc["maturity_ladder"]["total_maturing_30d_usd"] = 2_222_000_000.0
    sc["maturity_ladder"]["buckets"] = [
        {
            "label": "MK_LAD_B1",
            "cp_usd": 500_000_000.0,
            "tier1_cp_usd": 400_000_000.0,
            "tier2_cp_usd": 100_000_000.0,
            "mmf_usd": 200_000_000.0,
            "lvnav_usd": 300_000_000.0,
            "total_usd": 1_000_000_000.0,
            "count": 3,
            "avg_yield_pct": 8.88,
        },
        {
            "label": "MK_LAD_B2",
            "cp_usd": 600_000_000.0,
            "tier1_cp_usd": 550_000_000.0,
            "tier2_cp_usd": 50_000_000.0,
            "mmf_usd": 0.0,
            "lvnav_usd": 0.0,
            "total_usd": 600_000_000.0,
            "count": 2,
            "avg_yield_pct": 8.95,
        },
    ]
    sc["blotter"]["executed_count"] = 17
    sc["blotter"]["pending_count"] = 4
    sc["blotter"]["trades"] = [
        {
            "time": "09:15",
            "account": "4ZTI",
            "side": "BUY",
            "issuer": "MK_BLOTTER_ISSUER",
            "tenor_days": 63,
            "amount_usd": 88_000_000.0,
            "rate_pct": 8.81,
            "status": "Executed",
        }
    ]
    sc["blotter"]["income_today_vs_budget"] = {
        "actual_usd": 2_450_000.0,
        "budget_usd": 2_100_000.0,
        "variance_usd": 350_000.0,
        "pct_of_budget": 116.7,
        "annualized_yield_pct": 8.76,
        "mtd_actual_usd": 55_000_000.0,
        "mtd_budget_usd": 50_000_000.0,
        "mtd_pct_of_budget": 110.0,
        "annual_budget_usd": 777_000_000.0,
        "budget_basis": "mk_custom_basis",
    }
    sc["waterfall"] = {
        "unit": "USD millions",
        "horizon_label": "MK_HORIZON_21D",
        "opening_cash": 12000.0,
        "after_actuals_cash": 12250.0,
        "inflows": 400.0,
        "outflows": -150.0,
        "projected_ending_cash": 12250.0,
        "actuals_through": "2099-07-03",
        "flow_keys": ["mk_f1", "mk_f2"],
        "flows": [
            {"key": "mk_f1", "label": "MK_WF_INFLOW", "amount": 400.0, "stage": 1},
            {"key": "mk_f2", "label": "MK_WF_OUTFLOW", "amount": -150.0, "stage": 2},
        ],
    }
    sc["limit_utilization"] = [
        {
            "issuer": "MK_UNIQUE_ISSUER_99",
            "tier": "Tier 1",
            "exposure_usd": 250_000_000.0,
            "cap_usd": p["compliance_rules"]["tier1_cap_usd"],
            "utilization_pct": 69.4,
            "status": "PASS",
            "account": "4ZTI",
        }
    ]
    sc["industry_breakdown"] = {
        "rows": [
            {"group": "MK_IND_GROUP_ALPHA", "exposure_usd": 12_345_678_901.0, "pct_of_portfolio": 100.0}
        ],
        "total_usd": 12_345_678_901.0,
        "direct_bank_tie_note": "MK_IND_FOOTNOTE_TEXT",
    }
    sc["lvnav_stability"] = [
        {
            "fund_name": "MK_UNIQUE_LVNAV_FUND",
            "account": "4ZTI",
            "balance_usd": 500_000_000.0,
            "mtm_nav": 1.0004,
            "par_nav": 1.0,
            "drift_bps": 4.0,
            "flagged": False,
            "history": [
                {"date": "Jul 01", "mtm_nav": 1.0001},
                {"date": "Jul 04", "mtm_nav": 1.0004},
            ],
        }
    ]
    sc["rate_sensitivity_100bp"] = {
        "portfolio_impact_25bp_usd": -1_110_000.0,
        "portfolio_impact_50bp_usd": -2_220_000.0,
        "portfolio_impact_100bp_usd": -4_440_000.0,
        "by_bucket": [
            {
                "label": "MK_RS_BUCKET_GAMMA",
                "impact_100bp_usd": -4_440_000.0,
                "impact_minus_100bp_usd": 4_440_000.0,
            }
        ],
    }

    # Market policy marker (P8)
    p["market_policy"]["meta"]["source"] = "MK_WIRP_SRC"
    p["market_policy"]["strip"]["combined"] = {
        "next_meeting_date": "2099-08-15",
        "days_to_fomc": 42,
        "prob_cut_pct": 15.0,
        "prob_hold_pct": 80.0,
        "prob_hike_pct": 5.0,
        "portfolio_impact_25bp": -1_110_000.0,
        "portfolio_impact_50bp": -2_220_000.0,
        "top3_sensitive": [
            {"parent": "MK_MP_PARENT_DELTA", "weighted_days": 99.0, "breakeven_overnight_pct": 8.99}
        ],
    }

    # Bank exposure markers (P6, P16, P17)
    p["bank_exposure"]["ssb_dir"]["treatment"] = "bank_deposit"
    p["bank_exposure"]["bank_exposure"]["scopes"]["combined"]["direct_unsecured_bank"] = 1_111_000_000.0
    p["bank_exposure"]["bank_exposure"]["scopes"]["combined"]["indirect_unsecured_bank"] = 2_222_000_000.0
    p["bank_exposure"]["bank_exposure"]["scopes"]["combined"]["top_banks"] = [
        {"name": "MK_BANK_OMEGA", "direct": 500_000_000.0, "lookthrough": 250_000_000.0, "total": 750_000_000.0, "pct_of_portfolio": 6.07}
    ]
    p["bank_exposure"]["compliance"]["scopes"]["combined"]["direct_bank_limits"] = [
        {"name": "MK_BANK_OMEGA", "status": "WARN"}
    ]
    p["bank_exposure"]["concentration"]["lookthrough"]["combined"]["top"] = [
        {"name": "MK_TOP10_SIGMA", "direct": 400_000_000.0, "lookthrough": 300_000_000.0, "amount": 700_000_000.0, "pct_of_portfolio": 5.67}
    ]
    p["bank_exposure"]["ratings"]["scopes"]["combined"]["tiers"] = [
        {"tier": "Tier 1", "amount": 900_000_000.0, "pct_of_cp": 90.0, "pct_of_portfolio": 7.29},
        {"tier": "Tier 2", "amount": 100_000_000.0, "pct_of_cp": 10.0, "pct_of_portfolio": 0.81},
    ]
    p["bank_exposure"]["funds"] = [
        {
            "short_name": "MK_FUND_ASOF",
            "method": "line_level",
            "holdings_as_of": "2099-07-01",
            "holdings_as_of_date": "2099-07-01",
            "stale": False,
            "status": "ok",
        }
    ]
    return p


class TestDataDrivenPanels(unittest.TestCase):
    def test_both_samples_validate_and_f1_f2_resolved(self):
        default_sample = json.loads(SAMPLE_PATH.read_text(encoding="utf-8"))
        awaiting_sample = json.loads(AWAITING_SOURCE_SAMPLE_PATH.read_text(encoding="utf-8"))
        self.assertEqual(validate_payload(default_sample), [])
        self.assertEqual(validate_payload(awaiting_sample), [])

        # F1: compliance_rules.tier1_cap_usd agrees with bank_exposure.concentration.*.combined.tier1_cap_usd
        t1 = default_sample["compliance_rules"]["tier1_cap_usd"]
        self.assertAlmostEqual(t1, 116_117_600.0)
        self.assertAlmostEqual(
            default_sample["bank_exposure"]["concentration"]["direct"]["combined"]["tier1_cap_usd"], t1
        )
        self.assertAlmostEqual(
            default_sample["bank_exposure"]["concentration"]["lookthrough"]["combined"]["tier1_cap_usd"], t1
        )

        # F2: scopes.*.kpis.total_portfolio_usd agrees with market_policy.scopes.*.portfolio_mv_usd
        for sc_key in ("combined", "onshore", "offshore"):
            self.assertAlmostEqual(
                default_sample["scopes"][sc_key]["kpis"]["total_portfolio_usd"],
                default_sample["market_policy"]["scopes"][sc_key]["portfolio_mv_usd"],
            )

    def test_template_contract_placeholders_and_g3_g6_rules(self):
        tpl = TEMPLATE_PATH.read_text(encoding="utf-8")
        self.assertEqual(tpl.count("/*__EXEC_DASHBOARD_JSON__*/null"), 1)
        self.assertEqual(tpl.count("<!--__CASHFLOW_TABLE_FRAGMENT__-->"), 1)
        self.assertNotIn("3% placeholder", tpl.lower())
        self.assertNotIn("confirm vs 5%", tpl.lower())
        self.assertNotIn("domestic", tpl.lower())

        # Static check (a): payload render functions never touch DEMO constants
        payload_section = tpl.split("// PAYLOAD-DRIVEN RENDERERS")[1].split("// STANDALONE NO-PAYLOAD DEMO PREVIEW")[0]
        for forbidden in ("DEMO.", "BENCHMARKS", "YIELD_PERIOD_LABELS", "INDUSTRY_GROUPS", "getIndustryRows", "LVNAV_DATES", "LVNAV_SERIES"):
            self.assertNotIn(forbidden, payload_section, f"Payload renderer must not reference {forbidden}")

    @unittest.skipUnless(_has_chrome_and_node(), "google-chrome and node required for browser rendering tests")
    def test_marker_payload_renders_every_panel_p1_to_p19(self):
        marker = _build_marker_payload()
        self.assertEqual(validate_payload(marker), [])
        html = build_dashboard_html(marker)

        # Inspect P1-P19 DOM + ECharts options in real Chrome
        res = _eval_in_chrome(
            html,
            """(() => {
              const dbg = window.__execDashboardDebug();
              const getTxt = id => (document.getElementById(id) || {}).textContent || "";
              const getDisp = id => getComputedStyle(document.getElementById(id)).display;
              return {
                hasPayload: dbg.hasPayload,
                demoNullWhenPayload: dbg.demoNullWhenPayload,
                asOf: getTxt("asOfDate"),
                tagSynDisp: getDisp("tagSynthetic"),
                lockPill: getTxt("lockStatusPill"),
                lockSwitchDisp: getDisp("lockDemoSwitch"),
                entityLabel: getTxt("entityLabel"),
                benchOpts: Array.from(document.querySelectorAll("#benchSelect option")).map(o => o.textContent),
                kpiTotal: getTxt("kpiTotal"),
                kpiTotalSub: getTxt("kpiTotalSub"),
                kpiYield: getTxt("kpiYield"),
                kpiSpread: getTxt("kpiSpread"),
                kpiBenchVal: getTxt("kpiBenchVal"),
                kpiYieldPeriod: getTxt("kpiYieldPeriod"),
                kpiWamWal: getTxt("kpiWamWal"),
                kpiWamSub: getTxt("kpiWamSub"),
                kpiBank: getTxt("kpiBank"),
                kpiBankPct: getTxt("kpiBankPct"),
                kpiBankSub: getTxt("kpiBankSub"),
                kpiCompBadge: getTxt("kpiCompBadge"),
                kpiCompSub: getTxt("kpiCompSub"),
                navWarnPill: getTxt("navWarnPill"),
                msFomcVal: getTxt("msFomcVal"),
                msImpact: getTxt("msImpact"),
                msTopNames: getTxt("msTopNames"),
                msSource: getTxt("msSource"),
                ladderSub: getTxt("ladderSub"),
                ladderSummary: getTxt("ladderSummary"),
                ladderX: dbg.chartOptions.chartLadder.xAxis[0].data,
                excBadge: getTxt("excBadge"),
                excList: getTxt("excList"),
                blotterCount: getTxt("blotterCount"),
                blotterIncome: getTxt("blotterIncome"),
                blotterIncomeNote: getTxt("blotterIncomeNote"),
                incomeTitle: document.getElementById("incomeBlock").title,
                blotterPills: getTxt("blotterPills"),
                wfTitle: getTxt("wfTitle"),
                wfX: dbg.chartOptions.chartWaterfall.xAxis[0].data,
                capFormula: getTxt("capFormula"),
                limitList: getTxt("limitList"),
                legacyCfDisp: getDisp("legacyCashflowSection"),
                indTotalBadge: getTxt("indTotalBadge"),
                indFootnote: getTxt("indFootnote"),
                tblIndBody: getTxt("tblIndBody"),
                ssbDirBadge: getTxt("ssbDirBadge"),
                expTbodyBank: getTxt("expTbody"),
                fundAsOfNote: getTxt("fundAsOfNote"),
                lvnavMaxDrift: getTxt("lvnavMaxDrift"),
                lvnavSeriesNames: dbg.chartOptions.chartLvnav.series.map(s => s.name),
                rateSensTag: getTxt("rateSensTag"),
                rateSensX: dbg.chartOptions.chartRateSens.xAxis[0].data,
                rateSensSeriesCount: dbg.chartOptions.chartRateSens.series.length
              };
            })()""",
        )

        # (a) Runtime G1 guarantee: DEMO === null when payload present
        self.assertTrue(res["hasPayload"])
        self.assertTrue(res["demoNullWhenPayload"])

        # P1 Top bar
        self.assertEqual(res["asOf"], "2099-07-04")
        self.assertEqual(res["tagSynDisp"], "none")
        self.assertIn("LOCKED", res["lockPill"])
        self.assertIn("13:15", res["lockPill"])
        self.assertEqual(res["lockSwitchDisp"], "none")
        self.assertEqual(res["entityLabel"], "MK_COMBINED_LABEL")

        # P2 Benchmark select
        self.assertTrue(any("8.11%" in o for o in res["benchOpts"]))

        # P3 Total Portfolio
        self.assertEqual(res["kpiTotal"], "$12.35B")
        self.assertIn("MK_COMP_SLEEVE", res["kpiTotalSub"])

        # P4 Yield card
        self.assertEqual(res["kpiYield"], "8.76%")
        self.assertEqual(res["kpiSpread"], "+65 bps")
        self.assertIn("8.11%", res["kpiBenchVal"])
        self.assertEqual(res["kpiYieldPeriod"], "MK_TODAY_PERIOD")

        # P5 WAM/WAL
        self.assertEqual(res["kpiWamWal"], "41.5d / 77.5d")
        self.assertIn("MK_WAM_PART", res["kpiWamSub"])

        # P6 Bank Exposure
        self.assertEqual(res["kpiBank"], "$3,333mm")
        self.assertEqual(res["kpiBankPct"], "27.0%")
        self.assertIn("$1,111mm", res["kpiBankSub"])
        self.assertIn("$2,222mm", res["kpiBankSub"])

        # P7 Compliance card + nav pill
        self.assertIn("1 WARN", res["kpiCompBadge"])
        self.assertEqual(res["navWarnPill"], "1")

        # P8 Market & Policy strip
        self.assertIn("2099-08-15", res["msFomcVal"])
        self.assertIn("42d", res["msFomcVal"])
        self.assertIn("MK_MP_PARENT_DELTA", res["msTopNames"])
        self.assertIn("MK WIRP SRC", res["msSource"])

        # P9 Maturity Ladder
        self.assertEqual(res["ladderSub"], "MK_LADDER_SUBTITLE")
        self.assertIn("$2,222mm", res["ladderSummary"])
        self.assertEqual(res["ladderX"], ["MK_LAD_B1", "MK_LAD_B2"])

        # P10 Exceptions
        self.assertIn("MK_EXC_TITLE_88", res["excList"])
        self.assertIn("MK_EXC_DETAIL_88", res["excList"])

        # P11 Blotter + Income
        self.assertIn("17 Trades Executed", res["blotterCount"])
        self.assertIn("MK_BLOTTER_ISSUER", res["blotterPills"])
        self.assertIn("$2.45mm vs $2.10mm", res["blotterIncome"])
        self.assertIn("$777mm", res["blotterIncomeNote"])
        self.assertIn("$777mm", res["incomeTitle"])
        self.assertNotIn("$400mm", res["incomeTitle"])

        # P12 Waterfall
        self.assertIn("MK_HORIZON_21D", res["wfTitle"])
        self.assertIn("MK_WF_INFLOW", res["wfX"])
        self.assertIn("MK_WF_OUTFLOW", res["wfX"])

        # P13 Limit Utilization
        self.assertIn("$360.4mm", res["capFormula"])
        self.assertIn("MK_UNIQUE_ISSUER_99", res["limitList"])

        # P14 Legacy Cash Flow tables hidden
        self.assertEqual(res["legacyCfDisp"], "none")

        # P15 Industry panel
        self.assertIn("MK_IND_GROUP_ALPHA", res["tblIndBody"])
        self.assertEqual(res["indFootnote"], "MK_IND_FOOTNOTE_TEXT")

        # P16 Exposure & Compliance tabs (Bank + Top10 click test)
        self.assertEqual(res["ssbDirBadge"], "SSB Direct: Bank Deposit")
        self.assertIn("MK_BANK_OMEGA", res["expTbodyBank"])
        res_top10 = _eval_in_chrome(
            html,
            'document.getElementById("expTbody").textContent',
            clicks=['#expTabs .tab-btn[data-tab="top10"]'],
        )
        self.assertIn("MK_TOP10_SIGMA", res_top10)

        # P17 Fund Look-Through As-Of
        self.assertIn("MK_FUND_ASOF", res["fundAsOfNote"])
        self.assertIn("2099-07-01", res["fundAsOfNote"])

        # P18 LVNAV NAV Stability
        self.assertEqual(res["lvnavMaxDrift"], "Max Drift +4.0 bps")
        self.assertEqual(res["lvnavSeriesNames"], ["MK_UNIQUE_LVNAV_FUND"])

        # P19 Rate Sensitivity
        self.assertEqual(res["rateSensTag"], "+100bp: −$4.44mm")
        self.assertEqual(res["rateSensX"], ["MK_RS_BUCKET_GAMMA"])
        self.assertEqual(res["rateSensSeriesCount"], 2)

    @unittest.skipUnless(_has_chrome_and_node(), "google-chrome and node required for browser rendering tests")
    def test_awaiting_source_null_sample_renders_cleanly_without_constants(self):
        null_sample = json.loads(AWAITING_SOURCE_SAMPLE_PATH.read_text(encoding="utf-8"))
        self.assertEqual(validate_payload(null_sample), [])
        html = build_dashboard_html(null_sample)

        res = _eval_in_chrome(
            html,
            """(() => {
              const dbg = window.__execDashboardDebug();
              const getTxt = id => (document.getElementById(id) || {}).textContent || "";
              return {
                demoNullWhenPayload: dbg.demoNullWhenPayload,
                kpiSpread: getTxt("kpiSpread"),
                kpiBenchVal: getTxt("kpiBenchVal"),
                kpiWamWal: getTxt("kpiWamWal"),
                kpiWamSub: getTxt("kpiWamSub"),
                blotterIncome: getTxt("blotterIncome"),
                blotterIncomeNote: getTxt("blotterIncomeNote"),
                legacyCfDisp: getComputedStyle(document.getElementById("legacyCashflowSection")).display,
                lockSwitchDisp: getComputedStyle(document.getElementById("lockDemoSwitch")).display,
                ladderSeriesNames: dbg.chartOptions.chartLadder.series.map(s => s.name),
                rateSensSeriesCount: dbg.chartOptions.chartRateSens.series.length,
                bodyText: document.body.innerText
              };
            })()""",
        )

        self.assertTrue(res["demoNullWhenPayload"])
        self.assertEqual(res["kpiSpread"], "—")
        self.assertIn("awaiting source", res["kpiBenchVal"].lower())
        self.assertTrue(res["kpiWamWal"].endswith("/ —"))
        self.assertIn("awaiting source", res["kpiWamSub"].lower())
        self.assertIn("awaiting source", res["blotterIncome"].lower())
        self.assertIn("awaiting source", res["blotterIncomeNote"].lower())
        self.assertEqual(res["legacyCfDisp"], "none")
        self.assertEqual(res["lockSwitchDisp"], "none")
        # Contract gap fallbacks: no guessed tier split on ladder, no flipped -100bp series on rate sens
        self.assertEqual(res["ladderSeriesNames"], ["Commercial Paper", "Funds & Sweep"])
        self.assertEqual(res["rateSensSeriesCount"], 1)
        # Zero demo constants leaked
        self.assertNotIn("Apex Funding LLC", res["bodyText"])
        self.assertNotIn("$3.62B", res["bodyText"])


    @unittest.skipUnless(_has_chrome_and_node(), "google-chrome and node required for browser rendering tests")
    def test_legacy_cashflow_hidden_with_fragment_or_payload_and_entity_toggle_g4(self):
        # 1) Payload present, no cashflow fragment -> legacy panels hidden
        sample = copy.deepcopy(load_sample_data())
        sample["cashflow_table"] = None
        html_no_frag = build_dashboard_html(sample)
        disp1 = _eval_in_chrome(
            html_no_frag,
            'getComputedStyle(document.getElementById("legacyCashflowSection")).display',
        )
        self.assertEqual(disp1, "none")

        # 2) Fragment injected without payload -> legacy panels hidden
        tpl = TEMPLATE_PATH.read_text(encoding="utf-8")
        html_frag_only = tpl.replace("<!--__CASHFLOW_TABLE_FRAGMENT__-->", "<div class='cf-wrap'>Injected Fragment</div>")
        disp2 = _eval_in_chrome(
            html_frag_only,
            'getComputedStyle(document.getElementById("legacyCashflowSection")).display',
        )
        self.assertEqual(disp2, "none")

        # 3) Entity toggle maps ALL -> combined, 4ZT2 -> onshore, 4ZTI -> offshore (G4)
        html_full = build_dashboard_html(load_sample_data())
        res_on = _eval_in_chrome(
            html_full,
            '({ scope: window.__execDashboardDebug().scope, label: document.getElementById("entityLabel").textContent, total: document.getElementById("kpiTotal").textContent })',
            clicks=['#entityToggle .seg-btn[data-entity="4ZT2"]'],
        )
        self.assertEqual(res_on["scope"], "onshore")
        self.assertEqual(res_on["label"], "Onshore (4ZT2)")
        self.assertEqual(res_on["total"], "$1.79B")

        res_off = _eval_in_chrome(
            html_full,
            '({ scope: window.__execDashboardDebug().scope, label: document.getElementById("entityLabel").textContent, total: document.getElementById("kpiTotal").textContent })',
            clicks=['#entityToggle .seg-btn[data-entity="4ZTI"]'],
        )
        self.assertEqual(res_off["scope"], "offshore")
        self.assertEqual(res_off["label"], "Offshore (4ZTI)")
        self.assertEqual(res_off["total"], "$2.41B")

    def test_validate_payload_type_checks_new_optional_fields(self):
        bad = copy.deepcopy(load_sample_data())
        bad["scopes"]["combined"]["kpis"]["composition"] = [{"label": "X", "usd": "not_a_number"}]
        bad["scopes"]["combined"]["waterfall"]["horizon_label"] = 12345
        bad["bank_exposure"]["funds"][0]["holdings_as_of_date"] = "not-a-date"
        errs = validate_payload(bad)
        self.assertTrue(any("composition" in e for e in errs))
        self.assertTrue(any("horizon_label" in e for e in errs))
        self.assertTrue(any("holdings_as_of_date" in e for e in errs))

if __name__ == "__main__":
    unittest.main()
