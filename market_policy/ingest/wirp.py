"""Ingest daily Bloomberg WIRP CSV/Excel exports with configurable column mapping."""

from __future__ import annotations

import csv
import json
from datetime import date, datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

CONFIG_PATH = Path(__file__).resolve().parent.parent / "config" / "wirp_columns.json"


def load_wirp_config(config_path: Optional[Path] = None) -> Dict[str, Any]:
    path = Path(config_path) if config_path else CONFIG_PATH
    return json.loads(path.read_text(encoding="utf-8"))


def _resolve_column(headers: List[str], candidates: List[str]) -> Optional[str]:
    norm = {h.strip().lower(): h for h in headers if h}
    for cand in candidates:
        if cand.strip().lower() in norm:
            return norm[cand.strip().lower()]
    return None


def _parse_float(val: Any, default: float = 0.0) -> float:
    if val is None or val == "":
        return default
    s = str(val).strip().replace("%", "").replace(",", "")
    return float(s) if s else default


def _parse_date(val: Any) -> str:
    if isinstance(val, datetime):
        return val.date().isoformat()
    if isinstance(val, date):
        return val.isoformat()
    s = str(val).strip()
    for fmt in ("%Y-%m-%d", "%m/%d/%Y", "%m/%d/%y", "%Y/%m/%d", "%d-%b-%Y"):
        try:
            return datetime.strptime(s, fmt).date().isoformat()
        except ValueError:
            continue
    return s


def _normalize_probs(cut: float, hold: float, hike: float) -> Tuple[float, float, float]:
    total = cut + hold + hike
    if 0 < total <= 1.05:
        cut, hold, hike = cut * 100.0, hold * 100.0, hike * 100.0
    return round(cut, 2), round(hold, 2), round(hike, 2)


def _read_rows(path: Path) -> Tuple[List[str], List[Dict[str, Any]]]:
    suffix = path.suffix.lower()
    if suffix == ".csv":
        with path.open("r", encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f)
            headers = list(reader.fieldnames or [])
            return headers, list(reader)
    if suffix in (".xlsx", ".xlsm", ".xls"):
        try:
            import openpyxl  # type: ignore
        except ImportError as exc:
            raise RuntimeError("openpyxl is required to read Excel WIRP files; convert to CSV or install openpyxl") from exc
        wb = openpyxl.load_workbook(path, data_only=True, read_only=True)
        ws = wb.active
        rows_iter = ws.iter_rows(values_only=True)
        raw_headers = next(rows_iter, None)
        if not raw_headers:
            return [], []
        headers = [str(h).strip() if h is not None else "" for h in raw_headers]
        rows = [dict(zip(headers, r)) for r in rows_iter if any(v is not None for v in r)]
        return headers, rows
    raise ValueError(f"Unsupported WIRP file format: {path.suffix}")


def ingest_wirp(
    file_path: Path | str,
    as_of_override: Optional[str] = None,
    config_path: Optional[Path] = None,
) -> Dict[str, Any]:
    """Read a Bloomberg WIRP CSV/Excel file and return normalized policy data."""
    path = Path(file_path)
    cfg = load_wirp_config(config_path)
    col_cfg = cfg["columns"]
    headers, raw_rows = _read_rows(path)

    col_map = {field: _resolve_column(headers, cands) for field, cands in col_cfg.items()}
    required = ("meeting_date", "implied_rate_pct", "prob_cut_pct", "prob_hold_pct", "prob_hike_pct")
    missing = [f for f in required if col_map.get(f) is None]
    if missing:
        raise ValueError(f"WIRP file {path.name} missing required columns: {missing} (headers={headers})")

    warnings: List[Dict[str, str]] = []
    meetings: List[Dict[str, Any]] = []
    as_of_detected: Optional[str] = None
    current_rate: Optional[float] = None

    for row in raw_rows:
        mdate_raw = row.get(col_map["meeting_date"])
        if not mdate_raw:
            continue
        mdate = _parse_date(mdate_raw)
        if col_map.get("as_of") and row.get(col_map["as_of"]) and not as_of_detected:
            as_of_detected = _parse_date(row[col_map["as_of"]])
        if col_map.get("current_rate_pct") and row.get(col_map["current_rate_pct"]) not in (None, ""):
            current_rate = _parse_float(row[col_map["current_rate_pct"]])

        imp_rate = round(_parse_float(row.get(col_map["implied_rate_pct"])), 4)
        p_cut, p_hold, p_hike = _normalize_probs(
            _parse_float(row.get(col_map["prob_cut_pct"])),
            _parse_float(row.get(col_map["prob_hold_pct"])),
            _parse_float(row.get(col_map["prob_hike_pct"])),
        )
        prob_sum = round(p_cut + p_hold + p_hike, 2)
        if abs(prob_sum - 100.0) > 2.0:
            warnings.append({
                "level": "warn",
                "code": "WIRP_PROB_SUM",
                "text": f"WIRP probabilities for {mdate} sum to {prob_sum:.1f}% (expected ~100%).",
            })

        imp_chg = (
            round(_parse_float(row.get(col_map["implied_change_bps"])), 2)
            if col_map.get("implied_change_bps") and row.get(col_map["implied_change_bps"]) not in (None, "")
            else (round((imp_rate - current_rate) * 100.0, 2) if current_rate is not None else 0.0)
        )
        num_moves = (
            round(_parse_float(row.get(col_map["num_hikes_cuts"])), 2)
            if col_map.get("num_hikes_cuts") and row.get(col_map["num_hikes_cuts"]) not in (None, "")
            else round(imp_chg / 25.0, 2)
        )
        meetings.append({
            "meeting_date": mdate,
            "implied_rate_pct": imp_rate,
            "prob_cut_pct": p_cut,
            "prob_hold_pct": p_hold,
            "prob_hike_pct": p_hike,
            "implied_change_bps": imp_chg,
            "num_hikes_cuts": num_moves,
        })

    meetings.sort(key=lambda m: m["meeting_date"])
    as_of = as_of_override or as_of_detected or date.today().isoformat()
    as_of_dt = date.fromisoformat(as_of)

    for m in meetings:
        try:
            m["days_away"] = (date.fromisoformat(m["meeting_date"]) - as_of_dt).days
        except ValueError:
            m["days_away"] = None

    upcoming = [m for m in meetings if m.get("days_away") is None or m["days_away"] >= 0]
    next_meeting = upcoming[0] if upcoming else (meetings[0] if meetings else None)

    return {
        "source": "bloomberg_wirp",
        "as_of": as_of,
        "current_rate_pct": round(current_rate, 4) if current_rate is not None else 4.33,
        "next_meeting": next_meeting,
        "meetings": meetings,
        "warnings": warnings,
    }
