"""Reader for Christian's per-bank 'Bank Exposure Allocation' workbook (direct bank limits).

The workbook lives on Christian's OneDrive / work computer and must NEVER be committed to git
(.xlsx / .xlsm are git-ignored). This module only reads it (openpyxl, read_only, data_only).

Default layout (all configurable via bank_exposure/config/limits.json -> "direct_bank_limits"):
  folder glob : Bank Allocation for Dashboard - *.xlsx   (latest month in the filename wins)
  sheet       : Bank Allocations
  A1 title, A2 'Bank Exposure Allocation', A3 'As of', B3 as-of date / month
  C5 units label ('$Millions')
  header row 6: A 'Country', B 'Bloomberg Bank Name', C 'Total', D 'Comments'
  data from row 7 until the first fully blank row.

A synthetic CSV with the same grid layout is also accepted (used by the committed samples).
"""

from __future__ import annotations

import csv
import datetime as dt
import glob as globmod
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

DEFAULT_LAYOUT: Dict[str, Any] = {
    "folder": None,
    "folder_relative_to_onedrive": (
        "Documents - GCM/Month End/Cash and CP Forecast/Cash_Forecast_Manager/inputs/Bank Allocation for dashboard"
    ),
    "file_glob": "Bank Allocation for Dashboard - *.xlsx",
    "sheet_name": "Bank Allocations",
    "header_row": 6,
    "data_start_row": 7,
    "columns": {"country": "A", "bloomberg_bank_name": "B", "limit": "C", "comments": "D"},
    "as_of_cell": "B3",
    "units_cell": "C5",
    "default_unit": "millions",
}

MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], start=1)}


def layout_from_config(limits_cfg: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    cfg = dict(DEFAULT_LAYOUT)
    user = (limits_cfg or {}).get("direct_bank_limits") or {}
    for k, v in user.items():
        if k == "columns" and isinstance(v, dict):
            cols = dict(cfg["columns"])
            cols.update(v)
            cfg["columns"] = cols
        elif v is not None or k == "folder":
            cfg[k] = v
    return cfg


def col_index(letter: str) -> int:
    n = 0
    for ch in str(letter).strip().upper():
        n = n * 26 + (ord(ch) - 64)
    return n - 1


def cell_ref(ref: str) -> Tuple[int, int]:
    m = re.match(r"^\s*([A-Za-z]+)\s*(\d+)\s*$", str(ref))
    if not m:
        raise ValueError(f"bad cell reference {ref!r}")
    return int(m.group(2)) - 1, col_index(m.group(1))


def parse_month_year(value: Any) -> Optional[Tuple[int, int]]:
    """Return (year, month) from a date, datetime, 'December 2024', 'Dec 2026', 'Dec-26', '2026-12'."""
    if value is None:
        return None
    if isinstance(value, (dt.datetime, dt.date)):
        return value.year, value.month
    s = str(value).strip()
    if not s:
        return None
    m = re.search(r"(\d{4})-(\d{1,2})", s)
    if m:
        return int(m.group(1)), int(m.group(2))
    m = re.search(r"([A-Za-z]{3,9})[\s\-_/'.]*(\d{2,4})", s)
    if m and m.group(1)[:3].lower() in MONTHS:
        y = int(m.group(2))
        return (2000 + y if y < 100 else y), MONTHS[m.group(1)[:3].lower()]
    m = re.search(r"(\d{1,2})/(\d{1,2})/(\d{2,4})", s)
    if m:
        y = int(m.group(3))
        return (2000 + y if y < 100 else y), int(m.group(1))
    return None


def _fmt_as_of(value: Any) -> Optional[str]:
    if value is None:
        return None
    if isinstance(value, dt.datetime):
        return value.date().isoformat()
    if isinstance(value, dt.date):
        return value.isoformat()
    s = str(value).strip()
    return s or None


def resolve_source(source: Any = None, folder: Any = None, file_glob: str = DEFAULT_LAYOUT["file_glob"]) -> Tuple[Optional[Path], List[str]]:
    """Explicit file path wins; otherwise pick the latest file matching file_glob in the folder
    (latest = newest month/year parsed from the filename, then newest modification time)."""
    notes: List[str] = []
    if source:
        p = Path(source)
        if p.is_file():
            return p, notes
        if p.is_dir():
            folder = p
        else:
            notes.append(f"source file not found: {p.name}")
            return None, notes
    if not folder:
        return None, notes
    files = [Path(f) for f in globmod.glob(str(Path(folder) / file_glob)) if not Path(f).name.startswith("~$")]
    if not files:
        notes.append(f"no file matching {file_glob!r} in the configured folder")
        return None, notes

    def key(f: Path):
        my = parse_month_year(f.stem.split(" - ")[-1])
        return (my or (0, 0), f.stat().st_mtime)

    files.sort(key=key)
    if len(files) > 1:
        notes.append(f"{len(files)} files match {file_glob!r}; using {files[-1].name}")
    return files[-1], notes


def _read_grid(path: Path, sheet_name: str) -> List[List[Any]]:
    if path.suffix.lower() == ".csv":
        with path.open(encoding="utf-8-sig", newline="") as fh:
            return [list(r) for r in csv.reader(fh)]
    import openpyxl
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        if sheet_name not in wb.sheetnames:
            raise KeyError(f"sheet {sheet_name!r} not found (sheets: {wb.sheetnames})")
        ws = wb[sheet_name]
        return [list(r) for r in ws.iter_rows(values_only=True)]
    finally:
        wb.close()


def _get(grid: List[List[Any]], r: int, c: int) -> Any:
    if 0 <= r < len(grid) and 0 <= c < len(grid[r]):
        v = grid[r][c]
        if isinstance(v, str):
            v = v.strip()
            return v if v != "" else None
        return v
    return None


def _num(v: Any) -> Optional[float]:
    if v is None:
        return None
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return float(v)
    s = str(v).replace(",", "").replace("$", "").strip()
    if s in ("", "-"):
        return None
    try:
        return float(s)
    except ValueError:
        return None


def unit_multiplier(label: Any, default_unit: str = "millions") -> Tuple[float, str]:
    s = str(label or "").lower()
    if "billion" in s or "$bn" in s:
        return 1_000_000_000.0, "billions"
    if "million" in s or "$mm" in s or "$m" in s:
        return 1_000_000.0, "millions"
    if "thousand" in s or "$000" in s:
        return 1_000.0, "thousands"
    if label is not None and re.search(r"\d", s):
        return 1.0, "dollars"
    return (1_000_000.0, "millions") if default_unit == "millions" else (1.0, default_unit)


def read_bank_limits(path: Any, layout: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Parse one limits workbook / synthetic CSV. Returns rows with limits in dollars."""
    lay = dict(DEFAULT_LAYOUT)
    lay.update(layout or {})
    p = Path(path)
    grid = _read_grid(p, lay["sheet_name"])
    warnings: List[str] = []

    ar, ac = cell_ref(lay["as_of_cell"])
    as_of_raw = _get(grid, ar, ac)
    as_of = _fmt_as_of(as_of_raw)
    ur, uc = cell_ref(lay["units_cell"])
    units_label = _get(grid, ur, uc)
    mult, unit = unit_multiplier(units_label, lay.get("default_unit", "millions"))
    if units_label is None:
        warnings.append(f"units label missing at {lay['units_cell']}; assumed {unit}")

    file_my = parse_month_year(p.stem.split(" - ")[-1]) if " - " in p.stem else parse_month_year(p.stem)
    asof_my = parse_month_year(as_of_raw)
    mismatch = bool(file_my and asof_my and file_my != asof_my)
    if as_of is None:
        warnings.append(f"'As of' cell {lay['as_of_cell']} is empty")
    elif asof_my is None:
        warnings.append(f"'As of' cell {lay['as_of_cell']} ({as_of!r}) could not be read as a month")
    if mismatch:
        warnings.append(
            f"'As of' cell {lay['as_of_cell']} says {as_of!r} but the filename {p.name!r} indicates "
            f"{dt.date(file_my[0], file_my[1], 1).strftime('%b %Y')}; check which allocation month is current."
        )

    cols = {k: col_index(v) for k, v in lay["columns"].items()}
    hdr_i = int(lay["header_row"]) - 1
    hdr = {k: _get(grid, hdr_i, c) for k, c in cols.items()}
    if not (hdr.get("bloomberg_bank_name") and "bank" in str(hdr.get("bloomberg_bank_name")).lower()):
        warnings.append(f"header row {lay['header_row']} column {lay['columns']['bloomberg_bank_name']} is "
                        f"{hdr.get('bloomberg_bank_name')!r}; expected 'Bloomberg Bank Name'")

    rows: List[Dict[str, Any]] = []
    for i in range(int(lay["data_start_row"]) - 1, len(grid)):
        vals = {k: _get(grid, i, c) for k, c in cols.items()}
        if all(v is None for v in vals.values()):
            break
        name = vals.get("bloomberg_bank_name")
        if name is None:
            if vals.get("limit") is not None:
                warnings.append(f"row {i + 1}: limit without a Bloomberg Bank Name; skipped")
            continue
        lim = _num(vals.get("limit"))
        if lim is None:
            warnings.append(f"row {i + 1}: {name!r} has no numeric limit; skipped")
            continue
        rows.append({
            "row": i + 1,
            "country": vals.get("country"),
            "bloomberg_bank_name": str(name).strip(),
            "limit_usd": round(lim * mult, 2),
            "comment": (str(vals["comments"]).strip() if vals.get("comments") is not None else None),
        })
    return {
        "source_file": p.name,
        "sheet_name": lay["sheet_name"] if p.suffix.lower() != ".csv" else None,
        "as_of": as_of,
        "as_of_month": f"{asof_my[0]:04d}-{asof_my[1]:02d}" if asof_my else None,
        "filename_month": f"{file_my[0]:04d}-{file_my[1]:02d}" if file_my else None,
        "as_of_mismatch": mismatch,
        "units_label": units_label,
        "unit": unit,
        "rows": rows,
        "warnings": warnings,
    }
