"""Daily payload builder for the Bank Exposure section (bank_exposure_template.html).

    from bank_exposure.build_payload import build_bank_exposure_payload, validate_payload

    payload = build_bank_exposure_payload(
        fund_balances=blotter_fund_rows,      # [{"account": "4ZTI", "fund": "SSB DIR", "balance": ...}, ...]
        portfolio_manager=pm_dataframe,       # Bloomberg PM export (preferred: has Industry Group, ratings)
        # or cp_trades=blotter_cp_rows,       # [{"account": "4ZT2", "ticker": "...", "amount": ...}, ...]
        as_of="2026-12-18",
    )
    assert validate_payload(payload) == []

All dollar amounts in the payload are dollars. Public fund look-through percentages come from
``bank_exposure/data/fund_bank_pct.json`` written by the monthly job.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Dict, List, Optional

from .calc.bank_exposure import compute_bank_exposure
from .calc.common import SCOPES, prepare_holdings
from .calc.compliance import compute_compliance, load_limits
from .calc.concentration import compute_concentration
from .calc.industry import compute_industry
from .calc.ratings import compute_ratings
from .classify.classifier import Classifier
from .ingest.blotter_funds import load_fund_map
from .ingest.common import now_iso

HERE = Path(__file__).resolve().parent
DEFAULT_LOOKTHROUGH = HERE / "data" / "fund_bank_pct.json"
SAMPLE_PATH = HERE / "sample_bank_exposure.json"
SCHEMA = "bank_exposure/v1"

DEFAULT_ENTITY_LABELS = {"combined": "Combined", "onshore": "Onshore (4ZT2)", "offshore": "Offshore (4ZTI)"}


def _load_json(p: Any) -> Dict[str, Any]:
    return json.loads(Path(p).read_text(encoding="utf-8"))


def build_bank_exposure_payload(
    *,
    fund_balances: Any = None,
    cp_trades: Any = None,
    portfolio_manager: Any = None,
    lookthrough: Any = None,
    fund_map: Optional[Dict[str, Any]] = None,
    cp_issuer_map: Any = None,
    bbg_rules: Any = None,
    as_of: Optional[str] = None,
    ssb_dir_treatment: Optional[str] = None,
    cp_amount_unit: str = "dollars",
    pm_cp_position_unit: str = "thousands",
    entity_labels: Optional[Dict[str, str]] = None,
    synthetic: bool = False,
    title: str = "Bank & Counterparty Exposure",
    limits: Any = None,
    daily_master: Any = None,
    portfolio_totals: Optional[Dict[str, float]] = None,
) -> Dict[str, Any]:
    """Build the payload rendered by bank_exposure_template.html.

    Parameters
    ----------
    fund_balances:
        Today's money-market / LVNAV balances by account: list of dicts or DataFrame with
        ``account`` (4ZT2 / 4ZTI / 4ZT1), ``fund`` (blotter label, e.g. 'BR', 'SSB DIR', 'JPM')
        and ``balance`` (dollars). Optional if ``portfolio_manager`` is given (PM fund rows used).
    cp_trades:
        Blotter CP trades: ``account``, ``ticker``, ``amount`` (dollars), optional ``issuer``,
        ``parent``, ``industry_group``, ``industry_subgroup``, ``moodys``, ``sp``. A PM-shaped
        DataFrame passed here is detected and treated as ``portfolio_manager``.
    portfolio_manager:
        Bloomberg Portfolio Manager export (DataFrame, list of dicts, or .xlsx/.csv path).
        Preferred source for direct holdings: classification uses Industry Group / Subgroup.
    lookthrough:
        fund_bank_pct dict or path (default bank_exposure/data/fund_bank_pct.json).
    fund_map:
        fund_map dict (default bank_exposure/fund_map.json). ``ssb_dir_treatment`` overrides it.
    cp_issuer_map, bbg_rules:
        Override tables (path or rows). Defaults: classify/cp_issuer_map.csv, classify/bbg_industry_rules.csv.
        The real cp_issuer_map is maintained locally and must stay out of git.
    limits:
        limits dict or path (default bank_exposure/config/limits.json).
    daily_master:
        Optional path to the Daily Master workbook; its Row 3 'Issuer Cap ($10mm Buffer)' is used
        as the Tier 1 daily per-issuer cap for the Combined scope when available.
    portfolio_totals:
        Optional {"combined": $, "onshore": $, "offshore": $} total cash/portfolio for the day
        (Daily Master Agg_Total Portfolio). Default: CP market value + fund balances in scope.
    """
    if lookthrough is None:
        lt = _load_json(DEFAULT_LOOKTHROUGH)
    elif isinstance(lookthrough, (str, Path)):
        lt = _load_json(lookthrough)
    else:
        lt = lookthrough
    fmap = fund_map or load_fund_map()
    clf = Classifier(cp_issuer_map, bbg_rules)
    prep = prepare_holdings(portfolio_manager=portfolio_manager, cp_trades=cp_trades, fund_balances=fund_balances,
                            fund_map=fmap, classifier=clf, cp_amount_unit=cp_amount_unit,
                            pm_cp_position_unit=pm_cp_position_unit, ssb_dir_treatment=ssb_dir_treatment)

    if isinstance(daily_master, str) and daily_master.strip().lower() == "auto":
        # Locate the live 'Daily_Master YYYY.xlsm' via common/input_paths.py (config: input_paths).
        from common.input_paths import find_daily_master
        daily_master = find_daily_master()["path"]

    bank = compute_bank_exposure(prep, lt, fmap)
    warnings: List[Dict[str, str]] = []
    # SSB DIR confirmed by Christian (Dec 27, 2026) as the State Street USD Liquidity LVNAV Fund:
    # no ambiguity warning is emitted. The treatment is still reported in payload["ssb_dir"].
    ssb_rows = [f for f in prep["funds"] if f.get("is_ssb_dir")]
    for fid, f in lt.get("funds", {}).items():
        if f.get("stale") or f.get("unsecured_bank_pct") is None:
            warnings.append({"level": "warning", "code": "stale_lookthrough",
                             "text": f"{f.get('short_name', fid)} look-through is stale or missing; "
                                     f"showing the last stored value (as of {f.get('holdings_as_of')})."})
    if bank["unmapped"]:
        warnings.append({"level": "warning", "code": "unmapped_direct",
                         "text": f"{len(bank['unmapped'])} direct holding name(s) could not be classified as bank / "
                                 "non-bank (no Bloomberg Industry Group and no cp_issuer_map row). They are excluded "
                                 "from bank exposure."})
    unknown_acct = sorted(({r["account"] for r in prep["cp"]} | {f["account"] for f in prep["funds"]})
                          - {"onshore", "offshore"})
    if unknown_acct:
        warnings.append({"level": "warning", "code": "unknown_account",
                         "text": f"Rows with unrecognized account(s) {unknown_acct} are included in Combined only."})

    funds_meta = []
    for fid, f in lt.get("funds", {}).items():
        funds_meta.append({k: f.get(k) for k in ("fund_id", "fund_name", "short_name", "isin", "method", "holdings_as_of",
                                                 "source_url", "unsecured_bank_pct", "bank_repo_pct", "abcp_pct",
                                                 "non_bank_pct", "stale", "status", "fetched_at", "assumptions_used")})

    return {
        "schema": SCHEMA,
        "meta": {
            "title": title,
            "subtitle": "Direct CP bank exposure + LVNAV look-through · Industry · Concentration · Ratings",
            "as_of": as_of,
            "generated_at": now_iso(),
            "synthetic": bool(synthetic),
            "direct_source": prep["direct_source"],
            "entity_labels": dict(DEFAULT_ENTITY_LABELS, **(entity_labels or {})),
            "scopes": list(SCOPES),
        },
        "bank_exposure": bank,
        "industry": compute_industry(prep, lt),
        "concentration": compute_concentration(prep, lt),
        "ratings": compute_ratings(prep),
        "compliance": compute_compliance(prep, load_limits(limits), as_of=as_of, daily_master=daily_master,
                                         lookthrough=lt,
                                         portfolio_totals=portfolio_totals),
        "funds": funds_meta,
        "ssb_dir": {"treatment": prep["ssb_dir_treatment"], "present": bool(ssb_rows),
                    "balance": round(sum(f["balance"] for f in ssb_rows), 2)},
        "warnings": warnings,
    }


def _is_num(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def validate_payload(data: Dict[str, Any]) -> List[str]:
    """Return a list of problems (empty list = payload is valid)."""
    p: List[str] = []
    if not isinstance(data, dict):
        return ["payload must be a dict / JSON object"]
    if data.get("schema") != SCHEMA:
        p.append(f"'schema' must be '{SCHEMA}'")
    meta = data.get("meta")
    if not isinstance(meta, dict):
        p.append("'meta' must be an object")
    be = data.get("bank_exposure")
    if not isinstance(be, dict) or not isinstance(be.get("scopes"), dict):
        p.append("'bank_exposure.scopes' must be an object")
    else:
        for sc in SCOPES:
            s = be["scopes"].get(sc)
            if not isinstance(s, dict):
                p.append(f"bank_exposure.scopes.{sc} missing")
                continue
            for k in ("portfolio_total", "direct_unsecured_bank", "indirect_unsecured_bank", "total_bank_exposure",
                      "bank_repo"):
                if not _is_num(s.get(k)):
                    p.append(f"bank_exposure.scopes.{sc}.{k} must be a finite number")
            if all(_is_num(s.get(k)) for k in ("direct_unsecured_bank", "indirect_unsecured_bank", "total_bank_exposure")):
                if abs(s["direct_unsecured_bank"] + s["indirect_unsecured_bank"] - s["total_bank_exposure"]) > 1.0:
                    p.append(f"bank_exposure.scopes.{sc}: direct + indirect != total bank exposure")
            if not isinstance(s.get("by_fund"), list):
                p.append(f"bank_exposure.scopes.{sc}.by_fund must be a list")
            if not isinstance(s.get("top_banks"), list):
                p.append(f"bank_exposure.scopes.{sc}.top_banks must be a list")
        if not isinstance(be.get("footnotes"), dict) or not isinstance(be["footnotes"].get("text"), str):
            p.append("'bank_exposure.footnotes.text' must be a string")
        for k in ("classification", "unmapped"):
            if not isinstance(be.get(k), list):
                p.append(f"'bank_exposure.{k}' must be a list")
    for sect in ("industry",):
        v = data.get(sect)
        if not isinstance(v, dict) or not all(isinstance(v.get(m), dict) for m in ("direct", "lookthrough")):
            p.append(f"'{sect}' must contain 'direct' and 'lookthrough'")
        else:
            for m in ("direct", "lookthrough"):
                for sc in SCOPES:
                    if not isinstance(v[m].get(sc, {}).get("buckets"), list):
                        p.append(f"{sect}.{m}.{sc}.buckets must be a list")
    c = data.get("concentration")
    if not isinstance(c, dict) or not all(isinstance(c.get(m), dict) for m in ("direct", "lookthrough")):
        p.append("'concentration' must contain 'direct' and 'lookthrough'")
    else:
        for m in ("direct", "lookthrough"):
            for sc in SCOPES:
                if not isinstance(c[m].get(sc, {}).get("top"), list):
                    p.append(f"concentration.{m}.{sc}.top must be a list")
    r = data.get("ratings")
    if not isinstance(r, dict) or not isinstance(r.get("scopes"), dict):
        p.append("'ratings.scopes' must be an object")
    else:
        for sc in SCOPES:
            s = r["scopes"].get(sc)
            if not isinstance(s, dict) or not all(isinstance(s.get(k), list) for k in ("moodys", "sp", "tiers")):
                p.append(f"ratings.scopes.{sc} must contain moodys, sp and tiers lists")
    c = data.get("compliance")
    if not isinstance(c, dict) or not isinstance(c.get("scopes"), dict):
        p.append("'compliance.scopes' must be an object")
    else:
        ok = {"PASS", "WARN", "BREACH", "PENDING", "N/A", "NO_ALLOCATION"}
        for sc in SCOPES:
            s = c["scopes"].get(sc)
            if not isinstance(s, dict):
                p.append(f"compliance.scopes.{sc} missing")
                continue
            for k in ("tier1_issuers", "tier2_issuers", "tier2_maturity_flags", "direct_bank_limits"):
                if not isinstance(s.get(k), list):
                    p.append(f"compliance.scopes.{sc}.{k} must be a list")
                else:
                    for row in s[k]:
                        if row.get("status") not in ok:
                            p.append(f"compliance.scopes.{sc}.{k}: bad status {row.get('status')!r}")
            tc = s.get("tier2_combined")
            if not isinstance(tc, dict) or tc.get("status") not in ok:
                p.append(f"compliance.scopes.{sc}.tier2_combined missing or bad status")
    if not isinstance(data.get("warnings"), list):
        p.append("'warnings' must be a list")

    def walk(v, path=""):
        if isinstance(v, float) and not math.isfinite(v):
            p.append(f"{path}: non-finite number")
        elif isinstance(v, dict):
            for k, x in v.items():
                walk(x, f"{path}.{k}")
        elif isinstance(v, list):
            for i, x in enumerate(v):
                walk(x, f"{path}[{i}]")
    walk(data)
    return p


def load_sample_payload() -> Dict[str, Any]:
    return _load_json(SAMPLE_PATH)
