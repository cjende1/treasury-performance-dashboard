"""Bloomberg Portfolio Manager (PM) export -> normalized holdings.

Expected PM columns (header names matched case-insensitively):
Account Code, Issuer, Name, Ticker, Maturity, Price, Position, MV(N), Maturity (Days From Today),
Last Trade Date, M-Mkt Short Moody's Rating, Moody's Outlook Rating, M-Mkt Program S&P Rating,
FullPCname, S&P Rating Outlook, Industry Group, Ask Yield Value, Industry Subgroup.

Units follow the cp-maturity-ladder engine: CP ``Position`` is in thousands (x1,000 = dollars);
MMF / LVNAV ``Position`` is in dollars. A row is MMF / LVNAV when Industry Group contains
'Money Market Fund', or Maturity is blank, or Price is blank / 0. ``MV(N)`` (same unit as
Position) is used as market value when present, otherwise Position.

Accepts a pandas DataFrame, a list of dicts, or a path to .xlsx / .csv.
"""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Any, Dict, List, Optional

from .blotter_funds import normalize_account
from .common import clean_str, has_col, norm_key, parse_date_any, pick, records_from, to_float

PM_REQUIRED_HINT = ("Account Code", "Position")


def is_pm_shaped(obj: Any) -> bool:
    rows = records_from(obj) if not isinstance(obj, (str, Path)) else []
    return bool(rows) and has_col(rows[0], "Account Code") and has_col(rows[0], "Position")


def _read_path(path: Path) -> List[Dict[str, Any]]:
    if path.suffix.lower() == ".csv":
        with path.open(encoding="utf-8-sig", newline="") as fh:
            rows = list(csv.reader(fh))
    else:
        import openpyxl  # only needed when reading .xlsx directly
        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
        rows = [list(r) for r in wb.worksheets[0].iter_rows(values_only=True)]
        wb.close()
    hdr_i = None
    for i, r in enumerate(rows[:25]):
        keys = {norm_key(c) for c in r if c is not None}
        if "ACCOUNTCODE" in keys and "POSITION" in keys:
            hdr_i = i
            break
    if hdr_i is None:
        raise ValueError(f"{path}: PM headers ('Account Code', 'Position') not found")
    hdr = [clean_str(c) for c in rows[hdr_i]]
    return [dict(zip(hdr, r)) for r in rows[hdr_i + 1:]]


def is_fund_row(maturity: Any, price: Any, industry_group: str) -> bool:
    if "MONEYMARKETFUND" in norm_key(industry_group):
        return True
    if parse_date_any(maturity) is None:
        return True
    p = to_float(price)
    if p is None or abs(p) < 1e-12:
        return True
    return False


def load_portfolio_manager(pm: Any, cp_position_unit: str = "thousands") -> Dict[str, List[Dict[str, Any]]]:
    """Return {"cp": [...], "funds": [...]} normalized rows.

    cp_position_unit: 'thousands' (Bloomberg PM default) or 'dollars'.
    """
    rows = _read_path(Path(pm)) if isinstance(pm, (str, Path)) else records_from(pm)
    cp_mult = 1000.0 if cp_position_unit == "thousands" else 1.0
    cp: List[Dict[str, Any]] = []
    funds: List[Dict[str, Any]] = []
    for row in rows:
        acct_raw = clean_str(pick(row, "Account Code"))
        first = clean_str(next(iter(row.values()), ""))
        if not acct_raw or acct_raw.upper() in ("MULTI", "TOTAL") or first.lower() == "total":
            continue
        pos = to_float(pick(row, "Position"))
        if pos is None or abs(pos) < 1e-12:
            continue
        mv = to_float(pick(row, "MV(N)", "MV"))
        base = mv if mv not in (None, 0) else pos
        ig = clean_str(pick(row, "Industry Group"))
        maturity = pick(row, "Maturity")
        price = pick(row, "Price")
        rec = {
            "account": normalize_account(acct_raw),
            "account_raw": acct_raw,
            "ticker": clean_str(pick(row, "Ticker")).upper(),
            "issuer": clean_str(pick(row, "Issuer")),
            "name": clean_str(pick(row, "Name")),
            "parent": clean_str(pick(row, "FullPCname")),
            "industry_group": ig,
            "industry_subgroup": clean_str(pick(row, "Industry Subgroup")),
            "moodys": clean_str(pick(row, "M-Mkt Short Moody's Rating", "Moody's Short Term Rating")),
            "sp": clean_str(pick(row, "M-Mkt Program S&P Rating", "S&P Short Term Rating")),
            "maturity": parse_date_any(maturity),
            "trade_date": parse_date_any(pick(row, "Last Trade Date", "Trade Date")),
        }
        if is_fund_row(maturity, price, ig):
            rec.update({"fund_label": rec["name"] or rec["issuer"] or rec["ticker"], "balance": float(pos),
                        "mv": float(base)})
            funds.append(rec)
        else:
            rec.update({"amount": float(pos) * cp_mult, "mv": float(base) * cp_mult, "source": "PM"})
            cp.append(rec)
    return {"cp": cp, "funds": funds}
