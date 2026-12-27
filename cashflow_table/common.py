"""Shared helpers for the cash flow table module (stdlib only)."""
from __future__ import annotations

import datetime as dt
import math
import re
from typing import Any, Dict, Iterable, List, Optional

ACCOUNT_ONSHORE = "4ZT2"
ACCOUNT_OFFSHORE = "4ZTI"  # letter I; older files write 4ZT1
ACCOUNT_ENTITY = {ACCOUNT_ONSHORE: "Onshore", ACCOUNT_OFFSHORE: "Offshore"}
ENTITY_ACCOUNT = {"Onshore": ACCOUNT_ONSHORE, "Offshore": ACCOUNT_OFFSHORE}
SCOPES = ("combined", "onshore", "offshore")
SCOPE_ACCOUNT = {"onshore": ACCOUNT_ONSHORE, "offshore": ACCOUNT_OFFSHORE}

DEFAULT_ALIASES = {
    "4zt2": "4ZT2", "4zt1": "4ZTI", "4zti": "4ZTI",
    "onshore": "4ZT2", "offshore": "4ZTI",
}


def normalize_account(value: Any, aliases: Optional[Dict[str, str]] = None) -> Optional[str]:
    """Map an account / entity label to '4ZT2' or '4ZTI'. Returns None if unknown.

    Accepts 4ZT1 (legacy) and 4ZTI for offshore, and 'Onshore' / 'Offshore'.
    'Domestic' is accepted as a legacy synonym of Onshore on ingest only; it is never displayed.
    """
    if value is None:
        return None
    s = str(value).strip()
    if not s:
        return None
    table = dict(DEFAULT_ALIASES)
    for k, v in (aliases or {}).items():
        table[str(k).strip().lower()] = v
    key = s.lower()
    if key in table:
        return normalize_account_code(table[key])
    if key == "domestic":
        return ACCOUNT_ONSHORE
    # tolerate labels such as "Onshore (4ZT2)" or "Offshore 4ZT1"
    if "4zt2" in key or "onshore" in key:
        return ACCOUNT_ONSHORE
    if "4zti" in key or "4zt1" in key or "offshore" in key:
        return ACCOUNT_OFFSHORE
    return None


def normalize_account_code(code: Any) -> Optional[str]:
    c = str(code).strip().upper()
    if c == "4ZT2":
        return ACCOUNT_ONSHORE
    if c in ("4ZTI", "4ZT1"):
        return ACCOUNT_OFFSHORE
    return None


def parse_date(value: Any) -> Optional[dt.date]:
    if value is None or value == "":
        return None
    if isinstance(value, dt.datetime):
        return value.date()
    if isinstance(value, dt.date):
        return value
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        # Excel serial date (1900 system)
        if 20000 < float(value) < 80000:
            return dt.date(1899, 12, 30) + dt.timedelta(days=int(value))
        return None
    s = str(value).strip()
    for fmt in ("%Y-%m-%d", "%m/%d/%Y", "%m/%d/%y", "%Y/%m/%d", "%d-%b-%Y", "%d-%b-%y", "%Y-%m-%dT%H:%M:%S"):
        try:
            return dt.datetime.strptime(s[:19] if "T" in s else s, fmt).date()
        except ValueError:
            continue
    return None


def parse_number(value: Any) -> Optional[float]:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value) if math.isfinite(float(value)) else None
    s = str(value).strip()
    if not s or s in ("-", "—", "n/a", "N/A"):
        return None
    neg = s.startswith("(") and s.endswith(")")
    s = s.strip("()").replace(",", "").replace("$", "").replace("−", "-").strip()
    try:
        v = float(s)
    except ValueError:
        return None
    if not math.isfinite(v):
        return None
    return -v if neg else v


def parse_bool(value: Any) -> Optional[bool]:
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        return value
    s = str(value).strip().lower()
    if s in ("true", "1", "yes", "y", "actual", "a"):
        return True
    if s in ("false", "0", "no", "n", "forecast", "f"):
        return False
    return None


def clean_text(value: Any) -> str:
    if value is None:
        return ""
    return re.sub(r"\s+", " ", str(value)).strip()


def col_index(col: Any) -> int:
    """'A' -> 0, 'D' -> 3, or a 1-based int -> 0-based."""
    if isinstance(col, int):
        return col - 1
    s = str(col).strip().upper()
    if s.isdigit():
        return int(s) - 1
    n = 0
    for ch in s:
        n = n * 26 + (ord(ch) - 64)
    return n - 1


def business_days_between(a: dt.date, b: dt.date) -> int:
    """Business days (Mon-Fri) strictly after a up to and including b; 0 if b <= a."""
    if b <= a:
        return 0
    n, d = 0, a
    while d < b:
        d += dt.timedelta(days=1)
        if d.weekday() < 5:
            n += 1
    return n


def is_num(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def compile_patterns(patterns: Optional[List[str]]) -> List[Any]:
    """Compile case-insensitive regex patterns; invalid patterns are skipped."""
    out = []
    for pat in patterns or []:
        try:
            out.append(re.compile(str(pat), re.IGNORECASE))
        except re.error:
            continue
    return out


def matches_exclusion(texts: Iterable[Any], compiled: List[Any]) -> bool:
    """True when any text matches any compiled exclusion pattern."""
    for t in texts:
        s = clean_text(t)
        if s and any(p.search(s) for p in compiled):
            return True
    return False
