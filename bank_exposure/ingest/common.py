"""Shared helpers for the ingest layer (standard library only)."""

from __future__ import annotations

import datetime as dt
import math
import re
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional

USER_AGENT = "Mozilla/5.0"
TIMEOUT_S = 45

MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}


def now_iso() -> str:
    return dt.datetime.now().astimezone().replace(microsecond=0).isoformat()


def parse_date_any(s: Any) -> Optional[str]:
    """Parse '24-Dec-2026', '30 Nov 2026', '30.11.2026', '2026-12-24', '12/18/26' -> 'YYYY-MM-DD'."""
    if s is None:
        return None
    if isinstance(s, (dt.datetime, dt.date)):
        return (s.date() if isinstance(s, dt.datetime) else s).isoformat()
    s = str(s).strip().strip('"')
    if not s:
        return None
    m = re.search(r"(\d{1,2})[-\s]([A-Za-z]{3})[a-z]*[-\s](\d{4})", s)
    if m and m.group(2).lower() in MONTHS:
        return dt.date(int(m.group(3)), MONTHS[m.group(2).lower()], int(m.group(1))).isoformat()
    m = re.search(r"(\d{1,2})\.(\d{1,2})\.(\d{4})", s)
    if m:
        return dt.date(int(m.group(3)), int(m.group(2)), int(m.group(1))).isoformat()
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})", s)
    if m:
        return dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3))).isoformat()
    m = re.match(r"^(\d{1,2})/(\d{1,2})/(\d{2}|\d{4})$", s.split(" ")[0])
    if m:
        y = int(m.group(3))
        y += 2000 if y < 100 else 0
        return dt.date(y, int(m.group(1)), int(m.group(2))).isoformat()
    return None


def fetch_text(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "*/*"})
    with urllib.request.urlopen(req, timeout=TIMEOUT_S) as resp:
        raw = resp.read()
    return raw.decode("utf-8-sig", errors="replace")


def to_float(s: Any) -> Optional[float]:
    """Lenient number parse; returns None for blanks / NaN / non-numeric."""
    if s is None:
        return None
    if isinstance(s, (int, float)):
        f = float(s)
        return None if math.isnan(f) else f
    t = str(s).replace(",", "").replace("$", "").replace("%", "").strip()
    if not t or t.lower() in ("nan", "none", "-", "n/a"):
        return None
    neg = t.startswith("(") and t.endswith(")")
    t = t.strip("()")
    try:
        v = float(t)
    except ValueError:
        return None
    return -v if neg else v


def num(s: Any) -> float:
    v = to_float(s)
    return 0.0 if v is None else v


def pct(part: float, total: float) -> float:
    return round(100.0 * part / total, 4) if total else 0.0


def clean_str(v: Any) -> str:
    if v is None:
        return ""
    if isinstance(v, float) and math.isnan(v):
        return ""
    s = str(v).replace("\xa0", " ").strip()
    return "" if s.lower() in ("nan", "none", "nat", "(blank)", "blank", "n/a", "#n/a") else s


def norm_key(s: Any) -> str:
    """Upper-case, alphanumerics only - for tolerant label matching."""
    return re.sub(r"[^A-Z0-9]", "", clean_str(s).upper())


def inbox_file(inbox_dir: Path, patterns: List[str], suffixes: Optional[List[str]] = None) -> Optional[Path]:
    if not inbox_dir.exists():
        return None
    cands = [p for p in inbox_dir.iterdir() if p.is_file() and not p.name.startswith(".")
             and any(k in p.name.lower() for k in patterns)
             and (suffixes is None or p.suffix.lower() in suffixes)]
    return max(cands, key=lambda p: p.stat().st_mtime) if cands else None


def records_from(obj: Any) -> List[Dict[str, Any]]:
    """Accept a pandas DataFrame, a list of dicts, or a dict of lists -> list of dicts."""
    if obj is None:
        return []
    if hasattr(obj, "to_dict") and hasattr(obj, "columns"):  # pandas DataFrame
        return [dict(r) for r in obj.to_dict(orient="records")]
    if isinstance(obj, dict):
        if all(isinstance(v, (list, tuple)) for v in obj.values()):
            keys = list(obj)
            n = len(obj[keys[0]]) if keys else 0
            return [{k: obj[k][i] for k in keys} for i in range(n)]
        return [dict(obj)]
    return [dict(r) for r in obj]


def pick(row: Dict[str, Any], *names: str) -> Any:
    """Case/space-insensitive column lookup."""
    lut = {norm_key(k): k for k in row}
    for n in names:
        k = lut.get(norm_key(n))
        if k is not None:
            return row[k]
    return None


def has_col(row: Dict[str, Any], *names: str) -> bool:
    lut = {norm_key(k) for k in row}
    return any(norm_key(n) in lut for n in names)
