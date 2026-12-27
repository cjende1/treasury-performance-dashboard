"""Forecast loader for the Week Ahead section.

Reads the approved cash forecast payload (cjende1/treasury-cash-forecast-dashboard contract:
meta, lines, flow_keys, groups, current{entity}{line_key}, optional components) and looks for
DAILY projected flows. The approved payload is monthly, so daily detail must arrive in one of
these optional places (same conventions: USD millions, inflows +, outflows -, entity keys
Consolidated / Onshore / Offshore, labels from lines / meta.short_labels):

  1. payload["daily_flows"]["rows"]: tidy rows
       {"date": "YYYY-MM-DD", "entity": "Onshore"|"Offshore", "line_key": <key in flow_keys>,
        "amount": <USD millions, signed>, "description"?: str, "is_actual"?: bool,
        "component_key"?: <components[line_key].rows[].key>}
     Optional daily_flows["dates"], daily_flows["unit"], daily_flows["as_of"].
  2. payload["daily_flows"]["current"]: {entity: {line_key: [one value per daily_flows.dates]}}
  3. A tidy daily snapshot (CSV or JSON records) using the snapshot column names from the brief:
       Unique_ID, Cash_Item, Section, Type_of_Account, amount, date, is_actual, is_subtotal
     with the entity taken from the Unique_ID prefix map supplied in the mapping.

Monthly values are NEVER spread across days. If no daily detail is supplied, the Week Ahead
section is marked unavailable and the table shows a short note.
"""
from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from ..common import clean_text, normalize_account, parse_bool, parse_date, parse_number


def _labels(payload: Dict[str, Any]) -> Dict[str, str]:
    labels = {}
    for ln in payload.get("lines", []) or []:
        if isinstance(ln, dict) and ln.get("key"):
            labels[ln["key"]] = ln.get("label") or ln["key"]
    for k, v in ((payload.get("meta") or {}).get("short_labels") or {}).items():
        if v:
            labels[k] = v
    return labels


def _component_labels(payload: Dict[str, Any]) -> Dict[Tuple[str, str], str]:
    out = {}
    for lk, comp in (payload.get("components") or {}).items():
        for row in (comp or {}).get("rows", []) or []:
            if isinstance(row, dict) and row.get("key"):
                out[(lk, row["key"])] = row.get("label") or row["key"]
    return out


def _read_snapshot(path: Path) -> List[Dict[str, Any]]:
    if path.suffix.lower() == ".json":
        obj = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(obj, dict):
            obj = obj.get("records") or obj.get("rows") or []
        return [r for r in obj if isinstance(r, dict)]
    with path.open(encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def load_forecast_daily_flows(
    forecast_payload: Optional[Dict[str, Any]] = None,
    daily_snapshot_path: Optional[Any] = None,
    unique_id_entity_prefixes: Optional[Dict[str, str]] = None,
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """Return (daily forecast records, meta). meta['available'] is False when no daily detail exists."""
    payload = forecast_payload or {}
    labels = _labels(payload)
    comp_labels = _component_labels(payload)
    flow_keys = list(payload.get("flow_keys") or [])
    meta: Dict[str, Any] = {"available": False, "source": None, "warnings": [],
                            "granularity": None, "cycle": (payload.get("meta") or {}).get("current_cycle")}
    out: List[Dict[str, Any]] = []

    df = payload.get("daily_flows")
    if isinstance(df, dict):
        unit = df.get("unit", "USD millions")
        if unit and "million" not in str(unit).lower():
            meta["warnings"].append(f"daily_flows.unit is {unit!r}; expected USD millions")
        rows = df.get("rows")
        if isinstance(rows, list):
            meta["source"] = "forecast_payload.daily_flows.rows"
            for r in rows:
                if not isinstance(r, dict):
                    continue
                d = parse_date(r.get("date"))
                amt = parse_number(r.get("amount"))
                if d is None or amt is None or amt == 0:
                    continue
                lk = r.get("line_key")
                if flow_keys and lk not in flow_keys:
                    meta["warnings"].append(f"daily_flows row line_key {lk!r} is not in flow_keys; kept with its own label")
                desc = clean_text(r.get("description"))
                if not desc and r.get("component_key"):
                    desc = comp_labels.get((lk, r["component_key"]), "")
                if not desc:
                    desc = clean_text(r.get("label")) or labels.get(lk, lk or "")
                out.append({"date": d, "account": normalize_account(r.get("entity") or r.get("account")),
                            "label": desc, "amount": amt, "source": None,
                            "is_actual": parse_bool(r.get("is_actual")), "line_key": lk,
                            "origin": "forecast_daily"})
        elif isinstance(df.get("current"), dict) and isinstance(df.get("dates"), list):
            meta["source"] = "forecast_payload.daily_flows.current"
            dates = [parse_date(x) for x in df["dates"]]
            for ent, book in df["current"].items():
                acct = normalize_account(ent)
                if acct is None or not isinstance(book, dict):
                    continue  # Consolidated is derived from Onshore + Offshore; never read directly
                keys = flow_keys or [k for k in book.keys()]
                for lk in keys:
                    series = book.get(lk)
                    if not isinstance(series, list):
                        continue
                    for i, d in enumerate(dates):
                        if d is None or i >= len(series):
                            continue
                        amt = parse_number(series[i])
                        if amt is None or amt == 0:
                            continue
                        out.append({"date": d, "account": acct, "label": labels.get(lk, lk), "amount": amt,
                                    "source": None, "is_actual": None, "line_key": lk, "origin": "forecast_daily"})
        if df.get("dates"):
            ds = [parse_date(x) for x in df["dates"] if parse_date(x)]
            if ds:
                meta["dates_covered"] = [min(ds).isoformat(), max(ds).isoformat()]

    if not out and daily_snapshot_path:
        prefixes = {str(k).lower(): v for k, v in (unique_id_entity_prefixes or {}).items()}
        meta["source"] = "daily_snapshot"
        for r in _read_snapshot(Path(daily_snapshot_path)):
            low = {str(k).strip().lower(): v for k, v in r.items()}
            d = parse_date(low.get("date"))
            amt = parse_number(low.get("amount"))
            if d is None or amt is None or amt == 0:
                continue
            t = clean_text(low.get("type_of_account")).lower()
            if t and t != "flow":
                continue
            if parse_bool(low.get("is_subtotal")) is True:
                continue
            acct = normalize_account(low.get("entity") or low.get("account"))
            if acct is None and prefixes:
                uid = clean_text(low.get("unique_id")).lower()
                for pfx, ent in prefixes.items():
                    if uid.startswith(pfx):
                        acct = normalize_account(ent)
                        break
            out.append({"date": d, "account": acct, "label": clean_text(low.get("cash_item")) or clean_text(low.get("line_item")),
                        "amount": amt, "source": None, "is_actual": parse_bool(low.get("is_actual")),
                        "line_key": clean_text(low.get("line_key")) or None, "origin": "forecast_daily"})

    if out:
        meta["available"] = True
        meta["granularity"] = "daily"
        ds = [r["date"] for r in out]
        meta.setdefault("dates_covered", [min(ds).isoformat(), max(ds).isoformat()])
        unknown = sum(1 for r in out if r["account"] is None)
        if unknown:
            meta["warnings"].append(f"Forecast daily flows: {unknown} rows have no recognizable entity")
    else:
        if payload and not isinstance(df, dict):
            meta["warnings"].append("Forecast payload has monthly values only (no daily_flows); Week Ahead needs daily detail")
        elif not payload and not daily_snapshot_path:
            meta["warnings"].append("No forecast payload supplied; Week Ahead unavailable")
    meta["records"] = len(out)
    return out, meta
