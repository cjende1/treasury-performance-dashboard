"""Direct + indirect bank exposure calculation (per scope: combined / onshore / offshore)."""

from __future__ import annotations

import datetime as dt
from typing import Any, Dict, List, Optional

from ..ingest.blotter_funds import OFFSHORE, ONSHORE
from .common import SCOPES, in_scope

MONTH_ABBR = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def fmt_asof(iso: Optional[str]) -> str:
    if not iso:
        return "n/a"
    try:
        d = dt.date.fromisoformat(iso)
        return f"{d.day:02d}-{MONTH_ABBR[d.month - 1]}-{d.year}"
    except ValueError:
        return str(iso)


def _r(v: float) -> float:
    return round(float(v), 2)


def _p(part: float, total: float) -> Optional[float]:
    return round(100.0 * part / total, 4) if total else None


def fund_display(fid: Optional[str], label: str, lookthrough: Dict[str, Any]) -> str:
    f = lookthrough.get(fid or "", {})
    return f.get("short_name") or label


def compute_bank_exposure(prep: Dict[str, Any], lookthrough: Dict[str, Any], fund_map: Dict[str, Any],
                         top_n: int = 15) -> Dict[str, Any]:
    funds_lt = lookthrough.get("funds", lookthrough)
    scopes: Dict[str, Any] = {}
    for scope in SCOPES:
        cp = [r for r in prep["cp"] if in_scope(r["account"], scope)]
        funds = [f for f in prep["funds"] if in_scope(f["account"], scope)]
        cp_total = sum(r["mv"] for r in cp)
        fund_total = sum(f["balance"] for f in funds)
        portfolio = cp_total + fund_total

        direct = sum(r["mv"] for r in cp if r["classification"] == "bank")
        direct_abcp = sum(r["mv"] for r in cp if r["classification"] == "abcp")
        unmapped = sum(r["mv"] for r in cp if r["classification"] == "unmapped")
        deposits = 0.0

        by_fund: List[Dict[str, Any]] = []
        indirect = repo = abcp_lt = 0.0
        names: Dict[str, Dict[str, Any]] = {}

        def add_name(name: str, direct_amt: float = 0.0, lt_amt: float = 0.0, repo_amt: float = 0.0, src: str = ""):
            key = name.upper()
            n = names.setdefault(key, {"name": name, "direct": 0.0, "lookthrough": 0.0, "bank_repo": 0.0, "sources": []})
            n["direct"] += direct_amt
            n["lookthrough"] += lt_amt
            n["bank_repo"] += repo_amt
            if src and src not in n["sources"]:
                n["sources"].append(src)

        for r in cp:
            if r["classification"] == "bank":
                add_name(r["parent_name"], direct_amt=r["mv"], src="direct")

        for f in funds:
            fid = f.get("fund_id")
            lt = funds_lt.get(fid or "", {}) if fid else {}
            row = {
                "account": f["account"],
                "fund_label": f["fund_label"],
                "fund_id": fid,
                "name": fund_display(fid, f["fund_label"], funds_lt),
                "balance": _r(f["balance"]),
                "treatment": f.get("treatment", "fund"),
            }
            if f.get("treatment") == "bank_deposit":
                deposits += f["balance"]
                row.update({"method": "bank_deposit", "unsecured_bank_pct": 100.0, "bank_repo_pct": 0.0,
                            "abcp_pct": 0.0, "non_bank_pct": 0.0, "indirect_unsecured": 0.0,
                            "direct_deposit": _r(f["balance"]), "bank_repo": 0.0, "abcp": 0.0,
                            "holdings_as_of": None, "stale": False})
                add_name("STATE STREET BANK (direct deposit)", direct_amt=f["balance"], src="SSB DIR deposit")
            elif fid and lt and lt.get("unsecured_bank_pct") is not None:
                ub = f["balance"] * lt["unsecured_bank_pct"] / 100.0
                rp = f["balance"] * (lt.get("bank_repo_pct") or 0.0) / 100.0
                ab = f["balance"] * (lt.get("abcp_pct") or 0.0) / 100.0
                indirect += ub
                repo += rp
                abcp_lt += ab
                row.update({
                    "method": lt.get("method"),
                    "unsecured_bank_pct": lt.get("unsecured_bank_pct"),
                    "bank_repo_pct": lt.get("bank_repo_pct"),
                    "abcp_pct": lt.get("abcp_pct"),
                    "non_bank_pct": lt.get("non_bank_pct"),
                    "indirect_unsecured": _r(ub), "bank_repo": _r(rp), "abcp": _r(ab),
                    "non_bank": _r(f["balance"] - ub - rp - ab),
                    "holdings_as_of": lt.get("holdings_as_of"), "stale": bool(lt.get("stale")),
                })
                for bi in lt.get("bank_issuer_weights", []) or []:
                    add_name(bi["issuer"], lt_amt=f["balance"] * bi["unsecured_bank_pct"] / 100.0,
                             repo_amt=f["balance"] * bi["bank_repo_pct"] / 100.0,
                             src=f"{lt.get('short_name', fid)} look-through")
            else:
                row.update({"method": "no_lookthrough", "unsecured_bank_pct": None, "indirect_unsecured": 0.0,
                            "bank_repo": 0.0, "abcp": 0.0, "holdings_as_of": None, "stale": False})
            by_fund.append(row)

        direct_total = direct + deposits
        total_bank = direct_total + indirect
        top = sorted(names.values(), key=lambda n: -(n["direct"] + n["lookthrough"]))[:top_n]
        top_banks = [{
            "name": n["name"], "direct": _r(n["direct"]), "lookthrough": _r(n["lookthrough"]),
            "total": _r(n["direct"] + n["lookthrough"]), "bank_repo": _r(n["bank_repo"]),
            "pct_of_portfolio": _p(n["direct"] + n["lookthrough"], portfolio), "sources": n["sources"],
        } for n in top]

        scopes[scope] = {
            "portfolio_total": _r(portfolio),
            "cp_total": _r(cp_total),
            "fund_total": _r(fund_total),
            "direct_unsecured_bank": _r(direct_total),
            "direct_cp_bank": _r(direct),
            "direct_bank_deposits": _r(deposits),
            "indirect_unsecured_bank": _r(indirect),
            "total_bank_exposure": _r(total_bank),
            "total_bank_exposure_pct": _p(total_bank, portfolio),
            "direct_pct": _p(direct_total, portfolio),
            "indirect_pct": _p(indirect, portfolio),
            "bank_repo": _r(repo),
            "bank_repo_pct": _p(repo, portfolio),
            "total_incl_repo": _r(total_bank + repo),
            "total_incl_repo_pct": _p(total_bank + repo, portfolio),
            "abcp": _r(direct_abcp + abcp_lt),
            "unmapped_direct": _r(unmapped),
            "by_fund": by_fund,
            "top_banks": top_banks,
        }

    # classification detail (direct holdings, all scopes)
    detail: Dict[str, Dict[str, Any]] = {}
    for r in prep["cp"]:
        key = (r["parent_name"], r["account"])
        d = detail.setdefault(key, {"name": r["parent_name"], "account": r["account"], "tickers": [],
                                    "amount": 0.0, "classification": r["classification"], "source": r["source"],
                                    "industry_group": r.get("industry_group", ""),
                                    "industry_subgroup": r.get("industry_subgroup", ""), "detail": r.get("detail", "")})
        d["amount"] += r["mv"]
        if r.get("ticker") and r["ticker"] not in d["tickers"]:
            d["tickers"].append(r["ticker"])
    classification = sorted(detail.values(), key=lambda d: -d["amount"])
    for d in classification:
        d["amount"] = _r(d["amount"])
    unmapped = [{"name": d["name"], "tickers": d["tickers"], "account": d["account"], "amount": d["amount"]}
                for d in classification if d["classification"] == "unmapped"]

    # footnotes
    parts, stale = [], []
    for fid in ("blackrock_ics_usd", "state_street_usd_lvnav", "jpm_usd_lvnav"):
        lt = funds_lt.get(fid, {})
        meth = "line-level" if lt.get("method") == "line_level" else "sector estimate"
        s = f"{lt.get('short_name', fid)} holdings as of {fmt_asof(lt.get('holdings_as_of'))} ({meth})"
        if lt.get("stale") or lt.get("unsecured_bank_pct") is None:
            s += " [STALE]"
            stale.append(fid)
        parts.append(s)
    return {
        "scopes": scopes,
        "classification": classification,
        "unmapped": unmapped,
        "footnotes": {"text": " · ".join(parts), "stale_funds": stale},
    }
