"""Sector-breakdown -> bank exposure estimate, shared by State Street and JPM (sector_estimate)."""

from __future__ import annotations

from typing import Any, Dict


def sector_bucket(name: str) -> str:
    n = name.lower()
    if "asset backed" in n or "asset-backed" in n or "collateral" in n:
        return "abcp"
    if "repo" in n or "repurchase" in n:
        return "repo"
    if "certificate" in n or "time deposit" in n:
        return "bank_deposit"
    if "non-financial" in n or "non financial" in n:
        return "corp_cp"
    if "financial co" in n or n.strip() == "commercial paper":
        return "financial_cp"
    if "corporate and bank notes" in n:
        return "corp_bank_notes"
    if n.strip() == "cash":
        return "cash"
    return "gov"


def estimate_from_sectors(fund_id: str, sectors: Dict[str, float], assumptions: Dict[str, Any]) -> Dict[str, Any]:
    total = sum(sectors.values())
    a = assumptions.get(fund_id, {})
    parts = {k: 0.0 for k in ("bank_deposit", "financial_cp", "corp_bank_notes", "corp_cp", "repo", "abcp", "gov", "cash")}
    for name, w in sectors.items():
        parts[sector_bucket(name)] += w
    if fund_id == "state_street_usd_lvnav":
        cp_share = float(a.get("bank_share_of_commercial_paper", 0.75))
        notes_share = float(a.get("bank_share_of_corporate_and_bank_notes", 0.5))
    else:
        cp_share = float(a.get("bank_share_of_financial_cp", 0.75))
        notes_share = 0.0
    repo_share = float(a.get("repo_bank_share", 1.0))
    bank_cp = parts["financial_cp"] * cp_share + parts["corp_bank_notes"] * notes_share
    unsecured = parts["bank_deposit"] + bank_cp
    repo = parts["repo"] * repo_share
    abcp = parts["abcp"]
    non_bank = total - unsecured - repo - abcp

    def p(v: float) -> float:
        return round(100.0 * v / total, 4) if total else 0.0

    # Industry display buckets (estimate): assumed bank shares -> Banks; the rest of financial CP ->
    # Diversified Financials; non-financial CP -> Corporates; government -> Sovereign/Agency/Supranational.
    industry = {
        "Banks": unsecured + repo,
        "Diversified Financials": (parts["financial_cp"] + parts["corp_bank_notes"]) - bank_cp,
        "Corporates": parts["corp_cp"],
        "Asset-Backed CP": abcp,
        "Sovereign / Agency / Supranational": parts["gov"],
        "Cash / Other": parts["cash"],
    }
    industry = {k: p(v) for k, v in industry.items() if v > 0}

    used = {"bank_share_of_cp": cp_share, "repo_bank_share": repo_share, "note": a.get("note", "")}
    if fund_id == "state_street_usd_lvnav":
        used["bank_share_of_corporate_and_bank_notes"] = notes_share
    return {
        "unsecured_bank_pct": p(unsecured),
        "bank_repo_pct": p(repo),
        "abcp_pct": p(abcp),
        "non_bank_pct": p(non_bank),
        "breakdown_pct": {
            "bank_cd_td": p(parts["bank_deposit"]),
            "bank_share_of_cp_assumed": p(bank_cp),
            "bank_repo": p(repo),
            "abcp_incl_collateralised": p(abcp),
        },
        "assumptions_used": used,
        "sectors_pct": sectors,
        "sector_total_pct": round(total, 4),
        "industry_pct": industry,
        "top_issuers": [],
        "issuer_weights": [],
        "bank_issuer_weights": [],
    }
