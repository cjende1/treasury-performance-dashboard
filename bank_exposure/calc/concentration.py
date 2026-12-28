"""Counterparty concentration: top issuers by market value, rolled up to parent (FullPCname).

Two views per scope:
* direct       - direct CP holdings (+ SSB DIR if treated as a State Street Bank deposit)
* lookthrough  - direct + BlackRock ICS line-level look-through (balance x issuer weight).
                 State Street / JPM publish sector data only, so they cannot be allocated to issuers;
                 their balances are shown as fund-level lines for reference (not ranked as issuers).

Reference caps (informational only):
* Tier 1 issuer cap line: 3% of portfolio
* Tier 2 per-issuer cap: $25M
"""

from __future__ import annotations

import re
from typing import Any, Dict, List

from .common import SCOPES, in_scope
from .ratings import derive_tier, norm_moodys, norm_sp

TIER1_ISSUER_CAP_PCT = 3.0
TIER1_BUFFER_USD = 10_000_000.0
TIER2_ISSUER_CAP_USD = 25_000_000.0
TOP_N = 10

_STRIP = r"\b(INC|CORP|CORPORATION|CO|COMPANY|LTD|LIMITED|PLC|LLC|SA|NV|AG|AB|THE|GROUP|HOLDINGS|NA|N A)\b"


def parent_key(name: str) -> str:
    s = re.sub(r"[^A-Z0-9 ]", " ", str(name or "").upper())
    s = re.sub(_STRIP, " ", s)
    return re.sub(r"\s+", " ", s).strip() or str(name or "").upper()


def _worst_tier(tiers: List[str]) -> str:
    order = ["Below Tier 2", "Tier 2", "Unrated / incomplete", "Tier 1"]
    for t in order:
        if t in tiers:
            return t
    return "Unknown"


def compute_concentration(prep: Dict[str, Any], lookthrough: Dict[str, Any]) -> Dict[str, Any]:
    funds_lt = lookthrough.get("funds", lookthrough)
    out: Dict[str, Any] = {"direct": {}, "lookthrough": {},
                           "caps": {"tier1_issuer_cap_pct": TIER1_ISSUER_CAP_PCT,
                                    "tier1_buffer_usd": TIER1_BUFFER_USD,
                                    "tier2_issuer_cap_usd": TIER2_ISSUER_CAP_USD,
                                    "note": "Reference lines only - informational, not a compliance check."}}
    combined_total = sum(r["mv"] for r in prep["cp"]) + sum(f["balance"] for f in prep["funds"])
    tier1_cap_usd = round(max(0.0, combined_total * TIER1_ISSUER_CAP_PCT / 100.0 - TIER1_BUFFER_USD), 2)
    for scope in SCOPES:
        cp = [r for r in prep["cp"] if in_scope(r["account"], scope)]
        funds = [f for f in prep["funds"] if in_scope(f["account"], scope)]
        total = sum(r["mv"] for r in cp) + sum(f["balance"] for f in funds)

        base: Dict[str, Dict[str, Any]] = {}

        def add(name: str, direct: float = 0.0, lt_amt: float = 0.0, tier: str = None, cls: str = None, acct: str = None):
            k = parent_key(name)
            e = base.setdefault(k, {"name": name, "direct": 0.0, "lookthrough": 0.0, "tiers": [], "classes": set(),
                                    "accounts": set()})
            e["direct"] += direct
            e["lookthrough"] += lt_amt
            if tier:
                e["tiers"].append(tier)
            if cls:
                e["classes"].add(cls)
            if acct:
                e["accounts"].add(acct)

        for r in cp:
            t = derive_tier(norm_moodys(r.get("moodys")), norm_sp(r.get("sp")))
            add(r["parent_name"], direct=r["mv"], tier=t, cls=r["classification"], acct=r["account"])
        fund_lines = []
        for f in funds:
            if f.get("treatment") == "bank_deposit":
                add("STATE STREET BANK (direct deposit)", direct=f["balance"], cls="bank", acct=f["account"])
                continue
            lt = funds_lt.get(f.get("fund_id") or "", {})
            fund_lines.append({"name": (lt.get("short_name") if lt else None) or f["fund_label"],
                               "fund_label": f["fund_label"], "account": f["account"], "balance": round(f["balance"], 2),
                               "pct_of_portfolio": round(100.0 * f["balance"] / total, 4) if total else None,
                               "method": lt.get("method") if lt else "no_lookthrough"})
            if lt and lt.get("method") == "line_level":
                for iw in lt.get("issuer_weights", []) or []:
                    add(iw["issuer"], lt_amt=f["balance"] * iw["weight_pct"] / 100.0)

        def rows(include_lt: bool) -> List[Dict[str, Any]]:
            res = []
            for e in base.values():
                amt = e["direct"] + (e["lookthrough"] if include_lt else 0.0)
                if amt <= 0:
                    continue
                tier = _worst_tier(e["tiers"]) if e["tiers"] else "Unknown"
                pct = 100.0 * amt / total if total else None
                cap_pct = None
                if tier == "Tier 1" and tier1_cap_usd > 0:
                    cap_pct = round(100.0 * amt / tier1_cap_usd, 2)
                elif tier == "Tier 2":
                    cap_pct = round(100.0 * amt / TIER2_ISSUER_CAP_USD, 2)
                res.append({
                    "name": e["name"], "direct": round(e["direct"], 2),
                    "lookthrough": round(e["lookthrough"], 2) if include_lt else 0.0,
                    "amount": round(amt, 2), "pct_of_portfolio": round(pct, 4) if pct is not None else None,
                    "tier": tier, "classification": "bank" if "bank" in e["classes"] else (
                        sorted(e["classes"])[0] if e["classes"] else "lookthrough"),
                    "accounts": sorted(e["accounts"]),
                    "cap_reference": ("3% of total cash - $10M buffer" if tier == "Tier 1" else "$25M" if tier == "Tier 2" else None),
                    "cap_used_pct": cap_pct,
                })
            res.sort(key=lambda x: -x["amount"])
            return res[:TOP_N]

        out["direct"][scope] = {"portfolio_total": round(total, 2), "top": rows(False),
                                "tier1_cap_usd": tier1_cap_usd}
        out["lookthrough"][scope] = {"portfolio_total": round(total, 2), "top": rows(True),
                                     "tier1_cap_usd": tier1_cap_usd,
                                     "fund_lines": fund_lines}
    return out
