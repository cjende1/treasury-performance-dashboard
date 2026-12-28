#!/usr/bin/env python3
"""Monthly LVNAV fund look-through batch job (bank exposure module).

Pulls the latest public holdings information for the three offshore (4ZTI) LVNAV funds:

* BlackRock ICS US Dollar Liquidity Fund  - daily line-by-line holdings CSV (line_level)  -> ingest/blackrock.py
* State Street USD Liquidity LVNAV Fund   - sector allocation on the fund page (sector_estimate) -> ingest/ssga.py
* JPMorgan Liquidity Funds USD LVNAV      - sector breakdown on the fund page (sector_estimate)  -> ingest/jpm.py

and writes ``bank_exposure/data/fund_bank_pct.json`` with, per fund, the unsecured bank %,
bank repo %, ABCP % and non-bank % plus the holdings as-of date.

Run from the repository root::

    python -m bank_exposure.fund_lookthrough --out bank_exposure/data/fund_bank_pct.json

Network failures never crash the job: the previously stored value for that fund is kept and
marked ``stale``; if there is no previous value, the manual sector file
(``sector_manual_input.json``) or the bundled public BlackRock reference CSV is used and marked
stale. Files downloaded by hand can be dropped into ``bank_exposure/data/inbox/`` (a BlackRock
holdings CSV, a saved State Street page .html, a saved JPM page .md).

Only the Python standard library is used. Public fund data only - no Merck balances.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .classify.classifier import load_fund_issuer_overrides
from .ingest import blackrock, jpm, ssga
from .ingest.common import fetch_text, inbox_file, now_iso
from .ingest.sectors import estimate_from_sectors

HERE = Path(__file__).resolve().parent
DATA_DIR = HERE / "data"
DEFAULT_OUT = DATA_DIR / "fund_bank_pct.json"
INBOX_DIR = DATA_DIR / "inbox"
REFERENCE_DIR = DATA_DIR / "reference"
ASSUMPTIONS_PATH = HERE / "sector_assumptions.json"
MANUAL_PATH = HERE / "sector_manual_input.json"

FUNDS = {
    "blackrock_ics_usd": {
        "fund_name": "BlackRock ICS US Dollar Liquidity Fund",
        "short_name": "BlackRock",
        "isin": None,  # ISIN depends on share class (e.g. Premier Acc IE00B4KZ8V93)
        "method": "line_level",
        "source_url": blackrock.URL,
    },
    "state_street_usd_lvnav": {
        "fund_name": "State Street USD Liquidity LVNAV Fund",
        "short_name": "State Street",
        "isin": "IE00BBT33N09",
        "method": "sector_estimate",
        "source_url": ssga.URL,
    },
    "jpm_usd_lvnav": {
        "fund_name": "JPMorgan Liquidity Funds - USD Liquidity LVNAV Fund",
        "short_name": "JPM",
        "isin": "LU1873131988",
        "method": "sector_estimate",
        "source_url": jpm.URL,
    },
}

SSB_DIR_NOTE = (
    "SSB DIR (offshore 4ZTI blotter line) is the State Street USD Liquidity LVNAV Fund (IE00BBT33N09), "
    "confirmed by Christian on Dec 27, 2026; looked through as a fund."
)


def _base_record(fund_id: str) -> Dict[str, Any]:
    f = FUNDS[fund_id]
    return {"fund_id": fund_id, "fund_name": f["fund_name"], "short_name": f["short_name"], "isin": f["isin"],
            "method": f["method"], "source_url": f["source_url"]}


def _fallback(rec: Dict[str, Any], prev: Optional[Dict[str, Any]], errors: List[str],
              reference: bool = False, overrides=None) -> Dict[str, Any]:
    if prev and prev.get("unsecured_bank_pct") is not None:
        keep = dict(prev)
        keep.update({"status": "stale", "stale": True, "last_refresh_attempt_at": now_iso(), "errors": errors})
        return keep
    if reference:
        ref = REFERENCE_DIR / "blackrock_ics_usd_holdings_reference.csv"
        if ref.exists():
            try:
                rec.update(blackrock.parse_holdings_csv(ref.read_text(encoding="utf-8-sig"), overrides or []))
                rec.update({"status": "stale", "stale": True, "fetch_source": f"reference:{ref.name}",
                            "fetched_at": now_iso(), "errors": errors})
                return rec
            except Exception as exc:
                errors.append(f"reference: {exc}")
    rec.update({"holdings_as_of": None, "unsecured_bank_pct": None, "bank_repo_pct": None, "abcp_pct": None,
                "non_bank_pct": None, "status": "missing", "stale": True, "fetched_at": now_iso(),
                "errors": errors})
    return rec


def run_blackrock(prev, offline: bool, overrides) -> Dict[str, Any]:
    rec = _base_record("blackrock_ics_usd")
    errors: List[str] = []
    attempts: List[Tuple[str, Optional[Path]]] = []
    inbox = inbox_file(INBOX_DIR, ["blackrock", "ics"], [".csv"])
    if inbox:
        attempts.append(("inbox", inbox))
    if not offline:
        attempts.append(("live", None))
    for src, path in attempts:
        try:
            text = path.read_text(encoding="utf-8-sig") if path else fetch_text(blackrock.URL)
            rec.update(blackrock.parse_holdings_csv(text, overrides))
            rec.update({"status": "ok", "stale": False, "fetch_source": src + (f":{path.name}" if path else ""),
                        "fetched_at": now_iso()})
            return rec
        except Exception as exc:
            errors.append(f"{src}: {type(exc).__name__}: {exc}")
    return _fallback(rec, prev, errors, reference=True, overrides=overrides)


def run_sector(fund_id: str, prev, offline: bool, assumptions, manual) -> Dict[str, Any]:
    rec = _base_record(fund_id)
    errors: List[str] = []
    parser = ssga.parse_sector_page if fund_id == "state_street_usd_lvnav" else jpm.parse_sector_page
    m = manual.get(fund_id) or {}
    if m.get("use_manual_input") and m.get("sectors"):
        # Preferred manual source (e.g. sector weights transcribed from the fund's monthly report).
        rec.update(estimate_from_sectors(fund_id, m["sectors"], assumptions))
        rec.update({"holdings_as_of": m.get("holdings_as_of"), "status": "ok", "stale": False,
                    "fetch_source": "manual_input:sector_manual_input.json", "fetched_at": now_iso()})
        for k in ("source", "net_assets", "wam_days", "wal_days"):
            if k in m:
                rec["report_" + k if k == "source" else k] = m[k]
        return rec
    url = FUNDS[fund_id]["source_url"]
    keys = ["state", "ssga"] if fund_id == "state_street_usd_lvnav" else ["jpm"]
    attempts: List[Tuple[str, Optional[Path]]] = []
    inbox = inbox_file(INBOX_DIR, keys)
    if inbox:
        attempts.append(("inbox", inbox))
    if not offline:
        attempts.append(("live", None))
    for src, path in attempts:
        try:
            text = path.read_text(encoding="utf-8", errors="replace") if path else fetch_text(url)
            as_of, sectors = parser(text)
            rec.update(estimate_from_sectors(fund_id, sectors, assumptions))
            rec.update({"holdings_as_of": as_of, "status": "ok", "stale": False,
                        "fetch_source": src + (f":{path.name}" if path else ""), "fetched_at": now_iso()})
            return rec
        except Exception as exc:
            errors.append(f"{src}: {type(exc).__name__}: {exc}")
    if prev and prev.get("unsecured_bank_pct") is not None:
        return _fallback(rec, prev, errors)
    m = manual.get(fund_id)
    if m:
        rec.update(estimate_from_sectors(fund_id, m["sectors"], assumptions))
        rec.update({"holdings_as_of": m.get("holdings_as_of"), "status": "stale", "stale": True,
                    "fetch_source": "manual_input:sector_manual_input.json", "fetched_at": now_iso(),
                    "errors": errors})
        return rec
    return _fallback(rec, None, errors)


def refresh(out: Path = DEFAULT_OUT, offline: bool = False, only: Optional[List[str]] = None) -> Dict[str, Any]:
    """Refresh all (or selected) funds and write the JSON. Never raises on network errors."""
    out = Path(out)
    previous: Dict[str, Any] = {}
    if out.exists():
        try:
            previous = json.loads(out.read_text(encoding="utf-8")).get("funds", {})
        except Exception:
            previous = {}
    overrides = load_fund_issuer_overrides()
    assumptions = json.loads(ASSUMPTIONS_PATH.read_text(encoding="utf-8")) if ASSUMPTIONS_PATH.exists() else {}
    manual = json.loads(MANUAL_PATH.read_text(encoding="utf-8")) if MANUAL_PATH.exists() else {}
    funds: Dict[str, Any] = {}
    for fid in FUNDS:
        if only and fid not in only and fid in previous:
            funds[fid] = previous[fid]
            continue
        if fid == "blackrock_ics_usd":
            funds[fid] = run_blackrock(previous.get(fid), offline, overrides)
        else:
            funds[fid] = run_sector(fid, previous.get(fid), offline, assumptions, manual)
    result = {
        "schema": "fund_bank_pct/v1",
        "generated_at": now_iso(),
        "notes": [
            "Public fund data only. Percentages are % of each fund's holdings (BlackRock: amortized cost).",
            "unsecured_bank_pct excludes repo; bank_repo_pct is reported separately.",
            "sector_estimate funds use editable bank-share assumptions (sector_assumptions.json).",
            SSB_DIR_NOTE,
        ],
        "funds": funds,
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return result


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Refresh LVNAV fund bank look-through percentages.")
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    ap.add_argument("--offline", action="store_true", help="do not use the network; use inbox / previous / manual files")
    ap.add_argument("--only", nargs="*", choices=list(FUNDS), help="refresh only these fund ids")
    args = ap.parse_args(argv)
    res = refresh(args.out, offline=args.offline, only=args.only)
    print(f"Wrote {args.out}")
    for fid, f in res["funds"].items():
        print(f"  {f.get('short_name', fid):<13} as-of {f.get('holdings_as_of')}  method {f.get('method'):<15} "
              f"unsecured bank {f.get('unsecured_bank_pct')}%  repo {f.get('bank_repo_pct')}%  "
              f"ABCP {f.get('abcp_pct')}%  non-bank {f.get('non_bank_pct')}%  "
              f"[{f.get('status')}, {f.get('fetch_source', '')}]")
        for e in f.get("errors", []) or []:
            print(f"      note: {e}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
