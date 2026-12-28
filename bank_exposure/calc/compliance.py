"""Compliance limits (direct holdings, parent roll-up via FullPCname).

Rules (config/limits.json):
* Tier 1 CP (A-1/P-1): daily per-issuer cap = tier1_issuer_cap_pct x total portfolio for that day
  - tier1_buffer_usd. If a Daily Master workbook is supplied, the daily cap is read from its
  Row 3 'Issuer Cap ($10mm Buffer)' (same approach as cp_maturity_ladder/ladder_engine.py
  load_daily_master_caps), carried forward from the latest date on or before as_of.
* Tier 2 CP (A-2/P-2): max $25M per issuer; max maturity 3 months (~92 days); combined Tier 2
  max = tier2 combined_cap_pct of total portfolio (5%, confirmed by Christian Dec 27, 2026).
* Direct bank CP limits per bank: loaded from direct_bank_limits_source if provided; otherwise
  reported as awaiting the source file.

Status: BREACH if exposure > limit; WARN if utilization >= warn_utilization; else PASS.
"""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from ..ingest.common import clean_str, parse_date_any, to_float
from .common import SCOPES, in_scope
from .bank_limits import evaluate_bank_limits
from .concentration import parent_key
from .ratings import derive_tier, norm_moodys, norm_sp

HERE = Path(__file__).resolve().parent.parent
LIMITS_PATH = HERE / "config" / "limits.json"


def load_limits(path: Any = None) -> Dict[str, Any]:
    if isinstance(path, dict):
        return path
    return json.loads(Path(path or LIMITS_PATH).read_text(encoding="utf-8"))


# ------------------------------------------------------------------ Daily Master
def load_daily_master_caps(path: Any) -> Dict[dt.date, float]:
    """Daily Master sheet 'Main': row 1 dates, row 'Issuer Cap ($10mm Buffer)' caps in $M.
    Returns {date: cap_usd}. Mirrors cp_maturity_ladder load_daily_master_caps."""
    import openpyxl
    caps: Dict[dt.date, float] = {}
    from common.input_paths import open_readonly  # read-only temp copy (OneDrive/Excel locks)
    with open_readonly(path) as readable:
        caps = _read_daily_master_caps(readable, openpyxl)
    return caps


def _read_daily_master_caps(path: Any, openpyxl: Any) -> Dict[dt.date, float]:
    caps: Dict[dt.date, float] = {}
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        ws = wb["Main"] if "Main" in wb.sheetnames else wb.worksheets[0]
        rows = list(ws.iter_rows(min_row=1, max_row=8, values_only=True))
        if not rows:
            return caps
        date_row = rows[0]
        cap_row = rows[2] if len(rows) >= 3 else None
        for r in rows[1:]:
            if r and "issuer cap" in clean_str(r[0]).lower():
                cap_row = r
                break
        if cap_row is None:
            return caps
        for c in range(min(len(date_row), len(cap_row))):
            d = parse_date_any(date_row[c])
            v = to_float(cap_row[c])
            if d and v is not None and v > 0:
                caps[dt.date.fromisoformat(d)] = v
    finally:
        wb.close()
    return caps


def daily_master_cap_for(path: Any, as_of: Optional[str], unit: str = "millions") -> Tuple[Optional[float], Optional[str]]:
    try:
        caps = load_daily_master_caps(path)
    except Exception:
        return None, None
    if not caps:
        return None, None
    target = dt.date.fromisoformat(as_of) if as_of else max(caps)
    prior = [d for d in caps if d <= target]
    if not prior:
        return None, None
    d = max(prior)
    mult = 1_000_000.0 if unit == "millions" else 1.0
    return caps[d] * mult, d.isoformat()


# ------------------------------------------------------------------ direct bank limits stub
WAITING_MESSAGE = "Waiting for direct bank limits file from Christian"


def load_direct_bank_limits(source: Any, waiting_message: str = WAITING_MESSAGE) -> Dict[str, Any]:
    """Loader stub for the per-bank direct CP limits file (pending from Christian).

    When ``source`` is None -> {"status": "awaiting_source"}. When a path is given, reads the first
    sheet and looks for an issuer/bank/parent column and a limit column; returns issuer -> limit $.
    """
    if not source:
        return {"status": "awaiting_source", "message": waiting_message, "limits": {}}
    p = Path(source)
    if not p.exists():
        return {"status": "source_missing", "message": f"Direct bank limits: source file not found ({p.name})",
                "limits": {}}
    try:
        rows: List[List[Any]] = []
        if p.suffix.lower() == ".csv":
            import csv
            with p.open(encoding="utf-8-sig", newline="") as fh:
                rows = [list(r) for r in csv.reader(fh)]
        else:
            import openpyxl
            wb = openpyxl.load_workbook(p, read_only=True, data_only=True)
            rows = [list(r) for r in wb.worksheets[0].iter_rows(values_only=True)]
            wb.close()
        hdr_i = name_c = lim_c = None
        for i, r in enumerate(rows[:30]):
            low = [clean_str(c).lower() for c in r]
            nc = next((j for j, c in enumerate(low) if c in ("issuer", "bank", "parent", "parent name", "fullpcname", "issuer name")), None)
            lc = next((j for j, c in enumerate(low) if "limit" in c), None)
            if nc is not None and lc is not None:
                hdr_i, name_c, lim_c = i, nc, lc
                break
        if hdr_i is None:
            return {"status": "unreadable", "message": "Direct bank limits: issuer and limit columns not found", "limits": {}}
        unit_m = "mm" in clean_str(rows[hdr_i][lim_c]).lower() or "$m" in clean_str(rows[hdr_i][lim_c]).lower()
        limits = {}
        for r in rows[hdr_i + 1:]:
            if name_c >= len(r) or lim_c >= len(r):
                continue
            name, v = clean_str(r[name_c]), to_float(r[lim_c])
            if name and v is not None:
                limits[name] = v * (1_000_000.0 if unit_m else 1.0)
        return {"status": "loaded", "message": f"Direct bank limits loaded ({len(limits)} issuers)", "limits": limits}
    except Exception as exc:
        return {"status": "unreadable", "message": f"Direct bank limits: could not read source ({type(exc).__name__})",
                "limits": {}}


# ------------------------------------------------------------------ evaluation
def _status(exposure: float, limit: Optional[float], warn: float) -> Tuple[str, Optional[float], Optional[float]]:
    if limit is None:
        return "N/A", None, None
    util = exposure / limit if limit > 0 else (float("inf") if exposure > 0 else 0.0)
    st = "BREACH" if exposure > limit + 0.005 else ("WARN" if util >= warn else "PASS")
    return st, limit - exposure, util


def _days_between(a: Optional[str], b: Optional[str]) -> Optional[int]:
    if not a or not b:
        return None
    return (dt.date.fromisoformat(b) - dt.date.fromisoformat(a)).days


def compute_compliance(prep: Dict[str, Any], limits: Dict[str, Any], as_of: Optional[str] = None,
                       daily_master: Any = None, portfolio_totals: Optional[Dict[str, float]] = None,
                       lookthrough: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    t1 = limits.get("tier1", {})
    t2 = limits.get("tier2", {})
    warn = float(limits.get("warn_utilization", 0.90))
    pct1 = float(t1.get("issuer_cap_pct", 0.03))
    buf = float(t1.get("buffer_usd", 10_000_000)) if t1.get("buffer_included", True) else 0.0

    dm_cap, dm_date = (None, None)
    if daily_master:
        dm_cap, dm_date = daily_master_cap_for(daily_master, as_of, t1.get("daily_master_cap_unit", "millions"))

    bank_eval = evaluate_bank_limits(prep, lookthrough or {}, limits)
    bank_limits = bank_eval["summary"]

    out: Dict[str, Any] = {
        "basis": "Direct holdings only, rolled up to parent (FullPCname). LVNAV look-through is not tested.",
        "limits": {
            "tier1_issuer_cap_pct": pct1, "tier1_buffer_usd": buf,
            "tier2_issuer_cap_usd": float(t2.get("issuer_cap_usd", 25_000_000)),
            "tier2_max_maturity_months": t2.get("max_maturity_months", 3),
            "tier2_max_days_remaining": t2.get("max_days_remaining", 92),
            "tier2_combined_cap_pct": float(t2.get("combined_cap_pct", 0.05)),
            "warn_utilization": warn,
        },
        "direct_bank_limits": bank_limits,
        "bank_limit_exceptions": bank_eval["exceptions"],
        "scopes": {},
    }
    # The daily caps are firm-wide: based on the TOTAL portfolio (Daily Master Agg_Total Portfolio),
    # not on the onshore / offshore sub-portfolios.
    total_all = (portfolio_totals or {}).get("combined")
    if total_all is None:
        total_all = sum(r["mv"] for r in prep["cp"]) + sum(f["balance"] for f in prep["funds"])
    if dm_cap is not None:
        tier1_cap, cap_source = dm_cap, f"Daily Master Row 3 'Issuer Cap ($10mm Buffer)' ({dm_date})"
    else:
        tier1_cap = pct1 * total_all - buf
        cap_source = f"computed: {pct1:.0%} x total portfolio - ${buf / 1e6:.0f}M buffer"

    for scope in SCOPES:
        # Parent exposure is always the firm-wide (combined) direct amount; a scope view lists the
        # parents that are held in that account.
        cp = list(prep["cp"])
        in_scope_parents = {parent_key(r["parent_name"]) for r in cp if in_scope(r["account"], scope)}
        funds = [f for f in prep["funds"] if in_scope(f["account"], scope)]
        total = total_all

        parents: Dict[str, Dict[str, Any]] = {}
        maturity_flags: List[Dict[str, Any]] = []
        max_days = int(t2.get("max_days_remaining", 92))
        for r in cp:
            tier = derive_tier(norm_moodys(r.get("moodys")), norm_sp(r.get("sp")))
            k = parent_key(r["parent_name"])
            e = parents.setdefault(k, {"name": r["parent_name"], "amount": 0.0, "tiers": set(), "accounts": set(),
                                       "classification": set()})
            e["amount"] += r["mv"]
            e["tiers"].add(tier)
            e["accounts"].add(r["account"])
            e["classification"].add(r["classification"])
            if tier == "Tier 2" and in_scope(r["account"], scope):
                rem = _days_between(as_of, r.get("maturity"))
                tenor = _days_between(r.get("trade_date") or r.get("settle_date"), r.get("maturity"))
                if (rem is not None and rem > max_days) or (tenor is not None and tenor > max_days):
                    maturity_flags.append({"name": r["parent_name"], "ticker": r.get("ticker"), "account": r["account"],
                                           "maturity": r.get("maturity"), "days_remaining": rem, "tenor_days": tenor,
                                           "amount": round(r["mv"], 2), "status": "BREACH",
                                           "rule": f"Tier 2 max maturity {t2.get('max_maturity_months', 3)} months (~{max_days} days)"})

        tier1_rows, tier2_rows, bank_rows = [], [], []
        for k, e in parents.items():
            if k not in in_scope_parents:
                continue
            # worst tier governs the parent
            tiers = e["tiers"]
            tier = "Below Tier 2" if "Below Tier 2" in tiers else "Tier 2" if "Tier 2" in tiers else \
                "Unrated / incomplete" if "Unrated / incomplete" in tiers else "Tier 1"
            base = {"name": e["name"], "amount": round(e["amount"], 2), "tier": tier, "accounts": sorted(e["accounts"])}
            if tier == "Tier 1":
                st, head, util = _status(e["amount"], tier1_cap, warn)
                tier1_rows.append(dict(base, limit=round(tier1_cap, 2), headroom=round(head, 2) if head is not None else None,
                                       utilization=round(util, 4) if util is not None else None, status=st))
            elif tier == "Tier 2":
                lim = float(t2.get("issuer_cap_usd", 25_000_000))
                st, head, util = _status(e["amount"], lim, warn)
                tier2_rows.append(dict(base, limit=lim, headroom=round(head, 2), utilization=round(util, 4), status=st))
        bank_rows = bank_eval["scopes"][scope]["rows"]
        unused_rows = bank_eval["scopes"][scope]["unused_limit_rows"]

        tier2_total = sum(r["mv"] for r in cp if derive_tier(norm_moodys(r.get("moodys")), norm_sp(r.get("sp"))) == "Tier 2")
        comb_limit = float(t2.get("combined_cap_pct", 0.05)) * total
        st, head, util = _status(tier2_total, comb_limit, warn)
        order = {"BREACH": 0, "WARN": 1, "NO_ALLOCATION": 2, "PASS": 3, "PENDING": 4, "N/A": 5}
        srt = lambda rows: sorted(rows, key=lambda x: (order.get(x["status"], 9), -x["amount"]))
        out["scopes"][scope] = {
            "portfolio_total": round(total, 2),
            "scope_total": round(sum(r["mv"] for r in cp) + sum(f["balance"] for f in funds), 2),
            "tier1_issuer_cap": round(tier1_cap, 2),
            "tier1_cap_source": cap_source,
            "tier1_issuers": srt(tier1_rows),
            "tier2_issuers": srt(tier2_rows),
            "tier2_maturity_flags": maturity_flags,
            "tier2_combined": {
                "amount": round(tier2_total, 2), "pct_of_portfolio": round(100 * tier2_total / total, 4) if total else None,
                "limit_pct": round(100 * float(t2.get("combined_cap_pct", 0.05)), 4), "limit": round(comb_limit, 2),
                "headroom": round(head, 2), "utilization": round(util, 4) if util is not None else None, "status": st,
                "placeholder": bool(t2.get("combined_cap_placeholder", False)),
                "note": t2.get("combined_cap_note", ""),
                "placeholder_label": "PLACEHOLDER" if t2.get("combined_cap_placeholder", False) else None,
            },
            "direct_bank_limits": bank_rows,
            "bank_limit_rows_without_exposure": unused_rows,
        }
    return out
