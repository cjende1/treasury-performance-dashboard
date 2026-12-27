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


def _make_benchmarks(book_yield: float) -> Dict[str, Dict[str, float]]:
    rates = {
        "SOFR−5bps": 4.28,
        "DCPF3M": 4.39,
        "DTB3": 4.24,
        "4ZTI Sleeve Blend": 4.35,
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
        {"time": "11:30 ET", "account": "4ZTI", "side": "BUY", "issuer": "Synthetic Meridian Capital", "tenor_days": 77, "amount_usd": 35_000_000.0, "rate_pct": 4.51, "status": "PLANNED"},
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

    lvnav_rows = [
        {"fund_name": "BlackRock ICS USD Liquidity LVNAV", "account": "4ZTI", "balance_usd": 880_000_000.0, "mtm_nav": 1.0002, "wam_days": 41, "wal_days": 58},
        {"fund_name": "State Street USD Liquidity LVNAV", "account": "4ZTI", "balance_usd": 760_000_000.0, "mtm_nav": 0.9999, "wam_days": 38, "wal_days": 54},
        {"fund_name": "JPM USD Liquidity LVNAV", "account": "4ZTI", "balance_usd": 690_000_000.0, "mtm_nav": 0.9989, "wam_days": 35, "wal_days": 51},
    ]

    scopes_input = {
        "combined": {
            "kpis": {
                "total_portfolio_usd": 4_203_920_000.0,
                "book_yield_pct": 4.43,
                "benchmarks": _make_benchmarks(4.43),
                "wam_days": 39.2,
                "wal_days": 52.6,
            },
            "maturity_ladder": ladder_combined,
            "blotter": {
                "as_of": "2026-12-18",
                "executed_count": 3,
                "planned_count": 4,
                "executed_usd": 155_000_000.0,
                "planned_usd": 190_000_000.0,
                "trades": blotter_trades,
            },
            "waterfall": wf_combined,
            "lvnav_stability": lvnav_rows,
        },
        "onshore": {
            "kpis": {
                "total_portfolio_usd": 1_795_000_000.0,
                "book_yield_pct": 4.36,
                "benchmarks": _make_benchmarks(4.36),
                "wam_days": 28.4,
                "wal_days": 36.0,
            },
            "maturity_ladder": ladder_onshore,
            "blotter": {
                "as_of": "2026-12-18",
                "executed_count": 1,
                "planned_count": 1,
                "executed_usd": 60_000_000.0,
                "planned_usd": 60_000_000.0,
                "trades": [t for t in blotter_trades if t["account"] == "4ZT2"],
            },
            "waterfall": wf_onshore,
            "lvnav_stability": [],
        },
        "offshore": {
            "kpis": {
                "total_portfolio_usd": 2_408_920_000.0,
                "book_yield_pct": 4.48,
                "benchmarks": _make_benchmarks(4.48),
                "wam_days": 47.3,
                "wal_days": 65.0,
            },
            "maturity_ladder": ladder_offshore,
            "blotter": {
                "as_of": "2026-12-18",
                "executed_count": 2,
                "planned_count": 3,
                "executed_usd": 95_000_000.0,
                "planned_usd": 130_000_000.0,
                "trades": [t for t in blotter_trades if t["account"] == "4ZTI"],
            },
            "waterfall": wf_offshore,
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


if __name__ == "__main__":
    p = build_default_sample()
    g = build_generic_keys_sample()
    print(f"Wrote {SAMPLE_PATH.name} (Tier1 cap={p['compliance_rules']['tier1_cap_usd']:,.0f}, exceptions={len(p['scopes']['combined']['exceptions'])})")
    print(f"Wrote {GENERIC_SAMPLE_PATH.name} (generic flow keys={len(g['scopes']['combined']['waterfall']['flow_keys'])})")
