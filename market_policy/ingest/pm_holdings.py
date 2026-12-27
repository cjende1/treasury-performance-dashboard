"""Ingest Bloomberg Portfolio Manager export for rate sensitivity & breakeven analysis."""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Any, Dict, List, Optional


DEFAULT_PM_COLUMNS = {
    "account": ["Account", "Portfolio", "Entity", "account"],
    "name": ["Name", "Security Name", "Description", "name"],
    "parent": ["FullPCname", "Parent", "Ultimate Parent", "Issuer Parent", "parent"],
    "instrument_type": ["Instrument Type", "Asset Class", "Security Type", "instrument_type"],
    "days_to_maturity": ["Maturity (Days From Today)", "Days to Maturity", "WAM", "days_to_maturity"],
    "mv_usd": ["MV(N)", "Market Value", "MV", "mv_usd"],
    "ask_yield_pct": ["Ask Yield Value", "Ask Yield", "Yield", "Book Yield", "ask_yield_pct"],
}


def normalize_account(raw: Optional[str]) -> Dict[str, str]:
    """Normalize account / entity codes. Accepts 4ZT1 on ingest and displays 4ZTI. Never emits 'Domestic'."""
    s = (raw or "").strip().upper()
    if s in ("4ZT2", "ONSHORE", "DOMESTIC", "US", "ONSHORE (4ZT2)"):
        return {"scope": "onshore", "account_code": "4ZT2", "entity_label": "Onshore (4ZT2)"}
    if s in ("4ZT1", "4ZTI", "OFFSHORE", "OFFSHORE (4ZTI)", "OFFSHORE (4ZT1)"):
        return {"scope": "offshore", "account_code": "4ZTI", "entity_label": "Offshore (4ZTI)"}
    return {"scope": "offshore", "account_code": "4ZTI", "entity_label": "Offshore (4ZTI)"}


def _resolve_col(headers: List[str], candidates: List[str]) -> Optional[str]:
    norm = {h.strip().lower(): h for h in headers if h}
    for c in candidates:
        if c.strip().lower() in norm:
            return norm[c.strip().lower()]
    return None


def _to_float(v: Any, default: float = 0.0) -> float:
    if v is None or v == "":
        return default
    s = str(v).strip().replace(",", "").replace("$", "").replace("%", "")
    return float(s) if s else default


def ingest_pm_holdings(
    file_path: Path | str,
    column_overrides: Optional[Dict[str, List[str]]] = None,
) -> List[Dict[str, Any]]:
    """Read Bloomberg PM CSV/Excel export and return normalized holding dicts."""
    path = Path(file_path)
    col_spec = dict(DEFAULT_PM_COLUMNS)
    if column_overrides:
        col_spec.update(column_overrides)

    suffix = path.suffix.lower()
    if suffix == ".csv":
        with path.open("r", encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f)
            headers = list(reader.fieldnames or [])
            raw_rows = list(reader)
    elif suffix in (".xlsx", ".xlsm", ".xls"):
        try:
            import openpyxl  # type: ignore
        except ImportError as exc:
            raise RuntimeError("openpyxl is required to read Excel PM exports") from exc
        wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
        ws = wb.active
        it = ws.iter_rows(values_only=True)
        hdrs = next(it, None)
        headers = [str(h).strip() if h is not None else "" for h in (hdrs or [])]
        raw_rows = [dict(zip(headers, r)) for r in it if any(x is not None for x in r)]
    else:
        raise ValueError(f"Unsupported PM file format: {path.suffix}")

    cmap = {k: _resolve_col(headers, v) for k, v in col_spec.items()}
    for req in ("name", "parent", "days_to_maturity", "mv_usd", "ask_yield_pct"):
        if cmap.get(req) is None:
            raise ValueError(f"PM file {path.name} missing required column for '{req}' (headers={headers})")

    holdings: List[Dict[str, Any]] = []
    for row in raw_rows:
        name = str(row.get(cmap["name"]) or "").strip()
        if not name:
            continue
        parent = str(row.get(cmap["parent"]) or name).strip()
        acct_info = normalize_account(str(row.get(cmap["account"]) or "4ZTI") if cmap.get("account") else "4ZTI")
        itype = str(row.get(cmap["instrument_type"]) or "CP").strip().upper() if cmap.get("instrument_type") else "CP"
        if "LVNAV" in name.upper():
            itype = "LVNAV"
        elif "MMF" in name.upper() or "GOVT" in name.upper():
            itype = "MMF"
        days = max(0.0, _to_float(row.get(cmap["days_to_maturity"]), 0.0))
        mv = _to_float(row.get(cmap["mv_usd"]), 0.0)
        yld = _to_float(row.get(cmap["ask_yield_pct"]), 0.0)
        if 0 < yld < 0.25:
            yld = yld * 100.0
        holdings.append({
            "name": name,
            "parent": parent,
            "scope": acct_info["scope"],
            "account": acct_info["account_code"],
            "instrument_type": itype,
            "days_to_maturity": round(days, 1),
            "mv_usd": round(mv, 2),
            "ask_yield_pct": round(yld, 4),
        })
    return holdings
