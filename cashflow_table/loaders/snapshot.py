"""Forecast snapshot loader (PRIMARY input for both Past Week and Week Ahead).

Per FORECAST_DASHBOARD_BUILD_BRIEF.md section 3, the app loads the Daily Master into a saved
forecast snapshot: one row per Unique_ID per calendar day, with columns
  Unique_ID, Cash_Item, Section, Type_of_Account (Flow / Summary / Investment), amount, date,
  year_month, is_actual, forecast_cutoff_date, version_name, is_subtotal, top_category.

Rules implemented here:
  * keep Type_of_Account == "Flow" only; Summary rows are never added; Investment rows are
    ALWAYS excluded; configurable case-insensitive exclude_patterns are also applied to
    Cash_Item and Section, so only operating cash flows remain
  * is_subtotal true rows are dropped
  * entity comes ONLY from the Unique_ID prefix (configurable; default T2_ = Onshore 4ZT2,
    TI_ = Offshore 4ZTI, legacy T1_ = Offshore 4ZTI)
  * Past Week uses is_actual rows; Week Ahead uses forecast (is_actual false) rows of the
    current version_name
  * detail = Cash_Item, plus Section when configured and different from Cash_Item
  * amounts in USD millions, inflows positive, outflows negative (signs never changed)

Accepts CSV or JSON (list of records, or {"records": [...]}). Parquet is read only if a
parquet engine is installed on the app side.
"""
from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from ..common import (clean_text, compile_patterns, matches_exclusion, normalize_account, parse_bool,
                      parse_date, parse_number)

DEFAULT_SNAPSHOT_CONFIG: Dict[str, Any] = {
    "columns": {
        "unique_id": "Unique_ID", "cash_item": "Cash_Item", "section": "Section",
        "type_of_account": "Type_of_Account", "amount": "amount", "date": "date",
        "is_actual": "is_actual", "version_name": "version_name", "is_subtotal": "is_subtotal",
        "top_category": "top_category", "forecast_cutoff_date": "forecast_cutoff_date",
    },
    "unique_id_entity_prefixes": {"T2_": "Onshore", "TI_": "Offshore", "T1_": "Offshore"},
    "flow_type_values": ["flow"],
    "exclude_patterns": [],
    "detail_include_section": True,
    "current_version_name": None,
    "unit": "USD millions",
}


def _read_records(path: Path) -> List[Dict[str, Any]]:
    suffix = path.suffix.lower()
    if suffix == ".csv":
        with path.open(encoding="utf-8-sig", newline="") as fh:
            return list(csv.DictReader(fh))
    if suffix == ".json":
        obj = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(obj, dict):
            obj = obj.get("records") or obj.get("rows") or []
        return [r for r in obj if isinstance(r, dict)]
    if suffix in (".parquet", ".pq"):
        try:
            import pandas as pd  # optional, app side
            return pd.read_parquet(path).to_dict("records")
        except Exception as exc:  # pragma: no cover
            raise RuntimeError("Parquet snapshots need pandas with a parquet engine; export CSV instead") from exc
    raise ValueError(f"Unsupported snapshot file type: {suffix}")


def account_from_unique_id(uid: Any, prefixes: Dict[str, str]) -> Optional[str]:
    """Entity ONLY from the Unique_ID prefix. Longest matching prefix wins."""
    u = clean_text(uid).lower()
    if not u:
        return None
    for pfx in sorted(prefixes, key=len, reverse=True):
        if u.startswith(str(pfx).lower()):
            return normalize_account(prefixes[pfx])
    return None


def choose_current_version(records: List[Dict[str, Any]], cols: Dict[str, str], wanted: Optional[str]) -> Optional[str]:
    versions = []
    for r in records:
        v = clean_text(r.get(cols["version_name"]))
        if v and v not in versions:
            versions.append(v)
    if wanted:
        return wanted
    if len(versions) <= 1:
        return versions[0] if versions else None
    # several versions: pick the one with the latest forecast_cutoff_date
    best, best_cut = None, None
    for v in versions:
        cuts = [parse_date(r.get(cols["forecast_cutoff_date"])) for r in records
                if clean_text(r.get(cols["version_name"])) == v]
        cuts = [c for c in cuts if c]
        cut = max(cuts) if cuts else None
        if best is None or (cut is not None and (best_cut is None or cut > best_cut)):
            best, best_cut = v, cut
    return best


def load_forecast_snapshot(path: Any, snapshot_config: Optional[Dict[str, Any]] = None,
                           current_version_name: Optional[str] = None) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """Load the saved forecast snapshot. Returns (records, meta).

    Each record: date, account, label (detail), amount, is_actual, line_key, section,
    top_category, unique_id, version_name, origin="forecast_snapshot".
    """
    cfg = json.loads(json.dumps(DEFAULT_SNAPSHOT_CONFIG))
    if snapshot_config is None:
        default_path = Path(__file__).resolve().parent.parent / "config" / "snapshot_config.json"
        if default_path.exists():
            snapshot_config = json.loads(default_path.read_text(encoding="utf-8"))
    for k, v in (snapshot_config or {}).items():
        if k == "columns" and isinstance(v, dict):
            cfg["columns"].update(v)
        elif not k.startswith("_"):
            cfg[k] = v
    cols = cfg["columns"]
    p = Path(path)
    raw = _read_records(p)
    meta: Dict[str, Any] = {"file": p.name, "source": "forecast_snapshot", "layout": "snapshot", "warnings": [],
                            "rows_read": len(raw), "dropped_summary": 0, "dropped_investment": 0,
                            "dropped_subtotal": 0, "dropped_other_version": 0, "unknown_prefix": 0,
                            "excluded_investment_type": 0, "excluded_by_pattern": 0, "excluded_investment_rows": 0}
    if raw:
        present = {str(k).strip().lower() for k in raw[0].keys()}
        missing = [cols[f] for f in ("unique_id", "cash_item", "type_of_account", "amount", "date")
                   if str(cols[f]).lower() not in present]
        if missing:
            meta["warnings"].append("Forecast snapshot: missing columns " + ", ".join(missing))
            meta["records"] = 0
            return [], meta

    version = choose_current_version(raw, cols, current_version_name or cfg.get("current_version_name"))
    meta["version_name"] = version
    flow_vals = {v.lower() for v in cfg.get("flow_type_values", ["flow"])}
    excl = compile_patterns(cfg.get("exclude_patterns"))
    prefixes = cfg.get("unique_id_entity_prefixes", {})
    out: List[Dict[str, Any]] = []
    for r0 in raw:
        r = {str(k).strip(): v for k, v in r0.items()}
        low = {k.lower(): v for k, v in r.items()}

        def g(field: str) -> Any:
            return low.get(str(cols[field]).lower())

        v = clean_text(g("version_name"))
        if version and v and v != version:
            meta["dropped_other_version"] += 1
            continue
        t = clean_text(g("type_of_account")).lower()
        if t == "summary":
            meta["dropped_summary"] += 1
            continue
        if t == "investment":
            meta["dropped_investment"] += 1
            meta["excluded_investment_type"] += 1
            continue  # investment rows are always excluded
        if t not in flow_vals:
            meta["dropped_summary"] += 1
            continue
        if parse_bool(g("is_subtotal")) is True:
            meta["dropped_subtotal"] += 1
            continue
        if excl and matches_exclusion([g("cash_item"), g("section")], excl):
            meta["excluded_by_pattern"] += 1
            continue
        d = parse_date(g("date"))
        amt = parse_number(g("amount"))
        if d is None or amt is None or amt == 0:
            continue
        uid = clean_text(g("unique_id"))
        acct = account_from_unique_id(uid, prefixes)
        if acct is None:
            meta["unknown_prefix"] += 1
        item = clean_text(g("cash_item"))
        section = clean_text(g("section"))
        detail = item
        if cfg.get("detail_include_section", True) and section and section.lower() != item.lower():
            detail = f"{item} · {section}" if item else section
        out.append({
            "date": d, "account": acct, "label": detail, "cash_item": item, "section": section or None,
            "amount": amt, "source": None, "is_actual": parse_bool(g("is_actual")),
            "line_key": None, "top_category": clean_text(g("top_category")) or None,
            "unique_id": uid, "version_name": v or None, "origin": "forecast_snapshot",
        })
    meta["excluded_investment_rows"] = meta["excluded_investment_type"] + meta["excluded_by_pattern"]
    if meta["excluded_investment_rows"]:
        meta.setdefault("footnotes", []).append(
            f"Excluded {meta['excluded_investment_rows']} investment rows "
            f"({meta['excluded_investment_type']} typed Investment, {meta['excluded_by_pattern']} matched investment keywords) "
            "in the current version; only operating cash flows are shown.")
    if meta["unknown_prefix"]:
        meta["warnings"].append(
            f"Forecast snapshot: {meta['unknown_prefix']} rows have a Unique_ID prefix that is not mapped to Onshore or Offshore")
    if out:
        ds = [r["date"] for r in out]
        meta["dates_covered"] = [min(ds).isoformat(), max(ds).isoformat()]
        acts = [r["date"] for r in out if r["is_actual"] is True]
        meta["last_actual_date"] = max(acts).isoformat() if acts else None
    meta["records"] = len(out)
    meta["available"] = bool(out)
    meta["granularity"] = "daily" if out else None
    meta["cycle"] = version
    return out, meta
