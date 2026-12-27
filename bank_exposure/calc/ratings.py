"""Short-term rating distribution (Moody's / S&P) and derived Tier 1 / Tier 2 split.

Tier rules (informational):
* Tier 1  = rated A-1 / P-1 or better by BOTH Moody's and S&P (A-1+ counts as better than A-1).
* Tier 2  = rated by both, not Tier 1, and at least A-2 / P-2 by both (i.e. the lower of the two
            ratings is second tier).
* Below Tier 2 = A-3 / P-3 or lower by either agency.
* Unrated / incomplete = NR, missing, or rated by only one agency (listed for review).
Tier 2 combined cap reference: 5% of portfolio.
"""

from __future__ import annotations

import re
from typing import Any, Dict, Optional

from .common import SCOPES, in_scope

MOODYS_ORDER = ["P-1", "P-2", "P-3", "NR"]
SP_ORDER = ["A-1+", "A-1", "A-2", "A-3", "NR"]
TIER2_COMBINED_CAP_PCT = 5.0


def norm_moodys(v: Any) -> str:
    s = re.sub(r"[^A-Z0-9]", "", str(v or "").upper())
    m = re.match(r"^P(\d)", s)
    if m and m.group(1) in "123":
        return "P-" + m.group(1)
    return "NR"


def norm_sp(v: Any) -> str:
    s = re.sub(r"[^A-Z0-9+]", "", str(v or "").upper())
    if s.startswith("A1+"):
        return "A-1+"
    m = re.match(r"^A(\d)", s)
    if m and m.group(1) in "123":
        return "A-" + m.group(1)
    return "NR"


def derive_tier(moodys: str, sp: str) -> str:
    m = {"P-1": 1, "P-2": 2, "P-3": 3}.get(moodys)
    s = {"A-1+": 1, "A-1": 1, "A-2": 2, "A-3": 3}.get(sp)
    if m == 3 or s == 3:
        return "Below Tier 2"
    if m is None or s is None:
        return "Unrated / incomplete"
    return "Tier 1" if max(m, s) == 1 else "Tier 2"


def compute_ratings(prep: Dict[str, Any]) -> Dict[str, Any]:
    out: Dict[str, Any] = {"scopes": {}, "tier2_combined_cap_pct": TIER2_COMBINED_CAP_PCT,
                           "basis": "Direct CP holdings (market value). Money market / LVNAV fund balances are excluded."}
    for scope in SCOPES:
        cp = [r for r in prep["cp"] if in_scope(r["account"], scope)]
        funds = [f for f in prep["funds"] if in_scope(f["account"], scope)]
        cp_total = sum(r["mv"] for r in cp)
        portfolio = cp_total + sum(f["balance"] for f in funds)
        mo = {k: 0.0 for k in MOODYS_ORDER}
        sp = {k: 0.0 for k in SP_ORDER}
        tiers = {k: 0.0 for k in ("Tier 1", "Tier 2", "Below Tier 2", "Unrated / incomplete")}
        tier2_names: Dict[str, float] = {}
        review = []
        for r in cp:
            m, s = norm_moodys(r.get("moodys")), norm_sp(r.get("sp"))
            mo[m] += r["mv"]
            sp[s] += r["mv"]
            t = derive_tier(m, s)
            tiers[t] += r["mv"]
            if t == "Tier 2":
                tier2_names[r["parent_name"]] = tier2_names.get(r["parent_name"], 0.0) + r["mv"]
            if t in ("Below Tier 2", "Unrated / incomplete"):
                review.append({"name": r["parent_name"], "ticker": r.get("ticker"), "account": r["account"],
                               "moodys": m, "sp": s, "tier": t, "amount": round(r["mv"], 2)})

        def dist(d, denom):
            return [{"rating": k, "amount": round(v, 2), "pct_of_cp": round(100.0 * v / denom, 4) if denom else None}
                    for k, v in d.items()]

        t2_pct_port = round(100.0 * tiers["Tier 2"] / portfolio, 4) if portfolio else None
        out["scopes"][scope] = {
            "cp_total": round(cp_total, 2),
            "portfolio_total": round(portfolio, 2),
            "moodys": dist(mo, cp_total),
            "sp": dist(sp, cp_total),
            "tiers": [{"tier": k, "amount": round(v, 2),
                        "pct_of_cp": round(100.0 * v / cp_total, 4) if cp_total else None,
                        "pct_of_portfolio": round(100.0 * v / portfolio, 4) if portfolio else None}
                       for k, v in tiers.items()],
            "tier2_pct_of_portfolio": t2_pct_port,
            "tier2_headroom_pct": round(TIER2_COMBINED_CAP_PCT - t2_pct_port, 4) if t2_pct_port is not None else None,
            "tier2_by_issuer": [{"name": k, "amount": round(v, 2)} for k, v in sorted(tier2_names.items(), key=lambda kv: -kv[1])],
            "review": review,
            "has_ratings": any(norm_moodys(r.get("moodys")) != "NR" or norm_sp(r.get("sp")) != "NR" for r in cp),
        }
    return out
