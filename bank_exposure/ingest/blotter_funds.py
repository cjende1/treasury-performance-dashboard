"""Trading-blotter inputs: money-market / LVNAV fund balances and CP trades.

The work agent wires its own blotter loader; these helpers only normalize shapes.

Fund balances - accepted shapes (list of dicts or DataFrame):
    {"account": "4ZTI", "fund": "SSB DIR", "balance": 1500000000}
  aliases: account|Account Code|acct ; fund|fund_label|label|name|Fund ; balance|amount|Balance
  Balances are in dollars.

CP trades (blotter) - accepted shapes:
    {"account": "4ZT2", "ticker": "SYNBKA", "issuer": "...", "amount": 50000000}
  aliases: amount|Amount|position ; maturity|Maturity Date. Amounts are in dollars unless
  ``amount_unit='millions'`` is passed.

Accounts: Onshore = 4ZT2; Offshore = 4ZTI (the blotter sometimes prints it as '4ZT1').
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

from .common import clean_str, norm_key, parse_date_any, pick, records_from, to_float

HERE = Path(__file__).resolve().parent.parent
FUND_MAP_PATH = HERE / "fund_map.json"

ONSHORE = "onshore"
OFFSHORE = "offshore"


def normalize_account(v: Any) -> str:
    k = norm_key(v)
    if k in ("4ZT2", "ONSHORE"):
        return ONSHORE
    if k in ("4ZTI", "4ZT1", "OFFSHORE"):  # blotter prints the letter I as '1'
        return OFFSHORE
    return k.lower() or "unknown"


def load_fund_map(path: Optional[Path] = None) -> Dict[str, Any]:
    return json.loads(Path(path or FUND_MAP_PATH).read_text(encoding="utf-8"))


def strip_account_prefix(label: str) -> str:
    k = norm_key(label)
    for pre in ("4ZT2", "4ZTI", "4ZT1"):
        if k.startswith(pre) and len(k) > len(pre):
            return k[len(pre):]
    return k


def resolve_fund_label(label: str, fund_map: Dict[str, Any]) -> Dict[str, Any]:
    """Map a blotter / PM fund label to a look-through fund id.

    Returns {"fund_id": str|None, "is_ssb_dir": bool, "no_lookthrough": bool}.
    """
    k = strip_account_prefix(label)
    ssb = {norm_key(x) for x in fund_map.get("ssb_dir_labels", [])}
    if k in ssb:
        return {"fund_id": "state_street_usd_lvnav", "is_ssb_dir": True, "no_lookthrough": False}
    for fid, f in fund_map.get("funds", {}).items():
        labels = {norm_key(x) for x in f.get("labels", [])} | {norm_key(f.get("short_name", ""))}
        if k in labels:
            return {"fund_id": fid, "is_ssb_dir": False, "no_lookthrough": False}
    for fid, f in fund_map.get("funds", {}).items():
        for lab in f.get("labels", []):
            lk = norm_key(lab)
            if len(lk) >= 3 and lk in k:
                return {"fund_id": fid, "is_ssb_dir": False, "no_lookthrough": False}
    nolt = {norm_key(x) for x in fund_map.get("no_lookthrough_labels", [])}
    return {"fund_id": None, "is_ssb_dir": False, "no_lookthrough": k in nolt or True}


def normalize_fund_balances(fund_balances: Any) -> List[Dict[str, Any]]:
    out = []
    for r in records_from(fund_balances):
        bal = to_float(pick(r, "balance", "amount", "Balance $", "market value"))
        if bal is None:
            continue
        label = clean_str(pick(r, "fund", "fund_label", "label", "name", "Fund"))
        fid = clean_str(pick(r, "fund_id"))
        out.append({
            "account": normalize_account(pick(r, "account", "Account Code", "acct")),
            "fund_label": label or fid,
            "fund_id": fid or None,
            "balance": float(bal),
        })
    return out


def normalize_cp_trades(cp_trades: Any, amount_unit: str = "dollars") -> List[Dict[str, Any]]:
    mult = 1_000_000.0 if amount_unit == "millions" else 1000.0 if amount_unit == "thousands" else 1.0
    out = []
    for r in records_from(cp_trades):
        amt = to_float(pick(r, "amount", "position", "mv", "MV(N)"))
        if amt is None or abs(amt) < 1e-9:
            continue
        mv = to_float(pick(r, "mv", "MV(N)", "market value"))
        out.append({
            "account": normalize_account(pick(r, "account", "Account Code", "acct")),
            "account_raw": clean_str(pick(r, "account", "Account Code", "acct")),
            "ticker": clean_str(pick(r, "ticker")).upper(),
            "issuer": clean_str(pick(r, "issuer")),
            "name": clean_str(pick(r, "name")),
            "parent": clean_str(pick(r, "parent", "FullPCname", "parent_name")),
            "industry_group": clean_str(pick(r, "industry_group", "Industry Group")),
            "industry_subgroup": clean_str(pick(r, "industry_subgroup", "Industry Subgroup")),
            "moodys": clean_str(pick(r, "moodys", "M-Mkt Short Moody's Rating")),
            "sp": clean_str(pick(r, "sp", "M-Mkt Program S&P Rating")),
            "maturity": parse_date_any(pick(r, "maturity", "Maturity Date")),
            "trade_date": parse_date_any(pick(r, "trade_date", "Trade Date", "Last Trade Date")),
            "amount": float(amt) * mult,
            "mv": float(mv) * mult if mv not in (None, 0) else float(amt) * mult,
            "source": "blotter",
        })
    return out
