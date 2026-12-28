"""Generate synthetic sample payloads for executive_dashboard/v1.

Produces:
  1. sample_executive_dashboard.json — full synthetic landing page payload using the real
     market_policy/v1, bank_exposure/v1, and cashflow_table.v1 synthetic payloads.
  2. sample_executive_generic_keys.json — Section 10 proof payload with 15 generic waterfall
     flow keys (flow_01..flow_15) and custom meta.entity_labels, proving zero hard-coding.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Dict, List

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from market_policy.build_payload import generate_sample_file as generate_mp_sample
from executive_dashboard.build_payload import (
    AWAITING_SOURCE_SAMPLE_PATH,
    GENERIC_SAMPLE_PATH,
    SAMPLE_PATH,
    _json_safe,
    build_executive_payload,
    validate_payload,
)

BANK_SAMPLE_CANDIDATES = [
    ROOT / "bank_exposure" / "sample_bank_exposure.json",
    Path("/workspace/treasury-perf-bank-exposure/bank_exposure/sample_bank_exposure.json"),
]
CF_SAMPLE_CANDIDATES = [
    ROOT / "cashflow_table" / "sample_cashflow_table.json",
    Path("/workspace/treasury-exec-cashflow-table/cashflow_table/sample_cashflow_table.json"),
]


def _load_first(candidates: List[Path]) -> Dict[str, Any] | None:
    for p in candidates:
        if p.exists():
            return json.loads(p.read_text(encoding="utf-8"))
    return None


def _make_benchmarks(book_yield: float, offset: float = 0.0) -> Dict[str, Dict[str, float]]:
    rates = {
        "SOFR−5bps": round(4.28 + offset, 2),
        "DCPF3M": round(4.39 + offset, 2),
        "DTB3": round(4.24 + offset, 2),
        "4ZTI Sleeve Blend": round(4.35 + offset, 2),
    }
    return {
        k: {"rate_pct": v, "spread_bps": round((book_yield - v) * 100.0, 1)}
        for k, v in rates.items()
    }


def _make_waterfall(opening: float, flows: List[Dict[str, Any]]) -> Dict[str, Any]:
    inflows = round(sum(f["amount"] for f in flows if f["amount"] > 0), 1)
    outflows = round(sum(f["amount"] for f in flows if f["amount"] < 0), 1)
    ending = round(opening + inflows + outflows, 1)
    stage1_net = round(sum(f["amount"] for f in flows if f.get("stage") == 1), 1)
    after_actuals = round(opening + stage1_net, 1)
    return {
        "unit": "USD millions",
        "opening_cash": round(opening, 1),
        "after_actuals_cash": after_actuals,
        "inflows": inflows,
        "outflows": outflows,
        "projected_ending_cash": ending,
        "actuals_through": "2026-12-17",
        "horizon_label": "Next 14 Days",
        "flow_keys": [f["key"] for f in flows],
        "flows": flows,
    }


def build_default_sample() -> Dict[str, Any]:
    mp_payload = generate_mp_sample()
    bank_payload = _load_first(BANK_SAMPLE_CANDIDATES)
    cf_payload = _load_first(CF_SAMPLE_CANDIDATES)

    dm_total = 4_203_920_000.0

    ladder_onshore = {
        "buckets": [
            {"label": "O/N", "cp_usd": 0.0, "mmf_usd": 1_600_000_000.0, "lvnav_usd": 0.0, "total_usd": 1_600_000_000.0, "count": 2},
            {"label": "2–7d", "cp_usd": 0.0, "mmf_usd": 0.0, "lvnav_usd": 0.0, "total_usd": 0.0, "count": 0},
            {"label": "8–30d", "cp_usd": 55_000_000.0, "mmf_usd": 0.0, "lvnav_usd": 0.0, "total_usd": 55_000_000.0, "count": 1},
            {"label": "31–60d", "cp_usd": 140_000_000.0, "mmf_usd": 0.0, "lvnav_usd": 0.0, "total_usd": 140_000_000.0, "count": 2},
            {"label": "61–90d", "cp_usd": 0.0, "mmf_usd": 0.0, "lvnav_usd": 0.0, "total_usd": 0.0, "count": 0},
            {"label": "91–120d", "cp_usd": 0.0, "mmf_usd": 0.0, "lvnav_usd": 0.0, "total_usd": 0.0, "count": 0},
        ],
        "total_maturing_7d_usd": 1_600_000_000.0,
        "total_maturing_30d_usd": 1_655_000_000.0,
    }
    ladder_offshore = {
        "buckets": [
            {"label": "O/N", "cp_usd": 0.0, "mmf_usd": 0.0, "lvnav_usd": 2_000_000_000.0, "total_usd": 2_000_000_000.0, "count": 3},
            {"label": "2–7d", "cp_usd": 0.0, "mmf_usd": 0.0, "lvnav_usd": 0.0, "total_usd": 0.0, "count": 0},
            {"label": "8–30d", "cp_usd": 0.0, "mmf_usd": 0.0, "lvnav_usd": 0.0, "total_usd": 0.0, "count": 0},
            {"label": "31–60d", "cp_usd": 64_000_000.0, "mmf_usd": 0.0, "lvnav_usd": 0.0, "total_usd": 64_000_000.0, "count": 1},
            {"label": "61–90d", "cp_usd": 318_000_000.0, "mmf_usd": 0.0, "lvnav_usd": 0.0, "total_usd": 318_000_000.0, "count": 4},
            {"label": "91–120d", "cp_usd": 95_000_000.0, "mmf_usd": 0.0, "lvnav_usd": 0.0, "total_usd": 95_000_000.0, "count": 1},
        ],
        "total_maturing_7d_usd": 2_000_000_000.0,
        "total_maturing_30d_usd": 2_000_000_000.0,
    }
    ladder_combined = {
        "buckets": [
            {
                "label": a["label"],
                "cp_usd": a["cp_usd"] + b["cp_usd"],
                "mmf_usd": a["mmf_usd"] + b["mmf_usd"],
                "lvnav_usd": a["lvnav_usd"] + b["lvnav_usd"],
                "total_usd": a["total_usd"] + b["total_usd"],
                "count": a["count"] + b["count"],
            }
            for a, b in zip(ladder_onshore["buckets"], ladder_offshore["buckets"])
        ],
        "total_maturing_7d_usd": 3_600_000_000.0,
        "total_maturing_30d_usd": 3_655_000_000.0,
    }

    blotter_trades = [
        {"time": "08:42 ET", "account": "4ZTI", "side": "BUY", "issuer": "Synthetic Pacific Banking Corp", "tenor_days": 90, "amount_usd": 50_000_000.0, "rate_pct": 4.54, "status": "EXECUTED"},
        {"time": "09:15 ET", "account": "4ZTI", "side": "BUY", "issuer": "Synthetic Northstar Financial", "tenor_days": 97, "amount_usd": 45_000_000.0, "rate_pct": 4.58, "status": "EXECUTED"},
        {"time": "10:05 ET", "account": "4ZT2", "side": "REDEEM", "issuer": "Synthetic Govt MMF Alpha", "tenor_days": 1, "amount_usd": -60_000_000.0, "rate_pct": 4.34, "status": "EXECUTED"},
        {"time": "11:30 ET", "account": "4ZTI", "side": "BUY", "issuer": "Synthetic Meridian Capital", "tenor_days": 77, "amount_usd": 35_000_000.0, "rate_pct": 4.51, "status": "PENDING"},
    ]

    wf_onshore = _make_waterfall(1720.0, [
        {"key": "collections", "label": "Customer Collections (Act)", "amount": 225.4, "stage": 1},
        {"key": "vendor_act", "label": "Vendor & Payroll (Act)", "amount": -168.2, "stage": 1},
        {"key": "collections_fcst", "label": "Customer Collections (Fcst)", "amount": 198.0, "stage": 2},
        {"key": "taxes_fcst", "label": "Tax Payments (Fcst)", "amount": -115.0, "stage": 2},
        {"key": "dividends_fcst", "label": "Dividend & CapEx (Fcst)", "amount": -65.2, "stage": 2},
    ])
    wf_offshore = _make_waterfall(2410.0, [
        {"key": "ic_act", "label": "Intercompany Sweeps (Act)", "amount": 118.5, "stage": 1},
        {"key": "tax_ref_act", "label": "Tax Refund (Act)", "amount": 42.8, "stage": 1},
        {"key": "vendor_off_act", "label": "Offshore Disbursements (Act)", "amount": -84.3, "stage": 1},
        {"key": "ic_fcst", "label": "Intercompany Inflows (Fcst)", "amount": 95.0, "stage": 2},
        {"key": "vendor_off_fcst", "label": "Offshore Payables (Fcst)", "amount": -105.0, "stage": 2},
    ])
    wf_combined = _make_waterfall(4130.0, [
        {"key": "collections", "label": "Collections & IC (Act)", "amount": 343.9, "stage": 1},
        {"key": "tax_ref_act", "label": "Tax Refund (Act)", "amount": 42.8, "stage": 1},
        {"key": "disb_act", "label": "Vendor & Payroll (Act)", "amount": -252.5, "stage": 1},
        {"key": "inflows_fcst", "label": "Projected Inflows (Fcst)", "amount": 293.0, "stage": 2},
        {"key": "taxes_fcst", "label": "Tax Payments (Fcst)", "amount": -115.0, "stage": 2},
        {"key": "outflows_fcst", "label": "Other Outflows (Fcst)", "amount": -170.2, "stage": 2},
    ])

    # Populate optional P17 holdings_as_of_date (YYYY-MM-DD) on bank_exposure.funds
    if isinstance(bank_payload, dict) and isinstance(bank_payload.get("funds"), list):
        _as_of_dates = {
            "blackrock_ics_usd": "2026-12-24",
            "state_street_usd_lvnav": "2026-12-27",
            "jpm_usd_lvnav": "2026-11-30",
        }
        for _f in bank_payload["funds"]:
            if isinstance(_f, dict) and not _f.get("holdings_as_of_date"):
                _f["holdings_as_of_date"] = _as_of_dates.get(_f.get("fund_id"))

    # Enrich ladder buckets with optional P9 fields (tier1_cp_usd, tier2_cp_usd, avg_yield_pct)
    def _enrich_ladder(lad: Dict[str, Any], base_yld: float, t2_share: float) -> None:
        for idx, b in enumerate(lad.get("buckets") or []):
            cp = float(b.get("cp_usd") or 0.0)
            t2 = round(cp * t2_share, 2) if cp > 0 else 0.0
            t1 = round(cp - t2, 2)
            b["tier1_cp_usd"] = t1
            b["tier2_cp_usd"] = t2
            b["avg_yield_pct"] = round(base_yld + idx * 0.03, 2) if float(b.get("total_usd") or 0.0) > 0 else None

    _enrich_ladder(ladder_onshore, 4.30, 0.0)
    _enrich_ladder(ladder_offshore, 4.39, 0.09)
    _enrich_ladder(ladder_combined, 4.35, 0.07)

    lvnav_rows = [
        {
            "fund_name": "BlackRock ICS USD Liquidity LVNAV", "account": "4ZTI", "balance_usd": 740_000_000.0,
            "mtm_nav": 1.0002, "wam_days": 41, "wal_days": 58,
            "history": [
                {"date": "Dec 12", "mtm_nav": 1.0001}, {"date": "Dec 13", "mtm_nav": 1.0001},
                {"date": "Dec 14", "mtm_nav": 1.0002}, {"date": "Dec 15", "mtm_nav": 1.0002},
                {"date": "Dec 16", "mtm_nav": 1.0001}, {"date": "Dec 17", "mtm_nav": 1.0002},
                {"date": "Dec 18", "mtm_nav": 1.0002},
            ],
        },
        {
            "fund_name": "State Street USD Liquidity LVNAV", "account": "4ZTI", "balance_usd": 640_000_000.0,
            "mtm_nav": 0.9999, "wam_days": 38, "wal_days": 54,
            "history": [
                {"date": "Dec 12", "mtm_nav": 1.0000}, {"date": "Dec 13", "mtm_nav": 0.9999},
                {"date": "Dec 14", "mtm_nav": 1.0000}, {"date": "Dec 15", "mtm_nav": 0.9999},
                {"date": "Dec 16", "mtm_nav": 0.9999}, {"date": "Dec 17", "mtm_nav": 0.9999},
                {"date": "Dec 18", "mtm_nav": 0.9999},
            ],
        },
        {
            "fund_name": "JPM USD Liquidity LVNAV", "account": "4ZTI", "balance_usd": 551_920_000.0,
            "mtm_nav": 0.9989, "wam_days": 35, "wal_days": 51,
            "history": [
                {"date": "Dec 12", "mtm_nav": 0.9997}, {"date": "Dec 13", "mtm_nav": 0.9995},
                {"date": "Dec 14", "mtm_nav": 0.9993}, {"date": "Dec 15", "mtm_nav": 0.9991},
                {"date": "Dec 16", "mtm_nav": 0.9990}, {"date": "Dec 17", "mtm_nav": 0.9989},
                {"date": "Dec 18", "mtm_nav": 0.9989},
            ],
        },
    ]

    def _make_industry_breakdown(port_usd: float, weights: list) -> Dict[str, Any]:
        rows = []
        allocated = 0.0
        for idx, (grp, w) in enumerate(weights):
            exp = round(port_usd - allocated, 2) if idx == len(weights) - 1 else round(port_usd * w, 2)
            allocated += exp
            rows.append({"group": grp, "exposure_usd": exp, "pct_of_portfolio": round((exp / port_usd) * 100.0, 2)})
        rows.sort(key=lambda r: r["exposure_usd"], reverse=True)
        return {
            "rows": rows,
            "total_usd": round(sum(r["exposure_usd"] for r in rows), 2),
            "direct_bank_tie_note": "Banks ties directly to Direct Bank CP/CD on the Bank Exposure tab; LVNAV bank look-through is inside LVNAV Funds Look-Through so portfolio total does not double-count.",
        }

    ladder_onshore["max_maturity_date"] = "2027-02-12"
    ladder_onshore["max_maturity_days"] = 47
    ladder_onshore["bucketing_mode"] = "weekly"
    ladder_onshore["subtitle"] = "Tier 1 CP · Tier 2 CP · Funds & Sweep — weekly through max maturity (2027-02-12)"

    ladder_offshore["max_maturity_date"] = "2027-04-17"
    ladder_offshore["max_maturity_days"] = 111
    ladder_offshore["bucketing_mode"] = "weekly_then_monthly"
    ladder_offshore["subtitle"] = "Tier 1 CP · Tier 2 CP · Funds & Sweep — W1–W8 weekly, then monthly through max maturity (2027-04-17)"

    ladder_combined["max_maturity_date"] = "2027-04-17"
    ladder_combined["max_maturity_days"] = 111
    ladder_combined["bucketing_mode"] = "weekly_then_monthly"
    ladder_combined["subtitle"] = "Tier 1 CP · Tier 2 CP · Funds & Sweep — W1–W8 weekly, then monthly through max maturity (2027-04-17)"

    scopes_input = {
        "combined": {
            "kpis": {
                "total_portfolio_usd": 4_203_920_000.0,
                "book_yield_pct": 4.43,
                "yield_windows": {
                    "today": {"yield_pct": 4.43, "period_label": "Today · annualized", "preliminary_applicable": True, "benchmarks": _make_benchmarks(4.43, 0.0)},
                    "mtd": {"yield_pct": 4.46, "period_label": "MTD (Dec 1–18) · annualized", "preliminary_applicable": False, "benchmarks": _make_benchmarks(4.46, 0.02)},
                    "ytd": {"yield_pct": 4.78, "period_label": "YTD 2026 · annualized", "preliminary_applicable": False, "benchmarks": _make_benchmarks(4.78, 0.31)},
                },
                "benchmarks": _make_benchmarks(4.43),
                "composition": [
                    {"label": "4ZT2", "usd": 1_795_000_000.0},
                    {"label": "4ZTI", "usd": 2_408_920_000.0},
                ],
                "wam_days": 39.2,
                "wal_days": 52.6,
                "wam_breakdown": [
                    {"label": "CP WAM", "wam_days": 54.0},
                    {"label": "MMF WAM", "wam_days": 22.0},
                ],
            },
            "maturity_ladder": ladder_combined,
            "blotter": {
                "as_of": "2026-12-18",
                "executed_count": 3,
                "pending_count": 1,
                "executed_usd": 155_000_000.0,
                "income_today_vs_budget": {
                    "actual_usd": 1_120_000.0,
                    "budget_usd": 1_080_000.0,
                    "variance_usd": 40_000.0,
                    "pct_of_budget": 103.7,
                    "annualized_yield_pct": 4.43,
                    "mtd_actual_usd": 29_400_000.0,
                    "mtd_budget_usd": 28_600_000.0,
                    "mtd_pct_of_budget": 102.8,
                    "annual_budget_usd": 400_000_000.0,
                    "budget_basis": "rate_curve_x_projected_avg_balance",
                    "coverage": "all_in_sweep_gov_mmf_lvnav_cp",
                },
                "trades": blotter_trades,
            },
            "waterfall": wf_combined,
            "industry_breakdown": _make_industry_breakdown(4_203_920_000.0, [
                ("Sovereign / Government", 0.3094), ("LVNAV Funds Look-Through", 0.2597),
                ("Banks", 0.1892), ("Diversified Financial Services", 0.0635),
                ("ABCP / Asset-Backed", 0.0442), ("Auto Manufacturers", 0.0359),
                ("Pharmaceuticals", 0.0318), ("Utilities", 0.0235),
                ("Agencies", 0.0193), ("Supranational", 0.0138), ("Other", 0.0097),
            ]),
            "lvnav_stability": lvnav_rows,
        },
        "onshore": {
            "kpis": {
                "total_portfolio_usd": 1_795_000_000.0,
                "book_yield_pct": 4.36,
                "yield_windows": {
                    "today": {"yield_pct": 4.36, "period_label": "Today · annualized", "preliminary_applicable": True, "benchmarks": _make_benchmarks(4.36, 0.0)},
                    "mtd": {"yield_pct": 4.38, "period_label": "MTD (Dec 1–18) · annualized", "preliminary_applicable": False, "benchmarks": _make_benchmarks(4.38, 0.02)},
                    "ytd": {"yield_pct": 4.68, "period_label": "YTD 2026 · annualized", "preliminary_applicable": False, "benchmarks": _make_benchmarks(4.68, 0.31)},
                },
                "benchmarks": _make_benchmarks(4.36),
                "composition": [
                    {"label": "Gov MMFs", "usd": 1_600_000_000.0},
                    {"label": "CP", "usd": 195_000_000.0},
                ],
                "wam_days": 28.4,
                "wal_days": 36.0,
                "wam_breakdown": [
                    {"label": "Gov MMF WAM", "wam_days": 26.0},
                    {"label": "CP WAM", "wam_days": 45.0},
                ],
            },
            "maturity_ladder": ladder_onshore,
            "blotter": {
                "as_of": "2026-12-18",
                "executed_count": 1,
                "pending_count": 0,
                "executed_usd": 60_000_000.0,
                "income_today_vs_budget": {
                    "actual_usd": 470_000.0,
                    "budget_usd": 460_000.0,
                    "variance_usd": 10_000.0,
                    "pct_of_budget": 102.2,
                    "annualized_yield_pct": 4.36,
                    "mtd_actual_usd": 12_300_000.0,
                    "mtd_budget_usd": 12_100_000.0,
                    "mtd_pct_of_budget": 101.7,
                    "annual_budget_usd": 400_000_000.0,
                    "budget_basis": "rate_curve_x_projected_avg_balance",
                    "coverage": "all_in_sweep_gov_mmf_lvnav_cp",
                },
                "trades": [t for t in blotter_trades if t["account"] == "4ZT2"],
            },
            "waterfall": wf_onshore,
            "industry_breakdown": _make_industry_breakdown(1_795_000_000.0, [
                ("Sovereign / Government", 0.7089), ("Banks", 0.1361),
                ("Diversified Financial Services", 0.0304), ("Agencies", 0.0285),
                ("Pharmaceuticals", 0.0253), ("ABCP / Asset-Backed", 0.0222),
                ("Utilities", 0.0190), ("Auto Manufacturers", 0.0139),
                ("Supranational", 0.0095), ("Other", 0.0062),
            ]),
            "lvnav_stability": [],
        },
        "offshore": {
            "kpis": {
                "total_portfolio_usd": 2_408_920_000.0,
                "book_yield_pct": 4.48,
                "yield_windows": {
                    "today": {"yield_pct": 4.48, "period_label": "Today · annualized", "preliminary_applicable": True, "benchmarks": _make_benchmarks(4.48, 0.0)},
                    "mtd": {"yield_pct": 4.52, "period_label": "MTD (Dec 1–18) · annualized", "preliminary_applicable": False, "benchmarks": _make_benchmarks(4.52, 0.02)},
                    "ytd": {"yield_pct": 4.86, "period_label": "YTD 2026 · annualized", "preliminary_applicable": False, "benchmarks": _make_benchmarks(4.86, 0.31)},
                },
                "benchmarks": _make_benchmarks(4.48),
                "composition": [
                    {"label": "LVNAVs", "usd": 1_931_920_000.0},
                    {"label": "Term CP", "usd": 477_000_000.0},
                ],
                "wam_days": 47.3,
                "wal_days": 65.0,
                "wam_breakdown": [
                    {"label": "Term CP WAM", "wam_days": 68.0},
                    {"label": "LVNAV WAM", "wam_days": 38.0},
                ],
            },
            "maturity_ladder": ladder_offshore,
            "blotter": {
                "as_of": "2026-12-18",
                "executed_count": 2,
                "pending_count": 1,
                "executed_usd": 95_000_000.0,
                "income_today_vs_budget": {
                    "actual_usd": 650_000.0,
                    "budget_usd": 620_000.0,
                    "variance_usd": 30_000.0,
                    "pct_of_budget": 104.8,
                    "annualized_yield_pct": 4.48,
                    "mtd_actual_usd": 17_100_000.0,
                    "mtd_budget_usd": 16_500_000.0,
                    "mtd_pct_of_budget": 103.6,
                    "annual_budget_usd": 400_000_000.0,
                    "budget_basis": "rate_curve_x_projected_avg_balance",
                    "coverage": "all_in_sweep_gov_mmf_lvnav_cp",
                },
                "trades": [t for t in blotter_trades if t["account"] == "4ZTI"],
            },
            "waterfall": wf_offshore,
            "industry_breakdown": _make_industry_breakdown(2_408_920_000.0, [
                ("LVNAV Funds Look-Through", 0.4608), ("Banks", 0.2304),
                ("Diversified Financial Services", 0.0892), ("ABCP / Asset-Backed", 0.0613),
                ("Auto Manufacturers", 0.0529), ("Pharmaceuticals", 0.0368),
                ("Utilities", 0.0270), ("Supranational", 0.0172),
                ("Agencies", 0.0122), ("Other", 0.0122),
            ]),
            "lvnav_stability": lvnav_rows,
        },
    }

    payload = build_executive_payload(
        as_of="2026-12-18",
        daily_master_total_cash_usd=dm_total,
        scopes_input=scopes_input,
        market_policy=mp_payload,
        bank_exposure=bank_payload,
        cashflow_table=cf_payload,
        synthetic=True,
        last_updated="2026-12-18T10:42:00-05:00",
        today_status="preliminary",
        lock_time="12:05",
    )
    errs = validate_payload(payload)
    if errs:
        raise ValueError(f"Default sample failed validation: {errs}")
    SAMPLE_PATH.write_text(json.dumps(_json_safe(payload), indent=2) + "\n", encoding="utf-8")
    return payload


def build_generic_keys_sample() -> Dict[str, Any]:
    """Section 10 proof: 15 generic flow keys (flow_01..flow_15) + custom entity_labels."""
    base = json.loads(SAMPLE_PATH.read_text(encoding="utf-8"))
    generic_flows = [
        {
            "key": f"flow_{i:02d}",
            "label": f"Generic Flow {i:02d}",
            "amount": round((25.0 if i % 2 == 1 else -18.5) + i * 0.5, 1),
            "stage": 1 if i <= 7 else 2,
        }
        for i in range(1, 16)
    ]
    base["meta"]["entity_labels"] = {
        "combined": "All Books",
        "onshore": "Entity A (4ZT2)",
        "offshore": "Entity B (4ZTI)",
    }
    for s in ("combined", "onshore", "offshore"):
        base["scopes"][s]["waterfall"] = _make_waterfall(4000.0, generic_flows)
    errs = validate_payload(base)
    if errs:
        raise ValueError(f"Generic keys sample failed validation: {errs}")
    GENERIC_SAMPLE_PATH.write_text(json.dumps(_json_safe(base), indent=2) + "\n", encoding="utf-8")
    return base


def build_awaiting_source_sample() -> Dict[str, Any]:
    """G5 synthetic sample with awaiting-source nulls (benchmarks, wal_days, budget)."""
    base = json.loads(SAMPLE_PATH.read_text(encoding="utf-8"))
    for s in ("combined", "onshore", "offshore"):
        sc = base["scopes"][s]
        kpis = sc["kpis"]
        kpis["wal_days"] = None
        kpis.pop("wam_breakdown", None)
        kpis.pop("composition", None)
        for bname in list(kpis["benchmarks"].keys()):
            kpis["benchmarks"][bname] = {
                "rate_pct": None,
                "spread_bps": None,
                "status": "awaiting_source",
            }
        yw = kpis.get("yield_windows") or {}
        for wk in ("today", "mtd", "ytd"):
            if isinstance(yw.get(wk), dict):
                yw[wk].pop("benchmarks", None)
        inc = sc["blotter"].get("income_today_vs_budget")
        if isinstance(inc, dict):
            inc["budget_usd"] = None
            inc["annual_budget_usd"] = None
            inc["variance_usd"] = None
            inc["pct_of_budget"] = None
            inc["mtd_budget_usd"] = None
            inc["mtd_pct_of_budget"] = None
        for bkt in sc.get("maturity_ladder", {}).get("buckets") or []:
            bkt.pop("tier1_cp_usd", None)
            bkt.pop("tier2_cp_usd", None)
            bkt.pop("avg_yield_pct", None)
        for lv in sc.get("lvnav_stability") or []:
            lv.pop("history", None)
        for rbk in sc.get("rate_sensitivity_100bp", {}).get("by_bucket") or []:
            rbk.pop("impact_minus_100bp_usd", None)
    errs = validate_payload(base)
    if errs:
        raise ValueError(f"Awaiting-source sample failed validation: {errs}")
    AWAITING_SOURCE_SAMPLE_PATH.write_text(json.dumps(_json_safe(base), indent=2) + "\n", encoding="utf-8")
    return base


if __name__ == "__main__":
    p = build_default_sample()
    g = build_generic_keys_sample()
    a = build_awaiting_source_sample()
    print(f"Wrote {SAMPLE_PATH.name} (Tier1 cap={p['compliance_rules']['tier1_cap_usd']:,.0f}, exceptions={len(p['scopes']['combined']['exceptions'])})")
    print(f"Wrote {GENERIC_SAMPLE_PATH.name} (generic flow keys={len(g['scopes']['combined']['waterfall']['flow_keys'])})")
    print(f"Wrote {AWAITING_SOURCE_SAMPLE_PATH.name} (validate_payload={validate_payload(a)})")
