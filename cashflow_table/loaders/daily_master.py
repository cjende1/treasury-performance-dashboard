"""Daily Master workbook loader (SECONDARY adapter; the saved forecast snapshot is primary).

Supports three inputs, all through one configurable mapping (config/daily_master_mapping.json):
  * .csv   - synthetic samples (wide Daily Master layout or long/tidy layout)
  * .json  - synthetic samples: {"rows": [[...], ...]} grid, or a list of tidy records
  * .xlsx / .xlsm - the rolling Daily Master on OneDrive (read on the app side only, via openpyxl,
    data_only=True, read_only=True). No Excel file is stored in this module.

Output: a list of normalized flow records
  {"date": date, "account": "4ZT2"|"4ZTI", "label": str, "amount": float (USD millions, signed),
   "source": str|None, "is_actual": bool|None, "line_key": str|None, "origin": "daily_master"}
plus a metadata dict (layout detected, rows skipped, warnings, last date covered).
"""
from __future__ import annotations

import csv
import io
import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from ..common import (ACCOUNT_ENTITY, clean_text, col_index, compile_patterns, matches_exclusion,
                      normalize_account, parse_bool, parse_date, parse_number)

HERE = Path(__file__).resolve().parent
DEFAULT_MAPPING_PATH = HERE.parent / "config" / "daily_master_mapping.json"


def load_mapping(path: Optional[Any] = None) -> Dict[str, Any]:
    p = Path(path) if path else DEFAULT_MAPPING_PATH
    return json.loads(p.read_text(encoding="utf-8"))


# ---------------------------------------------------------------- raw grid reading
def _read_grid(path: Path, sheet: Optional[str]) -> List[List[Any]]:
    suffix = path.suffix.lower()
    if suffix == ".csv":
        text = path.read_text(encoding="utf-8-sig")
        return [list(r) for r in csv.reader(io.StringIO(text))]
    if suffix == ".json":
        obj = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(obj, dict) and "rows" in obj:
            return [list(r) for r in obj["rows"]]
        if isinstance(obj, dict) and "records" in obj:
            return _records_to_grid(obj["records"])
        if isinstance(obj, list):
            if obj and isinstance(obj[0], dict):
                return _records_to_grid(obj)
            return [list(r) for r in obj]
        raise ValueError(f"Unsupported JSON layout in {path.name}")
    if suffix in (".xlsx", ".xlsm"):
        try:
            import openpyxl  # optional dependency, app side only
        except ImportError as exc:  # pragma: no cover
            raise ImportError("Reading the Daily Master workbook needs openpyxl on the app side") from exc
        from common.input_paths import open_readonly  # read-only temp copy (OneDrive/Excel locks)
        with open_readonly(path) as readable:
            wb = openpyxl.load_workbook(readable, read_only=True, data_only=True)
            try:
                ws = wb[sheet] if sheet and sheet in wb.sheetnames else wb[wb.sheetnames[0]]
                return [list(r) for r in ws.iter_rows(values_only=True)]
            finally:
                wb.close()
    raise ValueError(f"Unsupported Daily Master file type: {suffix}")


def _records_to_grid(records: List[Dict[str, Any]]) -> List[List[Any]]:
    headers: List[str] = []
    for rec in records:
        for k in rec:
            if k not in headers:
                headers.append(k)
    return [headers] + [[rec.get(h) for h in headers] for rec in records]


def _cell(row: List[Any], idx: Optional[int]) -> Any:
    if idx is None or idx < 0 or idx >= len(row):
        return None
    return row[idx]


def detect_layout(grid: List[List[Any]], mapping: Dict[str, Any]) -> str:
    """'wide' when the configured date row holds several dates across columns, else 'long'."""
    want = (mapping.get("layout") or "auto").lower()
    if want in ("wide", "long", "transactions"):
        return want
    w = mapping.get("wide", {})
    dr = int(w.get("date_row", 1)) - 1
    if 0 <= dr < len(grid):
        start = col_index(w.get("first_date_col", "D"))
        dates = [parse_date(v) for v in grid[dr][start:]]
        if sum(1 for d in dates if d is not None) >= 3:
            return "wide"
    # transaction list: a header cell named Value_Date in the rows above the list, or dates in column B from row 19
    t = mapping.get("transactions", {})
    first = int(t.get("first_data_row", 19))
    b = col_index((t.get("columns") or {}).get("value_date", "B"))
    for row in grid[max(0, first - 4):first]:
        if any(clean_text(v).lower().replace(" ", "_") == "value_date" for v in row):
            return "transactions"
    col_b = [parse_date(_cell(r, b)) for r in grid[first - 1:first + 9]]
    if col_b and sum(1 for d in col_b if d is not None) >= max(1, len(col_b) // 2):
        return "transactions"
    return "long"


def _matches_any(text: str, patterns: List[str]) -> bool:
    t = text.lower()
    return any(p.lower() in t for p in patterns if p)


def _account_from_label(label: str, patterns: Dict[str, List[str]], aliases: Dict[str, str]) -> Optional[str]:
    for acct, pats in (patterns or {}).items():
        if _matches_any(label, pats):
            return normalize_account(acct, aliases)
    return None


# ---------------------------------------------------------------- wide layout
def _parse_wide(grid: List[List[Any]], mapping: Dict[str, Any], meta: Dict[str, Any]) -> List[Dict[str, Any]]:
    w = mapping.get("wide", {})
    aliases = mapping.get("account_aliases", {})
    date_row = grid[int(w.get("date_row", 1)) - 1] if len(grid) >= int(w.get("date_row", 1)) else []
    start = col_index(w.get("first_date_col", "D"))
    dates: Dict[int, Any] = {}
    for c in range(start, len(date_row)):
        d = parse_date(date_row[c])
        if d is not None:
            dates[c] = d
    if not dates:
        meta["warnings"].append("Daily Master (wide): no dates found on the configured date row")
        return []
    label_i = col_index(w.get("label_col", "A"))
    acct_i = col_index(w["account_col"]) if w.get("account_col") else None
    src_i = col_index(w["source_col"]) if w.get("source_col") else None
    excl = w.get("exclude_label_patterns", [])
    incl = w.get("include_labels", []) or []
    acct_pats = w.get("account_label_patterns", {})
    sect_pats = w.get("section_header_patterns", {})
    flag_label = w.get("actual_flag_row_label")

    actual_flags: Dict[int, Optional[bool]] = {}
    if flag_label:
        for row in grid:
            if clean_text(_cell(row, label_i)).lower() == str(flag_label).lower():
                for c in dates:
                    actual_flags[c] = parse_bool(_cell(row, c))
                break

    out: List[Dict[str, Any]] = []
    section_acct: Optional[str] = None
    skipped = 0
    for r_i in range(int(w.get("first_data_row", 4)) - 1, len(grid)):
        row = grid[r_i]
        label = clean_text(_cell(row, label_i))
        if not label:
            continue
        values = {c: parse_number(_cell(row, c)) for c in dates}
        has_values = any(v is not None for v in values.values())
        acct_cell = normalize_account(_cell(row, acct_i), aliases) if acct_i is not None else None
        if not has_values:
            # possible section header, e.g. "Onshore" / "Offshore"
            sec = _account_from_label(label, sect_pats, aliases)
            if sec:
                section_acct = sec
            continue
        if incl:
            if label not in incl:
                skipped += 1
                continue
        elif _matches_any(label, excl):
            skipped += 1
            continue
        acct = acct_cell or _account_from_label(label, acct_pats, aliases) or section_acct
        source = clean_text(_cell(row, src_i)) if src_i is not None else ""
        for c, d in dates.items():
            v = values[c]
            if v is None or v == 0:
                continue
            out.append({
                "date": d, "account": acct, "label": label, "amount": v,
                "source": source or None, "is_actual": actual_flags.get(c),
                "line_key": None, "origin": "daily_master", "row": r_i + 1,
            })
    meta["rows_skipped_non_flow"] = skipped
    meta["dates_covered"] = [min(dates.values()).isoformat(), max(dates.values()).isoformat()]
    return out


# ---------------------------------------------------------------- long layout
def _parse_long(grid: List[List[Any]], mapping: Dict[str, Any], meta: Dict[str, Any]) -> List[Dict[str, Any]]:
    lg = mapping.get("long", {})
    aliases = mapping.get("account_aliases", {})
    hr = int(lg.get("header_row", 1)) - 1
    if hr >= len(grid):
        meta["warnings"].append("Daily Master (long): header row not found")
        return []
    headers = {clean_text(h).lower(): i for i, h in enumerate(grid[hr]) if clean_text(h)}
    cols = lg.get("columns", {})

    def idx(field: str) -> Optional[int]:
        name = cols.get(field)
        if not name:
            return None
        return headers.get(str(name).strip().lower())

    i_date, i_acct, i_label, i_amt = idx("date"), idx("account"), idx("label"), idx("amount")
    i_src, i_type, i_act, i_sub, i_uid = idx("source"), idx("type_of_account"), idx("is_actual"), idx("is_subtotal"), idx("unique_id")
    missing = [f for f, i in (("date", i_date), ("label", i_label), ("amount", i_amt)) if i is None]
    if missing:
        meta["warnings"].append("Daily Master (long): missing columns " + ", ".join(missing))
        return []
    flow_vals = [v.lower() for v in lg.get("flow_type_values", ["flow"])]
    prefixes = {str(k).lower(): v for k, v in (lg.get("unique_id_entity_prefixes", {}) or {}).items()}
    out: List[Dict[str, Any]] = []
    skipped = 0
    all_dates = []
    for row in grid[hr + 1:]:
        d = parse_date(_cell(row, i_date))
        if d is None:
            continue
        all_dates.append(d)
        if i_type is not None and flow_vals:
            t = clean_text(_cell(row, i_type)).lower()
            if t and t not in flow_vals:
                skipped += 1
                continue
        if i_sub is not None and parse_bool(_cell(row, i_sub)) is True:
            skipped += 1
            continue
        v = parse_number(_cell(row, i_amt))
        if v is None or v == 0:
            continue
        acct = normalize_account(_cell(row, i_acct), aliases) if i_acct is not None else None
        if acct is None and i_uid is not None and prefixes:
            uid = clean_text(_cell(row, i_uid)).lower()
            for pfx, ent in prefixes.items():
                if uid.startswith(pfx):
                    acct = normalize_account(ent, aliases)
                    break
        out.append({
            "date": d, "account": acct, "label": clean_text(_cell(row, i_label)), "amount": v,
            "source": (clean_text(_cell(row, i_src)) or None) if i_src is not None else None,
            "is_actual": parse_bool(_cell(row, i_act)) if i_act is not None else None,
            "line_key": None, "origin": "daily_master",
        })
    meta["rows_skipped_non_flow"] = skipped
    if all_dates:
        meta["dates_covered"] = [min(all_dates).isoformat(), max(all_dates).isoformat()]
    return out


# ---------------------------------------------------------------- transactions layout (secondary)
def _parse_transactions(grid: List[List[Any]], mapping: Dict[str, Any], meta: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Daily Master 'Main' transaction list: B = Value_Date, I = Amount, K = Process_Status,
    L = Cash_Flow_Type, O = Desc, from row 19. Account column configurable (unknown by default)."""
    t = mapping.get("transactions", {})
    cols = t.get("columns", {})
    aliases = mapping.get("account_aliases", {})
    i_date = col_index(cols.get("value_date", "B"))
    i_amt = col_index(cols.get("amount", "I"))
    i_status = col_index(cols["process_status"]) if cols.get("process_status") else None
    i_type = col_index(cols["cash_flow_type"]) if cols.get("cash_flow_type") else None
    i_desc = col_index(cols["desc"]) if cols.get("desc") else None
    i_acct = col_index(cols["account"]) if cols.get("account") else None
    i_uid = col_index(cols["unique_id"]) if cols.get("unique_id") else None
    prefixes = mapping.get("unique_id_entity_prefixes", {}) or {}
    amap = {str(k).strip().lower(): v for k, v in (t.get("account_value_map") or {}).items()}
    inc = [v.lower() for v in t.get("include_process_status", [])]
    exc = [v.lower() for v in t.get("exclude_process_status", [])]
    excl = compile_patterns(mapping.get("exclude_patterns"))
    meta["excluded_investment_rows"] = 0
    if i_acct is None and i_uid is None:
        meta["warnings"].append("Daily Master transactions: no account column configured (account column unknown); rows cannot be assigned to 4ZT2/4ZTI")
    out: List[Dict[str, Any]] = []
    skipped = 0
    dates = []
    for r_i in range(int(t.get("first_data_row", 19)) - 1, len(grid)):
        row = grid[r_i]
        d = parse_date(_cell(row, i_date))
        if d is None:
            continue
        status = clean_text(_cell(row, i_status)).lower() if i_status is not None else ""
        if (inc and status not in inc) or (status and status in exc):
            skipped += 1
            continue
        ctype = clean_text(_cell(row, i_type)) if i_type is not None else ""
        desc_for_filter = _cell(row, i_desc) if i_desc is not None else None
        if (ctype and ctype.lower() == "investment") or (excl and matches_exclusion([desc_for_filter, ctype], excl)):
            meta["excluded_investment_rows"] += 1
            continue  # investment rows are always excluded
        v = parse_number(_cell(row, i_amt))
        if v is None or v == 0:
            continue
        acct = None
        if i_acct is not None:
            raw = clean_text(_cell(row, i_acct))
            acct = normalize_account(amap.get(raw.lower(), raw), aliases)
        if acct is None and i_uid is not None and prefixes:
            uid = clean_text(_cell(row, i_uid)).lower()
            for pfx in sorted(prefixes, key=len, reverse=True):
                if uid.startswith(str(pfx).lower()):
                    acct = normalize_account(prefixes[pfx])
                    break
        desc = clean_text(_cell(row, i_desc)) if i_desc is not None else ""
        dates.append(d)
        out.append({"date": d, "account": acct, "label": desc or ctype, "amount": v,
                    "source": None, "is_actual": None, "line_key": None,
                    "cash_flow_type": ctype or None, "origin": "daily_master_transactions", "row": r_i + 1})
    meta["rows_skipped_non_flow"] = skipped
    if meta["excluded_investment_rows"]:
        meta.setdefault("footnotes", []).append(
            f"Excluded {meta['excluded_investment_rows']} investment rows from the Daily Master transaction list; "
            "only operating cash flows are shown.")
    if dates:
        meta["dates_covered"] = [min(dates).isoformat(), max(dates).isoformat()]
    return out


def load_daily_master(path: Any, mapping: Optional[Dict[str, Any]] = None) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """Load and normalize Daily Master flow rows. Returns (records, meta)."""
    mapping = mapping or load_mapping()
    p = Path(path)
    meta: Dict[str, Any] = {"file": p.name, "sheet": mapping.get("sheet"), "warnings": []}
    grid = _read_grid(p, mapping.get("sheet"))
    layout = detect_layout(grid, mapping)
    meta["layout"] = layout
    if layout == "wide":
        records = _parse_wide(grid, mapping, meta)
    elif layout == "transactions":
        records = _parse_transactions(grid, mapping, meta)
    else:
        records = _parse_long(grid, mapping, meta)
    unknown = sum(1 for r in records if r["account"] is None)
    if unknown:
        meta["warnings"].append(f"Daily Master: {unknown} flow values have no recognizable account (4ZT2/4ZTI)")
    meta["records"] = len(records)
    meta["unit"] = (mapping.get(layout, {}) or {}).get("unit", "USD millions")
    return records, meta
