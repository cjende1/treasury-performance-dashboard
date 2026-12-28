"""Shared preparation for the calculation layer: normalize inputs, classify direct holdings."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from ..classify.classifier import Classifier
from ..ingest.blotter_funds import (normalize_account, normalize_cp_trades, normalize_fund_balances,
                                    resolve_fund_label)
from ..ingest.portfolio_manager import is_pm_shaped, load_portfolio_manager

SCOPES = ("combined", "onshore", "offshore")


def in_scope(account: str, scope: str) -> bool:
    return scope == "combined" or account == scope


def prepare_holdings(
    *,
    portfolio_manager: Any = None,
    cp_trades: Any = None,
    fund_balances: Any = None,
    fund_map: Dict[str, Any],
    classifier: Optional[Classifier] = None,
    cp_amount_unit: str = "dollars",
    pm_cp_position_unit: str = "thousands",
    ssb_dir_treatment: Optional[str] = None,
) -> Dict[str, Any]:
    """Return {"cp": classified direct CP rows, "funds": normalized fund rows, "ssb_dir_treatment": ...}.

    Direct CP comes from the Bloomberg PM export when given (it carries Industry Group / Subgroup,
    FullPCname and ratings); otherwise from blotter CP trades. If ``cp_trades`` itself is
    PM-shaped (has 'Account Code' and 'Position'), it is treated as a PM export.
    Fund balances come from ``fund_balances``; if not given and a PM export is given, the PM
    money-market / LVNAV rows are used.
    """
    clf = classifier or Classifier()
    cp_rows: List[Dict[str, Any]] = []
    pm_funds: List[Dict[str, Any]] = []
    if portfolio_manager is None and cp_trades is not None and is_pm_shaped(cp_trades):
        portfolio_manager, cp_trades = cp_trades, None
    if portfolio_manager is not None:
        pm = load_portfolio_manager(portfolio_manager, cp_position_unit=pm_cp_position_unit)
        cp_rows = pm["cp"]
        pm_funds = pm["funds"]
    elif cp_trades is not None:
        cp_rows = normalize_cp_trades(cp_trades, amount_unit=cp_amount_unit)

    classified = []
    for r in cp_rows:
        c = clf.classify(r.get("ticker", ""), r.get("parent", ""), r.get("issuer", ""),
                         r.get("industry_group", ""), r.get("industry_subgroup", ""))
        parent = r.get("parent") or r.get("issuer") or r.get("ticker") or r.get("name")
        classified.append(dict(r, **c, parent_name=parent))

    if fund_balances is not None:
        funds = normalize_fund_balances(fund_balances)
    else:
        funds = [{"account": f["account"], "fund_label": f["fund_label"], "fund_id": None, "balance": f["balance"]}
                 for f in pm_funds]

    treatment = (ssb_dir_treatment or fund_map.get("ssb_dir_treatment") or "fund").strip().lower()
    if treatment == "direct_deposit":  # alias used in executive_config.json
        treatment = "bank_deposit"
    if treatment not in ("fund", "bank_deposit"):
        treatment = "fund"
    for f in funds:
        if f.get("fund_id"):
            res = {"fund_id": f["fund_id"], "is_ssb_dir": False, "no_lookthrough": False}
        else:
            res = resolve_fund_label(f["fund_label"], fund_map)
        if f["account"] != "offshore" and not f.get("fund_id"):
            # The three LVNAV look-through funds are offshore (4ZTI). An onshore "BlackRock" line is a
            # different (US 2a-7) fund, so it is not looked through with the ICS LVNAV holdings.
            res = {"fund_id": None, "is_ssb_dir": False, "no_lookthrough": True}
        f.update(res)
        f["treatment"] = "fund"
        if f["is_ssb_dir"] and treatment == "bank_deposit":
            f["treatment"] = "bank_deposit"
    return {"cp": classified, "funds": funds, "ssb_dir_treatment": treatment,
            "direct_source": "portfolio_manager" if portfolio_manager is not None else "blotter_cp_trades"}
