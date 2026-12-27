"""BlackRock ICS US Dollar Liquidity Fund - daily line-by-line holdings CSV (public)."""

from __future__ import annotations

import csv
import io
import re
from typing import Any, Dict, List, Tuple

from .common import num, parse_date_any, pct

FUND_ID = "blackrock_ics_usd"
URL = (
    "https://www.blackrock.com/cash/en-gb/products/349918/fund/"
    "1464253357814.ajax?fileType=csv&fileName=holdings&dataType=fund"
)

REPO_TYPES = {"government agency repurchase agreement", "treasury repurchase agreement"}

ISSUER_ALIASES = [
    (r"^WELLS FARGO", "WELLS FARGO"),
    (r"^J\.?P\.? ?MORGAN", "JPMORGAN CHASE"),
    (r"^BOFA SECURITIES|BANK OF AMERICA", "BANK OF AMERICA"),
    (r"^CITIGROUP", "CITIGROUP"),
    (r"^BNP PARIBAS", "BNP PARIBAS"),
    (r"^ROYAL BANK OF CANADA", "ROYAL BANK OF CANADA"),
    (r"^CREDIT AGRICOLE", "CREDIT AGRICOLE"),
    (r"^TD SECURITIES|TORONTO-DOMINION", "TORONTO-DOMINION BANK"),
    (r"^OVERSEA[- ]CHINESE BANKING", "OVERSEA-CHINESE BANKING CORPORATION"),
    (r"^ING (BANK|US FUNDING)", "ING BANK"),
    (r"^UBS AG", "UBS"),
    (r"^FIRST ABU DHABI BANK", "FIRST ABU DHABI BANK"),
    (r"^KOREA DEVELOPMENT BANK", "KOREA DEVELOPMENT BANK"),
    (r"^AUSTRALIA AND NEW ZEALAND|^ANZ BANK", "ANZ"),
    (r"^CANADIAN IMPERIAL", "CANADIAN IMPERIAL BANK OF COMMERCE"),
    (r"^SKANDINAVISKA ENSKILDA", "SKANDINAVISKA ENSKILDA BANKEN"),
    (r"^ERSTE", "ERSTE GROUP BANK"),
]

# Industry display buckets used by the Industry view (look-through).
IND_BANKS = "Banks"
IND_SAS = "Sovereign / Agency / Supranational"
IND_ABCP = "Asset-Backed CP"
IND_CORP = "Corporates"


def normalize_issuer(desc: str) -> str:
    """Clean a BlackRock position description into an issuer / counterparty name."""
    s = desc.replace("\xa0", " ").strip()
    s = re.sub(r"^TRI-PARTY\s+", "", s, flags=re.I)
    s = re.sub(r"\s+(MTN|144A|RegS)\b.*$", "", s, flags=re.I)
    s = re.sub(r"\s*\((?:NEW|[A-Z ]*BRAN)$", "", s)  # truncated '(NEW' / '(NEW YORK BRAN'
    s = re.sub(r"\s*\([^)]*BRANCH\)", "", s)
    s = re.sub(r"\s*\(NEW YORK\)", "", s)
    s = s.replace("/THE", "").strip(" ,")
    for pat, name in ISSUER_ALIASES:
        if re.search(pat, s, flags=re.I):
            return name
    return s.upper()


def classify_line(desc: str, asset_type: str, overrides: List[Dict[str, str]]) -> Tuple[str, str]:
    """Return (bucket, category). Buckets: unsecured_bank, bank_repo, abcp, non_bank.

    overrides: rows of classify/issuer_overrides.csv (match, classification, category).
    """
    t = asset_type.strip().lower()
    up = desc.upper()
    if t in REPO_TYPES or "repurchase" in t:
        return "bank_repo", "repo_counterparty"
    if t == "asset backed commercial paper":
        return "abcp", "abcp_conduit"
    if t in ("certificate of deposit", "other instrument (time deposit)"):
        return "unsecured_bank", "bank_cd_td"
    for ov in overrides:
        if ov["match"].upper() in up:
            return "non_bank", ov.get("category") or "non_bank"
    if t == "financial company commercial paper":
        return "unsecured_bank", "bank_cp"
    return "non_bank", "sovereign_agency_corporate"


def industry_bucket(bucket: str, category: str) -> str:
    if bucket in ("unsecured_bank", "bank_repo"):
        return IND_BANKS
    if bucket == "abcp":
        return IND_ABCP
    if category == "corporate":
        return IND_CORP
    return IND_SAS


def parse_holdings_csv(text: str, overrides: List[Dict[str, str]]) -> Dict[str, Any]:
    rows = list(csv.reader(io.StringIO(text.lstrip("\ufeff"))))
    as_of = None
    for r in rows[:3]:
        if r and "as of" in r[0].lower():
            as_of = parse_date_any(r[1] if len(r) > 1 else r[0])
    hdr_idx = None
    for i, r in enumerate(rows[:10]):
        if r and r[0].strip().lower() == "position description":
            hdr_idx = i
            break
    if hdr_idx is None:
        raise ValueError("BlackRock CSV: header row 'Position Description,...' not found")
    hdr = [h.strip() for h in rows[hdr_idx]]
    i_desc, i_type, i_cost = hdr.index("Position Description"), hdr.index("Asset Type"), hdr.index("Amortized Cost")
    lines = []
    for r in rows[hdr_idx + 1:]:
        if len(r) <= max(i_desc, i_type, i_cost):
            continue
        desc = r[i_desc].replace("\xa0", " ").strip()
        if not desc:
            continue
        try:
            cost = num(r[i_cost])
        except ValueError:
            continue
        lines.append((desc, r[i_type].strip(), cost))
    if not lines:
        raise ValueError("BlackRock CSV: no holdings lines parsed")
    total = sum(c for _, _, c in lines)
    buckets = {"unsecured_bank": 0.0, "bank_repo": 0.0, "abcp": 0.0, "non_bank": 0.0}
    detail: Dict[str, float] = {}
    by_type: Dict[str, float] = {}
    industry: Dict[str, float] = {}
    issuers: Dict[str, Dict[str, Any]] = {}
    for desc, typ, cost in lines:
        bucket, cat = classify_line(desc, typ, overrides)
        buckets[bucket] += cost
        detail[cat] = detail.get(cat, 0.0) + cost
        by_type[typ] = by_type.get(typ, 0.0) + cost
        ib = industry_bucket(bucket, cat)
        industry[ib] = industry.get(ib, 0.0) + cost
        name = normalize_issuer(desc)
        rec = issuers.setdefault(name, {"issuer": name, "amount": 0.0, "unsecured_bank": 0.0,
                                        "bank_repo": 0.0, "abcp": 0.0, "non_bank": 0.0})
        rec["amount"] += cost
        rec[bucket] += cost

    def issuer_row(x):
        return {
            "issuer": x["issuer"],
            "weight_pct": pct(x["amount"], total),
            "unsecured_bank_pct": pct(x["unsecured_bank"], total),
            "bank_repo_pct": pct(x["bank_repo"], total),
            "abcp_pct": pct(x["abcp"], total),
            "non_bank_pct": pct(x["non_bank"], total),
        }

    ordered = sorted(issuers.values(), key=lambda x: -x["amount"])
    top_issuers = [dict(issuer_row(x), amount=round(x["amount"], 2)) for x in ordered[:25]]
    bank_issuers = sorted((x for x in issuers.values() if x["unsecured_bank"] > 0 or x["bank_repo"] > 0),
                          key=lambda x: -(x["unsecured_bank"] + x["bank_repo"]))
    return {
        "holdings_as_of": as_of,
        "line_count": len(lines),
        "total_amortized_cost": round(total, 2),
        "unsecured_bank_pct": pct(buckets["unsecured_bank"], total),
        "bank_repo_pct": pct(buckets["bank_repo"], total),
        "abcp_pct": pct(buckets["abcp"], total),
        "non_bank_pct": pct(buckets["non_bank"], total),
        "breakdown_pct": {k: pct(v, total) for k, v in sorted(detail.items())},
        "asset_type_pct": {k: pct(v, total) for k, v in sorted(by_type.items(), key=lambda kv: -kv[1])},
        "industry_pct": {k: pct(v, total) for k, v in sorted(industry.items(), key=lambda kv: -kv[1])},
        "top_issuers": top_issuers,
        "issuer_weights": [issuer_row(x) for x in ordered],
        "bank_issuer_weights": [{
            "issuer": x["issuer"],
            "unsecured_bank_pct": pct(x["unsecured_bank"], total),
            "bank_repo_pct": pct(x["bank_repo"], total),
        } for x in bank_issuers],
    }
