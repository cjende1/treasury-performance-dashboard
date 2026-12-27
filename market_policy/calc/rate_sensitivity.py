"""Rate sensitivity calculations for CP holdings and LVNAV/MMF funds.

Formula (Act/360 duration approximation):
    dollar_impact = -MV * (days_to_maturity / 360) * (shock_bps / 10_000)

For Commercial Paper (CP) held to maturity, a negative mark-to-market impact under
a rate hike is an OPPORTUNITY COST (locked-in yield vs. higher reinvestment rate),
not a realized accounting loss.
"""

from __future__ import annotations

from collections import defaultdict
from typing import Any, Dict, List, Optional, Tuple

from .breakeven import BreakevenAdapter, breakeven_rate

DEFAULT_SHOCKS_BPS = (-25, 25, 50, 100)


def dollar_impact(mv_usd: float, days_to_maturity: float, shock_bps: float) -> float:
    """Mark-to-market / opportunity-cost dollar impact for a parallel rate shift."""
    return round(-float(mv_usd) * (float(days_to_maturity) / 360.0) * (float(shock_bps) / 10000.0), 2)


def nav_drift_bps(wam_days: float, shock_bps: float) -> float:
    """Estimated LVNAV / MMF NAV drift in basis points for a parallel rate shift."""
    return round(-(float(wam_days) / 360.0) * float(shock_bps), 2)


def compute_scope_sensitivity(
    holdings: List[Dict[str, Any]],
    current_rate_pct: float,
    days_to_fomc: float,
    shocks_bps: Tuple[int, ...] = DEFAULT_SHOCKS_BPS,
    breakeven_adapter: Optional[BreakevenAdapter] = None,
) -> Dict[str, Any]:
    """Compute holding-level, parent-level, LVNAV, and portfolio rate sensitivities."""
    portfolio_mv = round(sum(h["mv_usd"] for h in holdings), 2)
    weighted_wam = (
        round(sum(h["mv_usd"] * h["days_to_maturity"] for h in holdings) / portfolio_mv, 1)
        if portfolio_mv > 0
        else 0.0
    )

    enriched: List[Dict[str, Any]] = []
    lvnav_rows: List[Dict[str, Any]] = []
    parent_buckets: Dict[str, Dict[str, Any]] = {}

    for h in holdings:
        impacts = {
            f"{'+' if s > 0 else ''}{s}bp": dollar_impact(h["mv_usd"], h["days_to_maturity"], s)
            for s in shocks_bps
        }
        be_25 = breakeven_rate(
            h,
            {"current_rate_pct": current_rate_pct, "days_to_fomc": days_to_fomc, "shock_bps": 25},
            adapter=breakeven_adapter,
        )
        be_50 = breakeven_rate(
            h,
            {"current_rate_pct": current_rate_pct, "days_to_fomc": days_to_fomc, "shock_bps": 50},
            adapter=breakeven_adapter,
        )
        row = {
            **h,
            "impacts": impacts,
            "impact_25bp": impacts.get("+25bp", dollar_impact(h["mv_usd"], h["days_to_maturity"], 25)),
            "impact_50bp": impacts.get("+50bp", dollar_impact(h["mv_usd"], h["days_to_maturity"], 50)),
            "impact_100bp": impacts.get("+100bp", dollar_impact(h["mv_usd"], h["days_to_maturity"], 100)),
            "breakeven_overnight_pct": be_25["breakeven_overnight_pct"],
            "cushion_25bp_bps": be_25["cushion_bps"],
            "cushion_50bp_bps": be_50["cushion_bps"],
            "breakeven_engine": be_25["engine"],
            "is_opportunity_cost": h.get("instrument_type") == "CP",
        }
        enriched.append(row)

        if h.get("instrument_type") == "LVNAV":
            lvnav_rows.append({
                "name": h["name"],
                "account": h["account"],
                "mv_usd": h["mv_usd"],
                "wam_days": h["days_to_maturity"],
                "nav_drift_25bp_bps": nav_drift_bps(h["days_to_maturity"], 25),
                "nav_drift_50bp_bps": nav_drift_bps(h["days_to_maturity"], 50),
                "nav_drift_100bp_bps": nav_drift_bps(h["days_to_maturity"], 100),
                "impact_25bp": row["impact_25bp"],
                "impact_50bp": row["impact_50bp"],
                "impact_100bp": row["impact_100bp"],
            })

        # Parent roll-up focuses on rate-sensitive term CP names (and also includes all parents)
        p = h["parent"]
        if p not in parent_buckets:
            parent_buckets[p] = {
                "parent": p,
                "instrument_types": set(),
                "accounts": set(),
                "mv_usd": 0.0,
                "weighted_days_num": 0.0,
                "weighted_yield_num": 0.0,
                "impacts": defaultdict(float),
                "holding_count": 0,
                "is_cp": False,
            }
        b = parent_buckets[p]
        b["instrument_types"].add(h["instrument_type"])
        b["accounts"].add(h["account"])
        b["mv_usd"] += h["mv_usd"]
        b["weighted_days_num"] += h["mv_usd"] * h["days_to_maturity"]
        b["weighted_yield_num"] += h["mv_usd"] * h["ask_yield_pct"]
        for k, v in impacts.items():
            b["impacts"][k] += v
        b["holding_count"] += 1
        if h["instrument_type"] == "CP":
            b["is_cp"] = True

    by_parent: List[Dict[str, Any]] = []
    for p, b in parent_buckets.items():
        mv = round(b["mv_usd"], 2)
        w_days = round(b["weighted_days_num"] / mv, 1) if mv > 0 else 0.0
        w_yld = round(b["weighted_yield_num"] / mv, 4) if mv > 0 else 0.0
        be = breakeven_rate(
            {"ask_yield_pct": w_yld, "days_to_maturity": w_days},
            {"current_rate_pct": current_rate_pct, "days_to_fomc": days_to_fomc, "shock_bps": 25},
            adapter=breakeven_adapter,
        )
        imp = {k: round(v, 2) for k, v in b["impacts"].items()}
        by_parent.append({
            "parent": p,
            "instrument_types": sorted(b["instrument_types"]),
            "accounts": sorted(b["accounts"]),
            "holding_count": b["holding_count"],
            "mv_usd": mv,
            "weighted_days": w_days,
            "weighted_yield_pct": w_yld,
            "impacts": imp,
            "impact_25bp": imp.get("+25bp", 0.0),
            "impact_50bp": imp.get("+50bp", 0.0),
            "impact_100bp": imp.get("+100bp", 0.0),
            "breakeven_overnight_pct": be["breakeven_overnight_pct"],
            "cushion_25bp_bps": be["cushion_bps"],
            "is_cp": b["is_cp"],
        })

    by_parent.sort(key=lambda r: abs(r["impact_25bp"]), reverse=True)
    enriched.sort(key=lambda r: abs(r["impact_25bp"]), reverse=True)

    # Top 3 rate-sensitive CP parent names (fall back to all parents if no CP in scope)
    cp_parents = [r for r in by_parent if r["is_cp"]]
    top3_source = cp_parents if cp_parents else by_parent
    top3_sensitive = top3_source[:3]

    portfolio_impacts = {
        f"{'+' if s > 0 else ''}{s}bp": round(sum(r["impacts"][f"{'+' if s > 0 else ''}{s}bp"] for r in enriched), 2)
        for s in shocks_bps
    }

    return {
        "portfolio_mv_usd": portfolio_mv,
        "weighted_wam_days": weighted_wam,
        "holding_count": len(enriched),
        "impacts": portfolio_impacts,
        "top3_sensitive": top3_sensitive,
        "by_parent": by_parent,
        "holdings": enriched,
        "lvnav_nav_drift": lvnav_rows,
    }
