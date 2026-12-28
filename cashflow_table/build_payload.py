"""Payload builder for the "Cash Flow: Past Week and Week Ahead" table.

    python -m cashflow_table.build_payload --daily-master cashflow_table/sample_inputs/daily_master_wide_synthetic.csv \
        --forecast cashflow_table/sample_inputs/forecast_payload_daily_synthetic.json \
        --out cashflow_table/sample_cashflow_table.json --preview previews/cashflow_table_preview.html

The builder does the window selection, ranking and totals. The template only displays.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import math
from pathlib import Path
from typing import Any, Dict, List, Optional

from .common import (ACCOUNT_ENTITY, ACCOUNT_OFFSHORE, ACCOUNT_ONSHORE, SCOPE_ACCOUNT, SCOPES,
                     business_days_between, is_num, parse_date)
from .loaders.daily_master import load_daily_master, load_mapping
from .loaders.forecast import load_forecast_daily_flows

HERE = Path(__file__).resolve().parent
SCHEMA = "cashflow_table.v1"
PLACEHOLDER = "/*__CASHFLOW_TABLE_JSON__*/null"
TEMPLATE_PATH = HERE / "cashflow_table_template.html"
SAMPLE_PATH = HERE / "sample_cashflow_table.json"
DEFAULT_CONFIG_PATH = HERE / "config" / "cashflow_table_config.json"

DEFAULT_CONFIG: Dict[str, Any] = {
    "past_days": 7,
    "ahead_days": 14,
    "past_includes_as_of": False,
    "ahead_includes_as_of": True,
    "top_n_in": 5,
    "top_n_out": 5,
    "min_amount": 0.0,
    "unit": "USD millions",
    "exclude_intercompany_in_combined": True,
    "intercompany_keys": ["intercompany"],
    "past_actuals_only": True,
    "ahead_forecast_only": True,
    "stale_after_business_days": 2,
    "entity_labels": {"Consolidated": "Consolidated", "Onshore": "Onshore", "Offshore": "Offshore"},
    "account_labels": {"4ZT2": "4ZT2", "4ZTI": "4ZTI"},
}


def load_config(path: Optional[Any] = None) -> Dict[str, Any]:
    cfg = dict(DEFAULT_CONFIG)
    p = Path(path) if path else DEFAULT_CONFIG_PATH
    if p.exists():
        cfg.update({k: v for k, v in json.loads(p.read_text(encoding="utf-8")).items() if not k.startswith("_")})
    return cfg


def _account_labels(cfg: Dict[str, Any]) -> Dict[str, str]:
    """Account column labels come from meta.entity_labels (Onshore -> 4ZT2, Offshore -> 4ZTI)."""
    labels = dict(cfg.get("account_labels") or {"4ZT2": "4ZT2", "4ZTI": "4ZTI"})
    if cfg.get("account_labels_from_entity_labels", True):
        el = cfg.get("entity_labels") or {}
        if el.get("Onshore"):
            labels["4ZT2"] = el["Onshore"]
        if el.get("Offshore"):
            labels["4ZTI"] = el["Offshore"]
    return labels


def _iso(d: dt.date) -> str:
    return d.isoformat()


def past_window(as_of: dt.date, cfg: Dict[str, Any]) -> tuple:
    n = int(cfg.get("past_days", 7))
    if cfg.get("past_includes_as_of"):
        return as_of - dt.timedelta(days=n - 1), as_of
    return as_of - dt.timedelta(days=n), as_of - dt.timedelta(days=1)


def ahead_window(as_of: dt.date, cfg: Dict[str, Any]) -> tuple:
    n = int(cfg.get("ahead_days", 14))
    start = as_of if cfg.get("ahead_includes_as_of", True) else as_of + dt.timedelta(days=1)
    return start, start + dt.timedelta(days=n - 1)


def _is_intercompany(rec: Dict[str, Any], cfg: Dict[str, Any]) -> bool:
    keys = [str(k).lower() for k in cfg.get("intercompany_keys", ["intercompany"])]
    fields = [str(rec.get(f) or "").lower() for f in ("line_key", "label", "cash_item", "section", "top_category", "cash_flow_type")]
    return any(k in f for f in fields for k in keys)


def _row(rec: Dict[str, Any], detail_kind: str) -> Dict[str, Any]:
    amt = round(float(rec["amount"]), 3)
    # Line / Detail = Cash_Item (plus Section when configured). No counterparty field exists in the snapshot.
    detail = rec.get("label") or rec.get("cash_item")
    return {
        "date": _iso(rec["date"]),
        "account": rec["account"],
        "entity": ACCOUNT_ENTITY.get(rec["account"]),
        "flow_type": "Inflow" if amt > 0 else "Outflow",
        "amount": amt,
        "detail": detail or None,
        "line_key": rec.get("line_key"),
        "label": rec.get("label"),
    }


def _rank(records: List[Dict[str, Any]], top_in: int, top_out: int, min_amount: float, detail_kind: str) -> Dict[str, Any]:
    kept = [r for r in records if abs(float(r["amount"])) >= float(min_amount) and float(r["amount"]) != 0]
    ins = sorted([r for r in kept if r["amount"] > 0], key=lambda r: (-r["amount"], r["date"], str(r.get("label"))))
    outs = sorted([r for r in kept if r["amount"] < 0], key=lambda r: (r["amount"], r["date"], str(r.get("label"))))
    tin = round(sum(r["amount"] for r in kept if r["amount"] > 0), 3)
    tout = round(sum(r["amount"] for r in kept if r["amount"] < 0), 3)
    return {
        "inflows": [_row(r, detail_kind) for r in ins[:top_in]],
        "outflows": [_row(r, detail_kind) for r in outs[:top_out]],
        "totals": {
            "inflows": tin, "outflows": tout, "net": round(tin + tout, 3),
            "inflow_count": sum(1 for r in kept if r["amount"] > 0),
            "outflow_count": sum(1 for r in kept if r["amount"] < 0),
            "below_threshold_count": len(records) - len(kept),
        },
    }


def _scope_records(records: List[Dict[str, Any]], scope: str, cfg: Dict[str, Any]) -> List[Dict[str, Any]]:
    if scope == "combined":
        recs = [r for r in records if r.get("account") in (ACCOUNT_ONSHORE, ACCOUNT_OFFSHORE)]
        if cfg.get("exclude_intercompany_in_combined", True):
            recs = [r for r in recs if not _is_intercompany(r, cfg)]
        return recs
    acct = SCOPE_ACCOUNT[scope]
    return [r for r in records if r.get("account") == acct]


def build_cashflow_table_payload(
    daily_master_records: Optional[List[Dict[str, Any]]],
    forecast_records: Optional[List[Dict[str, Any]]],
    as_of: Any,
    config: Optional[Dict[str, Any]] = None,
    daily_master_meta: Optional[Dict[str, Any]] = None,
    forecast_meta: Optional[Dict[str, Any]] = None,
    synthetic: bool = True,
) -> Dict[str, Any]:
    """Build the table payload from normalized records (see loaders)."""
    cfg = dict(DEFAULT_CONFIG)
    cfg.update(config or {})
    as_of_d = parse_date(as_of)
    if as_of_d is None:
        raise ValueError(f"as_of must be a date, got {as_of!r}")
    dm_meta = daily_master_meta or {}
    fc_meta = forecast_meta or {}
    past_name = dm_meta.get("source_name", "Daily Master")
    ahead_name = fc_meta.get("source_name", "Cash forecast (daily detail)")
    warnings: List[str] = list(dm_meta.get("warnings", [])) + list(fc_meta.get("warnings", []))

    p_start, p_end = past_window(as_of_d, cfg)
    a_start, a_end = ahead_window(as_of_d, cfg)
    top_in, top_out = int(cfg.get("top_n_in", 5)), int(cfg.get("top_n_out", 5))
    min_amt = float(cfg.get("min_amount", 0.0) or 0.0)

    # ---- Past Week (Daily Master)
    past_available = daily_master_records is not None
    past_recs: List[Dict[str, Any]] = []
    past_note = None
    dm_last = None
    if past_available:
        recs = list(daily_master_records)
        if cfg.get("past_actuals_only", True):
            recs = [r for r in recs if r.get("is_actual") is not False]
        past_recs = [r for r in recs if p_start <= r["date"] <= p_end]
        actual_dates = [r["date"] for r in daily_master_records
                        if r.get("is_actual") is True or (r.get("is_actual") is None and r["date"] < as_of_d)]
        dm_last = max(actual_dates) if actual_dates else None
        if dm_last is not None and business_days_between(dm_last, p_end) > int(cfg.get("stale_after_business_days", 2)):
            warnings.append(f"{past_name} actuals end {dm_last.isoformat()}, before the Past Week window ends {p_end.isoformat()}")
        if not past_recs:
            past_note = f"No actual flows in the past-week window ({past_name})."
    else:
        past_note = "Forecast snapshot (and Daily Master) not supplied."

    # ---- Week Ahead (daily forecast detail)
    ahead_available = bool(forecast_records)
    ahead_recs: List[Dict[str, Any]] = []
    ahead_note = None
    if ahead_available:
        recs = list(forecast_records or [])
        if cfg.get("ahead_forecast_only", True):
            recs = [r for r in recs if r.get("is_actual") is not True]
        ahead_recs = [r for r in recs if a_start <= r["date"] <= a_end]
        if not ahead_recs:
            ahead_note = "No projected flows in the next-14-days window."
    else:
        ahead_note = "Daily forecast detail not supplied; monthly forecast values are not spread across days."

    scopes: Dict[str, Any] = {}
    for sc in SCOPES:
        pw = {"available": past_available, "note": past_note, "detail_kind": "line"}
        pw.update(_rank(_scope_records(past_recs, sc, cfg), top_in, top_out, min_amt, "line")
                  if past_available else {"inflows": [], "outflows": [], "totals": None})
        wa = {"available": ahead_available, "note": ahead_note, "detail_kind": "line"}
        wa.update(_rank(_scope_records(ahead_recs, sc, cfg), top_in, top_out, min_amt, "line")
                  if ahead_available else {"inflows": [], "outflows": [], "totals": None})
        scopes[sc] = {"past_week": pw, "week_ahead": wa}

    footnotes: List[str] = []
    for fn in list(dm_meta.get("footnotes", [])) + list(fc_meta.get("footnotes", [])):
        if fn not in footnotes:
            footnotes.append(fn)

    payload = {
        "schema": SCHEMA,
        "meta": {
            "title": "Cash Flow: Past Week and Week Ahead",
            "as_of": _iso(as_of_d),
            "unit": cfg.get("unit", "USD millions"),
            "synthetic": bool(synthetic),
            "entity_labels": cfg.get("entity_labels"),
            "account_labels": _account_labels(cfg),
            "past_window": {"start": _iso(p_start), "end": _iso(p_end), "days": int(cfg.get("past_days", 7))},
            "ahead_window": {"start": _iso(a_start), "end": _iso(a_end), "days": int(cfg.get("ahead_days", 14))},
            "top_n_in": top_in,
            "top_n_out": top_out,
            "min_amount": min_amt,
            "sources": {
                "past_week": {"name": past_name, "layout": dm_meta.get("layout"),
                              "last_actual_date": dm_last.isoformat() if dm_last else None},
                "week_ahead": {"name": ahead_name, "source": fc_meta.get("source"),
                               "cycle": fc_meta.get("cycle"), "granularity": fc_meta.get("granularity")},
            },
            "placement": "full_width_below_two_stage_waterfall_row",
        },
        "scopes": scopes,
        "warnings": warnings,
        "footnotes": footnotes,
    }
    return payload


def load_snapshot_config(path: Optional[Any] = None) -> Dict[str, Any]:
    p = Path(path) if path else HERE / "config" / "snapshot_config.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def build_from_files(
    daily_master_path: Optional[Any] = None,
    forecast_path: Optional[Any] = None,
    daily_snapshot_path: Optional[Any] = None,
    as_of: Optional[Any] = None,
    config_path: Optional[Any] = None,
    mapping_path: Optional[Any] = None,
    synthetic: bool = True,
    snapshot_path: Optional[Any] = None,
    snapshot_config_path: Optional[Any] = None,
    current_version_name: Optional[str] = None,
    entity_labels: Optional[Dict[str, str]] = None,
    resolve_daily_master: bool = False,
    input_paths_config: Optional[Any] = None,
    onedrive_root: Optional[Any] = None,
) -> Dict[str, Any]:
    """Build the payload.

    PRIMARY: snapshot_path = saved forecast snapshot (brief section 3). It feeds BOTH sections:
      Past Week = is_actual rows, Week Ahead = forecast rows of the current version_name.
    SECONDARY (used only when no snapshot is given):
      daily_master_path = Daily Master workbook/export for Past Week;
      forecast_path / daily_snapshot_path = approved forecast payload daily detail for Week Ahead.
    entity_labels: optional meta.entity_labels from the forecast payload (account labels come from it).
    """
    cfg = load_config(config_path)
    if entity_labels:
        cfg["entity_labels"] = entity_labels
    elif forecast_path:
        fp = json.loads(Path(forecast_path).read_text(encoding="utf-8"))
        if (fp.get("meta") or {}).get("entity_labels"):
            cfg["entity_labels"] = fp["meta"]["entity_labels"]

    if snapshot_path:
        from .loaders.snapshot import load_forecast_snapshot
        recs, meta = load_forecast_snapshot(snapshot_path, load_snapshot_config(snapshot_config_path), current_version_name)
        past = [r for r in recs if r.get("is_actual") is True]
        ahead = [r for r in recs if r.get("is_actual") is False]
        past_meta = dict(meta, source_name="Forecast snapshot (actuals)")
        ahead_meta = dict(meta, source_name="Forecast snapshot (forecast)", source="forecast_snapshot")
        if not ahead:
            ahead_meta["warnings"] = list(meta.get("warnings", [])) + [
                "Forecast snapshot has no forecast (is_actual = false) rows for the current version"]
        return build_cashflow_table_payload(past if meta.get("records") else None, ahead or None,
                                            as_of or cfg.get("as_of"), cfg, past_meta, ahead_meta, synthetic)

    mapping = load_mapping(mapping_path)
    dm_recs, dm_meta = (None, {})
    resolved_warnings: List[str] = []
    if daily_master_path is None and resolve_daily_master:
        # Locate the live 'Daily_Master YYYY.xlsm' via common/input_paths.py (config: input_paths).
        from common.input_paths import find_daily_master, load_input_paths_config
        found = find_daily_master(load_input_paths_config(input_paths_config), root=onedrive_root)
        daily_master_path = found["path"]
        resolved_warnings = list(found["warnings"])
    if daily_master_path:
        dm_recs, dm_meta = load_daily_master(daily_master_path, mapping)
        dm_meta = dict(dm_meta, source_name="Daily Master")
        if resolved_warnings:
            dm_meta["warnings"] = list(dm_meta.get("warnings", [])) + resolved_warnings
    fc_payload = json.loads(Path(forecast_path).read_text(encoding="utf-8")) if forecast_path else None
    fc_recs, fc_meta = load_forecast_daily_flows(
        fc_payload, daily_snapshot_path, (mapping.get("long", {}) or {}).get("unique_id_entity_prefixes"))
    return build_cashflow_table_payload(dm_recs, fc_recs if fc_meta.get("available") else None,
                                        as_of or cfg.get("as_of"), cfg, dm_meta, fc_meta, synthetic)


# ---------------------------------------------------------------- validation
def _check_rows(rows: Any, path: str, kind: str, sign: int, top_n: int, window: Dict[str, Any], p: List[str]) -> None:
    if not isinstance(rows, list):
        p.append(f"{path} must be a list")
        return
    if len(rows) > top_n:
        p.append(f"{path} has {len(rows)} rows, more than top N = {top_n}")
    prev = None
    for i, r in enumerate(rows):
        rp = f"{path}[{i}]"
        if not isinstance(r, dict):
            p.append(f"{rp} must be an object")
            continue
        d = parse_date(r.get("date"))
        if d is None or r.get("date") != d.isoformat():
            p.append(f"{rp}.date must be YYYY-MM-DD")
        elif window and not (window["start"] <= r["date"] <= window["end"]):
            p.append(f"{rp}.date {r['date']} is outside the window {window['start']}..{window['end']}")
        if r.get("account") not in (ACCOUNT_ONSHORE, ACCOUNT_OFFSHORE):
            p.append(f"{rp}.account must be 4ZT2 or 4ZTI (display form), got {r.get('account')!r}")
        if not is_num(r.get("amount")):
            p.append(f"{rp}.amount must be a finite number")
            continue
        if sign > 0 and not (r["amount"] > 0 and r.get("flow_type") == "Inflow"):
            p.append(f"{rp} must be a positive Inflow (signs are never flipped)")
        if sign < 0 and not (r["amount"] < 0 and r.get("flow_type") == "Outflow"):
            p.append(f"{rp} must be a negative Outflow (signs are never flipped)")
        mag = abs(r["amount"])
        if prev is not None and mag > prev + 1e-9:
            p.append(f"{path} is not sorted by absolute amount (largest first)")
        prev = mag
        if r.get("detail") is not None and not isinstance(r.get("detail"), str):
            p.append(f"{rp}.detail must be a string or null")


def validate_payload(data: Dict[str, Any]) -> List[str]:
    """Return a list of problems (empty list = payload is valid)."""
    p: List[str] = []
    if not isinstance(data, dict):
        return ["payload must be a dict / JSON object"]
    if data.get("schema") != SCHEMA:
        p.append(f"'schema' must be '{SCHEMA}'")
    meta = data.get("meta")
    if not isinstance(meta, dict):
        return p + ["'meta' must be an object"]
    if parse_date(meta.get("as_of")) is None:
        p.append("'meta.as_of' must be a date")
    for k in ("top_n_in", "top_n_out"):
        if not isinstance(meta.get(k), int) or meta.get(k) < 1:
            p.append(f"'meta.{k}' must be an integer >= 1")
    if not is_num(meta.get("min_amount", 0)) or meta.get("min_amount", 0) < 0:
        p.append("'meta.min_amount' must be a number >= 0")
    windows = {}
    for wk in ("past_window", "ahead_window"):
        w = meta.get(wk)
        if not isinstance(w, dict) or parse_date(w.get("start")) is None or parse_date(w.get("end")) is None:
            p.append(f"'meta.{wk}' must have start and end dates")
            w = {}
        windows[wk] = w
    scopes = data.get("scopes")
    if not isinstance(scopes, dict):
        return p + ["'scopes' must be an object"]
    for sc in SCOPES:
        s = scopes.get(sc)
        if not isinstance(s, dict):
            p.append(f"scopes.{sc} missing")
            continue
        for sect, wk, dk in (("past_week", "past_window", "line"), ("week_ahead", "ahead_window", "line")):
            b = s.get(sect)
            sp = f"scopes.{sc}.{sect}"
            if not isinstance(b, dict):
                p.append(f"{sp} missing")
                continue
            if not isinstance(b.get("available"), bool):
                p.append(f"{sp}.available must be true or false")
            if b.get("detail_kind") != dk:
                p.append(f"{sp}.detail_kind must be '{dk}'")
            top_in = meta.get("top_n_in") if isinstance(meta.get("top_n_in"), int) else 10**6
            top_out = meta.get("top_n_out") if isinstance(meta.get("top_n_out"), int) else 10**6
            _check_rows(b.get("inflows"), f"{sp}.inflows", dk, +1, top_in, windows[wk], p)
            _check_rows(b.get("outflows"), f"{sp}.outflows", dk, -1, top_out, windows[wk], p)
            t = b.get("totals")
            if b.get("available"):
                if not isinstance(t, dict) or not all(is_num(t.get(k)) for k in ("inflows", "outflows", "net")):
                    p.append(f"{sp}.totals must have numeric inflows, outflows and net")
                elif abs(t["inflows"] + t["outflows"] - t["net"]) > 0.01:
                    p.append(f"{sp}.totals: inflows + outflows != net")
            elif b.get("inflows") or b.get("outflows"):
                p.append(f"{sp} is unavailable but has rows")
            if sc != "combined":
                acct = SCOPE_ACCOUNT[sc]
                for lst in ("inflows", "outflows"):
                    for r in b.get(lst) or []:
                        if isinstance(r, dict) and r.get("account") != acct:
                            p.append(f"{sp}.{lst}: account {r.get('account')} does not belong to scope {sc}")
    if not isinstance(data.get("warnings"), list):
        p.append("'warnings' must be a list")
    if "footnotes" in data and not isinstance(data.get("footnotes"), list):
        p.append("'footnotes' must be a list when present")

    def walk(v: Any, path: str = "") -> None:
        if isinstance(v, float) and not math.isfinite(v):
            p.append(f"{path}: non-finite number")
        elif isinstance(v, str) and "domestic" in v.lower():
            p.append(f"{path}: uses 'Domestic'; say 'Onshore'")
        elif isinstance(v, dict):
            for k, x in v.items():
                walk(x, f"{path}.{k}")
        elif isinstance(v, list):
            for i, x in enumerate(v):
                walk(x, f"{path}[{i}]")
    walk(data)
    return p


def _json_safe(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {str(k): _json_safe(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_json_safe(v) for v in obj]
    if isinstance(obj, (dt.date, dt.datetime)):
        return obj.isoformat()
    if isinstance(obj, float) and not math.isfinite(obj):
        return None
    return obj


def build_component_html(data: Dict[str, Any], template_path: Path = TEMPLATE_PATH) -> str:
    """Inject a payload into the offline template and return the full HTML."""
    template = Path(template_path).read_text(encoding="utf-8")
    if template.count(PLACEHOLDER) != 1:
        raise ValueError(f"Template must contain the placeholder {PLACEHOLDER} exactly once")
    payload = json.dumps(_json_safe(data), allow_nan=False).replace("</", "<\\/")
    return template.replace(PLACEHOLDER, payload)


def render_cashflow_table(payload: Dict[str, Any], template_path: Path = TEMPLATE_PATH) -> str:
    """Public: render the component as a standalone offline HTML page from its payload."""
    return build_component_html(payload, template_path)


def render_cashflow_table_fragment(payload: Dict[str, Any], template_path: Path = TEMPLATE_PATH) -> str:
    """Public: render the component as an embeddable fragment (style + markup + script).

    Paste the fragment into a host page's <body>. The fragment's CSS is scoped to the component root
    (.cf-wrap), so it does not restyle the host page. When embedded (host <body> without class
    cf-standalone), the component follows the host theme: it turns Print Ready light when the
    host puts class "light" on <html> or <body>, and its own Print Ready button is hidden.
    The host page must contain the fragment's <script> inline (scripts inserted via innerHTML do not run).
    """
    html = build_component_html(payload, template_path)
    style = html[html.index("<style>"):html.index("</style>") + len("</style>")]
    tag = '<body class="cf-standalone">'
    body = html[html.index(tag) + len(tag):html.index("</body>")]
    return ("<!-- cashflow_table fragment: start -->\n" + style + body.strip()
            + "\n<!-- cashflow_table fragment: end -->\n")


def load_sample_payload() -> Dict[str, Any]:
    return json.loads(SAMPLE_PATH.read_text(encoding="utf-8"))


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--snapshot", help="PRIMARY: saved forecast snapshot (CSV/JSON, brief section 3 columns)")
    ap.add_argument("--snapshot-config", help="Snapshot config JSON (default config/snapshot_config.json)")
    ap.add_argument("--version", help="Current version_name in the snapshot (default: latest forecast_cutoff_date)")
    ap.add_argument("--daily-master", help="SECONDARY: Daily Master export (.csv/.json synthetic, or .xlsx/.xlsm on the app side)")
    ap.add_argument("--forecast", help="Approved cash forecast payload JSON (with optional daily_flows)")
    ap.add_argument("--daily-snapshot", help="Optional tidy daily forecast snapshot (CSV/JSON)")
    ap.add_argument("--as-of", help="Dashboard date YYYY-MM-DD (default from config)")
    ap.add_argument("--config", help="Config JSON (default config/cashflow_table_config.json)")
    ap.add_argument("--mapping", help="Daily Master mapping JSON (default config/daily_master_mapping.json)")
    ap.add_argument("--out", required=True, help="Output payload JSON")
    ap.add_argument("--preview", help="Optional output HTML with the payload injected")
    a = ap.parse_args(argv)
    payload = build_from_files(a.daily_master, a.forecast, a.daily_snapshot, a.as_of, a.config, a.mapping,
                               snapshot_path=a.snapshot, snapshot_config_path=a.snapshot_config,
                               current_version_name=a.version)
    problems = validate_payload(payload)
    Path(a.out).write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    if a.preview:
        Path(a.preview).write_text(build_component_html(payload), encoding="utf-8")
    print(json.dumps({"out": a.out, "problems": problems, "warnings": payload["warnings"]}, indent=2))
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
