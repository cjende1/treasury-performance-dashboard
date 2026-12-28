"""Per-bank 'Bank Exposure Allocation' limit checks.

* Source: Christian's local Bank Allocation workbook (read by adapters/bank_limits_excel.py) or a
  synthetic CSV with the same layout. Resolved from limits.json: explicit direct_bank_limits_source
  file, else the latest 'Bank Allocation for Dashboard - *.xlsx' in direct_bank_limits_folder.
* Matching: normalized exact match between the file's 'Bloomberg Bank Name' and the exposure parent
  (PM export FullPCname / Issuer rolled up to parent), then the alias map
  (config/bank_limit_aliases.json, names only, no limits).
* Basis (bank_limit_basis): "direct" (direct bank CP / CDs / time deposits, plus SSB DIR only if
  treated as a deposit) or "direct_plus_lookthrough" (adds BlackRock line-level LVNAV look-through;
  State Street / JPM publish sector data only and cannot be allocated to banks).
* A limit of 0 is a hard limit: any exposure is a BREACH. Exposure bank without a limit row ->
  status "NO_ALLOCATION" ('No allocation on file'). Limit rows with no exposure -> information only.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from ..adapters.bank_limits_excel import layout_from_config, read_bank_limits, resolve_source
from .common import SCOPES, in_scope

HERE = Path(__file__).resolve().parent.parent
WAITING_MESSAGE = "Waiting for direct bank limits file from Christian"
NO_ALLOCATION = "No allocation on file"


def normalize_bank_name(name: Any) -> str:
    s = str(name or "").upper().replace("&", " AND ")
    s = re.sub(r"[^A-Z0-9 ]", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def load_alias_map(path: Any = None) -> Dict[str, str]:
    p = Path(path) if path else HERE / "config" / "bank_limit_aliases.json"
    if not p.is_absolute() and not p.exists():
        p = HERE.parent / p
    if not p.exists():
        return {}
    raw = json.loads(p.read_text(encoding="utf-8")).get("aliases", {})
    return {normalize_bank_name(k): normalize_bank_name(v) for k, v in raw.items()}


def canonical(name: Any, aliases: Dict[str, str]) -> str:
    n = normalize_bank_name(name)
    return aliases.get(n, n)


def resolve_limits_file(limits: Dict[str, Any]) -> Tuple[Optional[Path], List[str]]:
    lay = layout_from_config(limits)
    folder = limits.get("direct_bank_limits_folder") or lay.get("folder")
    return resolve_source(limits.get("direct_bank_limits_source"), folder, lay.get("file_glob"))


def load_bank_limits(limits: Dict[str, Any]) -> Dict[str, Any]:
    """Return {"status", "message", ...file metadata..., "rows": [...]}."""
    waiting = limits.get("direct_bank_limits_waiting_message") or WAITING_MESSAGE
    path, notes = resolve_limits_file(limits)
    if path is None:
        configured = bool(limits.get("direct_bank_limits_source") or limits.get("direct_bank_limits_folder")
                          or (limits.get("direct_bank_limits") or {}).get("folder"))
        return {"status": "source_missing" if configured else "awaiting_source",
                "message": ("Direct bank limits: " + "; ".join(notes)) if configured else waiting,
                "rows": [], "warnings": notes}
    try:
        parsed = read_bank_limits(path, layout_from_config(limits))
    except Exception as exc:  # unreadable file -> report, never crash the dashboard
        return {"status": "unreadable", "rows": [], "warnings": notes,
                "message": f"Direct bank limits: could not read {path.name} ({type(exc).__name__}: {exc})"}
    parsed["warnings"] = notes + parsed["warnings"]
    parsed.update({"status": "loaded", "message": f"Direct bank limits loaded ({len(parsed['rows'])} banks) from {path.name}"})
    return parsed


def bank_exposures(prep: Dict[str, Any], lookthrough: Dict[str, Any], basis: str) -> Dict[str, Dict[str, Dict[str, Any]]]:
    """Per scope -> {normalized parent: {name, direct, lookthrough, accounts}}."""
    funds_lt = lookthrough.get("funds", lookthrough)
    out: Dict[str, Dict[str, Dict[str, Any]]] = {}
    for scope in SCOPES:
        agg: Dict[str, Dict[str, Any]] = {}

        def add(name: str, acct: str, direct: float = 0.0, lt: float = 0.0):
            k = normalize_bank_name(name)
            e = agg.setdefault(k, {"name": name, "direct": 0.0, "lookthrough": 0.0, "accounts": set()})
            e["direct"] += direct
            e["lookthrough"] += lt
            e["accounts"].add(acct)

        # Firm-wide (combined) exposure per bank, as for the Tier 1 / Tier 2 issuer checks; a scope
        # view lists the banks that are held in that account.
        present = set()
        for r in prep["cp"]:
            if r.get("classification") == "bank":
                add(r["parent_name"], r["account"], direct=r["mv"])
                if in_scope(r["account"], scope):
                    present.add(normalize_bank_name(r["parent_name"]))
        for f in prep["funds"]:
            if f.get("treatment") == "bank_deposit":
                add("STATE STREET BANK (direct deposit)", f["account"], direct=f["balance"])
            elif basis == "direct_plus_lookthrough" and f.get("fund_id"):
                lt = funds_lt.get(f["fund_id"], {})
                for bi in lt.get("bank_issuer_weights", []) or []:
                    add(bi["issuer"], f["account"], lt=f["balance"] * float(bi.get("unsecured_bank_pct") or 0.0) / 100.0)
                    if in_scope(f["account"], scope):
                        present.add(normalize_bank_name(bi["issuer"]))
            if f.get("treatment") == "bank_deposit" and in_scope(f["account"], scope):
                present.add(normalize_bank_name("STATE STREET BANK (direct deposit)"))
        out[scope] = {k: v for k, v in agg.items() if k in present}
    return out


def _match(exposure_name: str, limit_rows: List[Dict[str, Any]], aliases: Dict[str, str]):
    n = normalize_bank_name(exposure_name)
    exact = [r for r in limit_rows if normalize_bank_name(r["bloomberg_bank_name"]) == n]
    if exact:
        return exact[0], "normalized_exact"
    c = canonical(exposure_name, aliases)
    ali = [r for r in limit_rows if canonical(r["bloomberg_bank_name"], aliases) == c]
    if ali:
        return ali[0], "alias"
    return None, None


def evaluate_bank_limits(prep: Dict[str, Any], lookthrough: Dict[str, Any], limits: Dict[str, Any],
                         loaded: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    cfg = limits.get("direct_bank_limits") or {}
    basis = str(cfg.get("bank_limit_basis", "direct")).strip().lower()
    if basis not in ("direct", "direct_plus_lookthrough"):
        basis = "direct"
    warn = float(cfg.get("warn_utilization", limits.get("warn_utilization", 0.90)))
    breach = float(cfg.get("breach_utilization", 1.00))
    loaded = loaded if loaded is not None else load_bank_limits(limits)
    aliases = load_alias_map(cfg.get("alias_map_path"))
    rows = loaded.get("rows", []) if loaded.get("status") == "loaded" else []

    summary = {k: loaded.get(k) for k in ("status", "message", "source_file", "sheet_name", "as_of", "as_of_month",
                                          "filename_month", "as_of_mismatch", "units_label", "unit")}
    summary.update({
        "basis": basis,
        "basis_label": "Direct unsecured bank exposure (CDs, time deposits, bank CP held directly)" if basis == "direct"
        else "Direct unsecured bank exposure + LVNAV look-through (BlackRock line-level only)",
        "basis_status": cfg.get("bank_limit_basis_status", ""),
        "warn_utilization": warn,
        "breach_utilization": breach,
        "row_count": len(rows),
        "warnings": list(loaded.get("warnings", [])),
    })
    if loaded.get("status") == "loaded":
        foot = f"Bank Exposure Allocation limits: {loaded.get('source_file')} - as of {loaded.get('as_of') or 'n/a'}"
        if loaded.get("as_of_mismatch"):
            foot += f" [AS-OF MISMATCH: filename month {loaded.get('filename_month')}]"
        foot += f" - basis: {basis}"
        summary["footnote"] = foot
    else:
        summary["footnote"] = None

    exposures = bank_exposures(prep, lookthrough, basis)
    scopes: Dict[str, Any] = {}
    exceptions: List[Dict[str, Any]] = []
    for scope in SCOPES:
        out_rows: List[Dict[str, Any]] = []
        for k, e in exposures[scope].items():
            amount = e["direct"] + (e["lookthrough"] if basis == "direct_plus_lookthrough" else 0.0)
            base = {"name": e["name"], "amount": round(amount, 2), "direct": round(e["direct"], 2),
                    "lookthrough": round(e["lookthrough"], 2), "accounts": sorted(e["accounts"]), "basis": basis}
            if loaded.get("status") != "loaded":
                out_rows.append(dict(base, limit=None, headroom=None, utilization=None, utilization_pct=None,
                                     status="PENDING", comment=None, limit_bank_name=None, match_method=None))
                continue
            lr, method = _match(e["name"], rows, aliases)
            if lr is None:
                out_rows.append(dict(base, limit=None, headroom=None, utilization=None, utilization_pct=None,
                                     status="NO_ALLOCATION", note=NO_ALLOCATION, comment=None,
                                     limit_bank_name=None, match_method=None))
                exceptions.append({"scope": scope, "severity": "WARN", "category": "no_allocation",
                                   "title": f"{NO_ALLOCATION}: {e['name']}",
                                   "detail": f"Bank exposure {amount / 1e6:.1f}M has no row in the Bank Exposure Allocation file.",
                                   "bank": e["name"], "accounts": sorted(e["accounts"])})
                continue
            lim = float(lr["limit_usd"])
            if lim <= 0:
                st = "BREACH" if amount > 0.005 else "PASS"
                util = None
            else:
                util = amount / lim
                st = "BREACH" if (amount > lim + 0.005 or util > breach + 1e-12) else ("WARN" if util >= warn else "PASS")
            out_rows.append(dict(base, limit=round(lim, 2), headroom=round(lim - amount, 2),
                                 utilization=round(util, 4) if util is not None else None,
                                 utilization_pct=round(util * 100, 2) if util is not None else None,
                                 status=st, comment=lr.get("comment"), country=lr.get("country"),
                                 limit_bank_name=lr["bloomberg_bank_name"], match_method=method,
                                 zero_limit=lim <= 0))
            if st in ("BREACH", "WARN"):
                exceptions.append({"scope": scope, "severity": st,
                                   "category": "bank_limit_breach" if st == "BREACH" else "bank_limit_near",
                                   "title": f"Bank allocation {'breach' if st == 'BREACH' else 'near limit'}: {e['name']}",
                                   "detail": (f"Exposure {amount / 1e6:.1f}M vs allocation {lim / 1e6:.1f}M"
                                              + (" (limit 0: any exposure is a breach)" if lim <= 0 else f" ({util * 100:.1f}%)")
                                              + (f" - {lr['comment']}" if lr.get("comment") else "")),
                                   "bank": e["name"], "accounts": sorted(e["accounts"])})
        order = {"BREACH": 0, "WARN": 1, "NO_ALLOCATION": 2, "PENDING": 3, "PASS": 4}
        out_rows.sort(key=lambda x: (order.get(x["status"], 9), -x["amount"]))
        exposed = set()
        for n in exposures["combined"].values():
            exposed.add(normalize_bank_name(n["name"]))
            exposed.add(canonical(n["name"], aliases))
        unused = [{"bloomberg_bank_name": r["bloomberg_bank_name"], "country": r.get("country"),
                   "limit": r["limit_usd"], "comment": r.get("comment"), "info": "Limit row with no current exposure"}
                  for r in rows
                  if normalize_bank_name(r["bloomberg_bank_name"]) not in exposed
                  and canonical(r["bloomberg_bank_name"], aliases) not in exposed]
        scopes[scope] = {"rows": out_rows, "unused_limit_rows": unused}
    if loaded.get("status") == "loaded" and loaded.get("as_of_mismatch"):
        exceptions.append({"scope": "combined", "severity": "WARN", "category": "bank_limits_as_of_mismatch",
                           "title": "Bank allocation 'As of' differs from filename month",
                           "detail": next((w for w in loaded.get("warnings", []) if "filename" in w), ""),
                           "bank": None, "accounts": []})
    return {"summary": summary, "scopes": scopes, "exceptions": exceptions}
