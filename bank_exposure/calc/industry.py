"""Industry exposure: direct holdings by Bloomberg Industry Group (display buckets), plus an
optional LVNAV look-through view (BlackRock line-level; State Street / JPM sector estimate)."""

from __future__ import annotations

from typing import Any, Dict, List

from ..classify.classifier import BUCKET_MMF
from .common import SCOPES, in_scope

FIXED_ORDER = ["Banks", "Diversified Financials", "Sovereign / Agency / Supranational", "Asset-Backed CP",
               "Money Market Funds", "Cash / Other", "No look-through", "Unmapped"]


def _rows(buckets: Dict[str, float], total: float) -> List[Dict[str, Any]]:
    def order(k):
        return (FIXED_ORDER.index(k) if k in FIXED_ORDER else 1.5, -buckets[k])
    return [{"bucket": k, "amount": round(v, 2), "pct_of_portfolio": round(100.0 * v / total, 4) if total else None}
            for k, v in sorted(buckets.items(), key=lambda kv: order(kv[0])) if abs(v) > 0.005]


def compute_industry(prep: Dict[str, Any], lookthrough: Dict[str, Any]) -> Dict[str, Any]:
    funds_lt = lookthrough.get("funds", lookthrough)
    out: Dict[str, Any] = {"direct": {}, "lookthrough": {}}
    for scope in SCOPES:
        cp = [r for r in prep["cp"] if in_scope(r["account"], scope)]
        funds = [f for f in prep["funds"] if in_scope(f["account"], scope)]
        total = sum(r["mv"] for r in cp) + sum(f["balance"] for f in funds)

        direct: Dict[str, float] = {}
        groups: Dict[str, float] = {}
        for r in cp:
            b = r["industry_bucket"]
            direct[b] = direct.get(b, 0.0) + r["mv"]
            g = r.get("industry_group") or "(blank)"
            groups[g] = groups.get(g, 0.0) + r["mv"]
        for f in funds:
            if f.get("treatment") == "bank_deposit":
                direct["Banks"] = direct.get("Banks", 0.0) + f["balance"]
            else:
                direct[BUCKET_MMF] = direct.get(BUCKET_MMF, 0.0) + f["balance"]
        out["direct"][scope] = {
            "portfolio_total": round(total, 2),
            "buckets": _rows(direct, total),
            "by_industry_group": [{"industry_group": k, "amount": round(v, 2),
                                   "pct_of_portfolio": round(100.0 * v / total, 4) if total else None}
                                  for k, v in sorted(groups.items(), key=lambda kv: -kv[1])],
        }

        lt_b: Dict[str, float] = {}
        for r in cp:
            lt_b[r["industry_bucket"]] = lt_b.get(r["industry_bucket"], 0.0) + r["mv"]
        notes = []
        for f in funds:
            if f.get("treatment") == "bank_deposit":
                lt_b["Banks"] = lt_b.get("Banks", 0.0) + f["balance"]
                continue
            lt = funds_lt.get(f.get("fund_id") or "", {})
            ind = lt.get("industry_pct") if lt else None
            if ind:
                s = sum(ind.values()) or 100.0
                for k, v in ind.items():
                    lt_b[k] = lt_b.get(k, 0.0) + f["balance"] * v / s
                if lt.get("method") == "sector_estimate":
                    notes.append(f"{lt.get('short_name')}: sector estimate")
            else:
                lt_b["No look-through"] = lt_b.get("No look-through", 0.0) + f["balance"]
        out["lookthrough"][scope] = {"portfolio_total": round(total, 2), "buckets": _rows(lt_b, total),
                                     "notes": sorted(set(notes))}
    return out
