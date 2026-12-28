"""Build and validate the executive_dashboard/v1 JSON payload.

Integrates real payloads from:
  - market_policy/v1  (Bloomberg WIRP / CME FedWatch + rate sensitivity + Breakeven adapter)
  - bank_exposure/v1  (Direct + LVNAV look-through bank exposure, Industry, Concentration, Ratings, Compliance)
  - cashflow_table.v1 (Past Week from Daily Master + Week Ahead from saved forecast snapshot)

Golden rules (per FORECAST_DASHBOARD_BUILD_BRIEF.md):
  - Synthetic data only in public repo; no hard-coded flow keys or issuer lists.
  - Signs are never flipped by the template: inflows positive, outflows negative, balances positive.
  - Entity normalization: accept 4ZT1 on ingest, always display 4ZTI; never emit "Domestic".
  - Graceful degradation: optional sections may be omitted without breaking the dashboard.
"""

from __future__ import annotations

import json
import math
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

HERE = Path(__file__).resolve().parent
SAMPLE_PATH = HERE / "sample_executive_dashboard.json"
GENERIC_SAMPLE_PATH = HERE / "sample_executive_generic_keys.json"
AWAITING_SOURCE_SAMPLE_PATH = HERE / "sample_executive_dashboard_awaiting_source.json"
TEMPLATE_PATH = HERE / "executive_dashboard_template.html"
DATA_PLACEHOLDER = "/*__EXEC_DASHBOARD_JSON__*/null"
CASHFLOW_FRAGMENT_PLACEHOLDER = "<!--__CASHFLOW_TABLE_FRAGMENT__-->"
SCHEMA = "executive_dashboard/v1"

BENCHMARK_CHOICES = ["SOFR−5bps", "DCPF3M", "DTB3", "4ZTI Sleeve Blend"]
NAV_DRIFT_FLAG_BPS = 10.0
NEAR_CAP_THRESHOLD = 0.80  # Amber within 20% of cap
STALE_FUND_DAYS = 45

EXEC_CONFIG_PATH = HERE / "config" / "executive_config.json"


def load_executive_compliance_config(path: Optional[Any] = None) -> Dict[str, Any]:
    """Compliance settings from executive_dashboard/config/executive_config.json (missing file -> {})."""
    p = Path(path) if path else EXEC_CONFIG_PATH
    try:
        return dict(json.loads(p.read_text(encoding="utf-8")).get("compliance") or {})
    except Exception:
        return {}


DEFAULT_ENTITY_LABELS = {
    "combined": "Combined",
    "onshore": "Onshore (4ZT2)",
    "offshore": "Offshore (4ZTI)",
}


def normalize_entity(raw: Optional[str]) -> Dict[str, str]:
    """Normalize account/entity strings. Accepts 4ZT1 -> 4ZTI. Never emits 'Domestic'."""
    s = (raw or "").strip().upper()
    if s in ("4ZT2", "ONSHORE", "DOMESTIC", "ONSHORE (4ZT2)", "US"):
        return {"scope": "onshore", "account": "4ZT2", "label": "Onshore (4ZT2)"}
    if s in ("4ZT1", "4ZTI", "OFFSHORE", "OFFSHORE (4ZTI)", "OFFSHORE (4ZT1)"):
        return {"scope": "offshore", "account": "4ZTI", "label": "Offshore (4ZTI)"}
    return {"scope": "combined", "account": "ALL", "label": "Combined"}


def compute_tier1_cap(
    daily_master_total_cash_usd: float,
    pct: float = 0.03,
    buffer_usd: float = 10_000_000.0,
) -> float:
    """Tier 1 per-issuer cap = 3% of Daily Master total cash minus $10M buffer."""
    return round(max(0.0, float(daily_master_total_cash_usd) * pct - float(buffer_usd)), 2)


def _derive_exceptions(
    scope_key: str,
    as_of: str,
    bank_exposure: Optional[Dict[str, Any]],
    limit_utilization: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """Build exceptions list: breaches, within 20% of cap, unclassified issuers, stale fund holdings."""
    exceptions: List[Dict[str, Any]] = []

    for item in limit_utilization:
        util = float(item.get("utilization_pct", 0.0)) / 100.0
        status = str(item.get("status", "PASS")).upper()
        exp_m = item["exposure_usd"] / 1e6
        cap_m = item["cap_usd"] / 1e6
        if status == "BREACH" or util >= 1.0:
            exceptions.append({
                "severity": "BREACH",
                "category": "limit_breach",
                "title": f"Limit breach: {item['issuer']}",
                "detail": f"{item.get('tier', 'Tier 1')} utilization {item['utilization_pct']:.1f}% ({exp_m:.1f}M vs {cap_m:.1f}M cap)",
                "account": item.get("account", "4ZTI"),
            })
        elif util >= NEAR_CAP_THRESHOLD:
            exceptions.append({
                "severity": "WARN",
                "category": "near_cap",
                "title": f"Within 20% of cap: {item['issuer']}",
                "detail": f"{item.get('tier', 'Tier 1')} utilization {item['utilization_pct']:.1f}% ({exp_m:.1f}M / {cap_m:.1f}M)",
                "account": item.get("account", "4ZTI"),
            })

    if isinstance(bank_exposure, dict):
        be_block = bank_exposure.get("bank_exposure") or {}
        unmapped = be_block.get("unmapped") or []
        for u in unmapped:
            acct = normalize_entity(u.get("account")).get("account", "4ZTI")
            if scope_key == "onshore" and acct != "4ZT2":
                continue
            if scope_key == "offshore" and acct != "4ZTI":
                continue
            amt_m = float(u.get("amount", u.get("balance", 0.0))) / 1e6
            exceptions.append({
                "severity": "WARN",
                "category": "unclassified",
                "title": f"Unclassified issuer: {u.get('name') or u.get('issuer') or 'Unknown'}",
                "detail": f"USD {amt_m:.1f}M requires Industry/Override mapping.",
                "account": acct,
            })

        try:
            as_of_dt = date.fromisoformat(as_of)
        except ValueError:
            as_of_dt = date.today()
        for f in bank_exposure.get("funds") or []:
            h_as_of = f.get("holdings_as_of")
            if h_as_of:
                try:
                    age = (as_of_dt - date.fromisoformat(h_as_of)).days
                    if age > STALE_FUND_DAYS:
                        exceptions.append({
                            "severity": "WARN",
                            "category": "stale_fund",
                            "title": f"Stale fund holdings: {f.get('short_name') or f.get('fund_name')}",
                            "detail": f"Holdings dated {h_as_of} ({age} days old; threshold {STALE_FUND_DAYS}d).",
                            "account": "4ZTI",
                        })
                except ValueError:
                    pass

        for w in bank_exposure.get("warnings") or []:
            code = str(w.get("code", "")).upper()
            if code in ("STALE_HOLDINGS", "SSB_DIR_DEFAULT", "UNMAPPED_ISSUER"):
                exceptions.append({
                    "severity": "INFO" if w.get("level") == "info" else "WARN",
                    "category": "stale_fund" if "STALE" in code else "policy_notice",
                    "title": w.get("code", "Notice"),
                    "detail": w.get("text", ""),
                    "account": "4ZTI",
                })

    sev_rank = {"BREACH": 0, "WARN": 1, "INFO": 2}
    exceptions.sort(key=lambda e: sev_rank.get(e["severity"], 9))
    return exceptions


def _bank_limit_exceptions(scope_key: str, bank_exposure: Optional[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Per-bank allocation exceptions (breach, >= warn utilization, 'No allocation on file', as-of mismatch)."""
    if not isinstance(bank_exposure, dict):
        return []
    out: List[Dict[str, Any]] = []
    for e in (bank_exposure.get("compliance") or {}).get("bank_limit_exceptions") or []:
        if e.get("scope") != scope_key:
            continue
        accts = e.get("accounts") or []
        labels = sorted({normalize_entity(a)["account"] for a in accts}) if accts else []
        out.append({
            "severity": e.get("severity", "WARN"),
            "category": e.get("category", "bank_limit"),
            "title": e.get("title", ""),
            "detail": e.get("detail", ""),
            "account": "/".join(labels) if labels else "ALL",
        })
    return out


def build_executive_payload(
    *,
    as_of: str,
    daily_master_total_cash_usd: float,
    scopes_input: Dict[str, Dict[str, Any]],
    market_policy: Optional[Dict[str, Any]] = None,
    bank_exposure: Optional[Dict[str, Any]] = None,
    cashflow_table: Optional[Dict[str, Any]] = None,
    synthetic: bool = False,
    entity_labels: Optional[Dict[str, str]] = None,
    default_benchmark: str = "SOFR−5bps",
    direct_bank_limits_override: Optional[Dict[str, Any]] = None,
    last_updated: Optional[str] = None,
    today_status: Optional[str] = None,
    lock_time: Optional[str] = None,
    compliance_config: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Assemble an executive_dashboard/v1 payload from modular Treasury inputs."""
    labels = dict(DEFAULT_ENTITY_LABELS)
    if entity_labels:
        labels.update(entity_labels)

    ccfg = compliance_config if compliance_config is not None else load_executive_compliance_config()
    tier1_pct = float(ccfg.get("tier1_daily_master_pct", 0.03))
    tier1_buffer = float(ccfg.get("tier1_buffer_usd", 10_000_000.0))
    tier1_cap = compute_tier1_cap(daily_master_total_cash_usd, tier1_pct, tier1_buffer)
    bank_limits_summary = None
    if isinstance(bank_exposure, dict):
        bank_limits_summary = (bank_exposure.get("compliance") or {}).get("direct_bank_limits")
    if direct_bank_limits_override:
        direct_limits = direct_bank_limits_override
    elif isinstance(bank_limits_summary, dict) and bank_limits_summary.get("status") == "loaded":
        direct_limits = dict(bank_limits_summary)
    else:
        direct_limits = {
            "status": "awaiting_source",
            "message": "Waiting for direct bank limits file",
        }

    compliance_rules = {
        "daily_master_total_cash_usd": round(float(daily_master_total_cash_usd), 2),
        "tier1_formula": "3% of Daily Master total cash minus $10M buffer",
        "tier1_pct": tier1_pct,
        "tier1_buffer_usd": tier1_buffer,
        "tier1_cap_usd": tier1_cap,
        "tier2_per_issuer_usd": float(ccfg.get("tier2_per_issuer_usd", 25_000_000.0)),
        "tier2_max_maturity_months": int(ccfg.get("tier2_max_maturity_months", 3)),
        "tier2_portfolio_cap_pct": float(ccfg.get("tier2_portfolio_cap_pct", 5.0)),
        "tier2_portfolio_cap_status": ccfg.get(
            "tier2_portfolio_cap_status", "CONFIRMED by Christian Dec 27, 2026: 5% of total portfolio"
        ),
        "direct_bank_limits": direct_limits,
    }

    scopes: Dict[str, Any] = {}
    for scope_key in ("combined", "onshore", "offshore"):
        raw = scopes_input.get(scope_key) or {}
        kpis = dict(raw.get("kpis") or {})

        if isinstance(bank_exposure, dict):
            be_sc = ((bank_exposure.get("bank_exposure") or {}).get("scopes") or {}).get(scope_key)
            if isinstance(be_sc, dict):
                kpis.setdefault("bank_exposure_usd", be_sc.get("total_bank_exposure", 0.0))
                kpis.setdefault("bank_exposure_pct", be_sc.get("total_bank_exposure_pct", 0.0))

        limit_util = list(raw.get("limit_utilization") or [])
        if not limit_util and isinstance(bank_exposure, dict):
            comp_sc = ((bank_exposure.get("compliance") or {}).get("scopes") or {}).get(scope_key) or {}
            for tier_key, tier_lbl in (("tier1_issuers", "Tier 1"), ("tier2_issuers", "Tier 2")):
                for iss in comp_sc.get(tier_key) or []:
                    util_pct = round(float(iss.get("utilization", 0.0)) * 100.0, 1)
                    st_lbl = "BREACH" if util_pct >= 100.0 else ("WARN" if util_pct >= 80.0 else "PASS")
                    accts = [normalize_entity(a)["account"] for a in (iss.get("accounts") or ["offshore"])]
                    limit_util.append({
                        "issuer": iss["name"],
                        "tier": tier_lbl,
                        "exposure_usd": round(float(iss["amount"]), 2),
                        "cap_usd": round(float(iss["limit"]), 2),
                        "utilization_pct": util_pct,
                        "status": st_lbl,
                        "account": "/".join(sorted(set(accts))),
                    })
            limit_util.sort(key=lambda r: r["utilization_pct"], reverse=True)

        exceptions = raw.get("exceptions")
        if exceptions is None:
            exceptions = _derive_exceptions(scope_key, as_of, bank_exposure, limit_util)
            exceptions = exceptions + _bank_limit_exceptions(scope_key, bank_exposure)
            sev_rank = {"BREACH": 0, "WARN": 1, "INFO": 2}
            exceptions.sort(key=lambda e: sev_rank.get(e["severity"], 9))

        if any(e["severity"] == "BREACH" for e in exceptions) or any(r["status"] == "BREACH" for r in limit_util):
            comp_badge = "BREACH"
        elif any(e["severity"] == "WARN" for e in exceptions) or any(r["status"] == "WARN" for r in limit_util):
            comp_badge = "WARN"
        else:
            comp_badge = "PASS"
        kpis["compliance_status"] = comp_badge
        kpis["exception_count"] = len(exceptions)

        lvnav_rows = []
        for row in raw.get("lvnav_stability") or []:
            mtm = float(row.get("mtm_nav", 1.0))
            drift_bps = round((mtm - 1.0) * 10000.0, 2)
            lvnav_rows.append({
                **row,
                "par_nav": 1.0000,
                "mtm_nav": round(mtm, 5),
                "drift_bps": drift_bps,
                "flagged": abs(drift_bps) >= NAV_DRIFT_FLAG_BPS,
            })

        rs100 = dict(raw.get("rate_sensitivity_100bp") or {})
        if isinstance(market_policy, dict):
            mp_sc = (market_policy.get("scopes") or {}).get(scope_key)
            if isinstance(mp_sc, dict):
                imp = mp_sc.get("impacts") or {}
                rs100["portfolio_impact_25bp_usd"] = imp.get("+25bp", 0.0)
                rs100["portfolio_impact_50bp_usd"] = imp.get("+50bp", 0.0)
                rs100["portfolio_impact_100bp_usd"] = imp.get("+100bp", 0.0)
                cp_imp_100 = round(sum(h["impact_100bp"] for h in mp_sc.get("holdings", []) if h.get("instrument_type") == "CP"), 2)
                lv_imp_100 = round(sum(h["impact_100bp"] for h in mp_sc.get("holdings", []) if h.get("instrument_type") == "LVNAV"), 2)
                mmf_imp_100 = round(sum(h["impact_100bp"] for h in mp_sc.get("holdings", []) if h.get("instrument_type") == "MMF"), 2)
                rs100["cp_opportunity_cost_100bp_usd"] = cp_imp_100
                rs100["lvnav_nav_impact_100bp_usd"] = lv_imp_100
                rs100["mmf_impact_100bp_usd"] = mmf_imp_100
                rs100["by_bucket"] = [
                    {"label": "Commercial Paper (Opp. Cost)", "impact_100bp_usd": cp_imp_100, "impact_minus_100bp_usd": round(-cp_imp_100, 2)},
                    {"label": "Offshore LVNAVs (NAV Drift)", "impact_100bp_usd": lv_imp_100, "impact_minus_100bp_usd": round(-lv_imp_100, 2)},
                    {"label": "Onshore Govt MMFs", "impact_100bp_usd": mmf_imp_100, "impact_minus_100bp_usd": round(-mmf_imp_100, 2)},
                ]

        scopes[scope_key] = {
            "kpis": kpis,
            "exceptions": exceptions,
            "maturity_ladder": raw.get("maturity_ladder") or {"buckets": [], "total_maturing_7d_usd": 0.0, "total_maturing_30d_usd": 0.0},
            "blotter": raw.get("blotter") or {"as_of": as_of, "executed_count": 0, "pending_count": 0, "executed_usd": 0.0, "income_today_vs_budget": None, "trades": []},
            "waterfall": raw.get("waterfall") or {"unit": "USD millions", "opening_cash": 0.0, "inflows": 0.0, "outflows": 0.0, "projected_ending_cash": 0.0, "flow_keys": [], "flows": []},
            "limit_utilization": limit_util,
            "industry_breakdown": raw.get("industry_breakdown"),
            "lvnav_stability": lvnav_rows,
            "rate_sensitivity_100bp": rs100,
        }

    return {
        "schema": SCHEMA,
        "meta": {
            "title": "Merck Treasury — Executive Dashboard",
            "subtitle": "Daily Liquidity · Yield vs Benchmark · Maturity Ladder · Compliance · Market & Policy",
            "as_of": as_of,
            **({"last_updated": last_updated} if last_updated is not None else {}),
            **({"today_status": today_status} if today_status is not None else {}),
            **({"lock_time": lock_time} if lock_time is not None else {}),
            "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "synthetic": bool(synthetic),
            "entity_labels": labels,
            "account_labels": {"onshore": "4ZT2", "offshore": "4ZTI"},
            "scopes": ["combined", "onshore", "offshore"],
            "benchmarks": BENCHMARK_CHOICES,
            "default_benchmark": default_benchmark if default_benchmark in BENCHMARK_CHOICES else BENCHMARK_CHOICES[0],
            "nav_drift_flag_bps": NAV_DRIFT_FLAG_BPS,
            "near_cap_threshold_pct": round(NEAR_CAP_THRESHOLD * 100.0, 1),
        },
        "compliance_rules": compliance_rules,
        "scopes": scopes,
        "market_policy": market_policy,
        "bank_exposure": bank_exposure,
        "cashflow_table": cashflow_table,
    }


def validate_payload(data: Dict[str, Any]) -> List[str]:
    """Validate an executive_dashboard/v1 payload. Returns list of issues ([] = valid)."""
    problems: List[str] = []
    if not isinstance(data, dict):
        return ["payload must be a dict / JSON object"]
    if data.get("schema") != SCHEMA:
        problems.append(f"schema must be '{SCHEMA}' (got {data.get('schema')!r})")

    meta = data.get("meta")
    if not isinstance(meta, dict):
        problems.append("missing 'meta' object")
    else:
        for req in ("title", "as_of", "entity_labels", "benchmarks", "default_benchmark"):
            if req not in meta:
                problems.append(f"'meta.{req}' is missing")
        if "domestic" in json.dumps(meta).lower():
            problems.append("'meta' must not contain 'Domestic'; use 'Onshore' / '4ZT2'")
        if "last_updated" in meta and meta["last_updated"] is not None:
            lu = meta["last_updated"]
            if not isinstance(lu, str):
                problems.append("'meta.last_updated' must be an ISO-8601 string with timezone")
            else:
                try:
                    parsed_lu = datetime.fromisoformat(lu.replace("Z", "+00:00"))
                    if parsed_lu.tzinfo is None:
                        problems.append("'meta.last_updated' must include a timezone offset")
                except ValueError:
                    problems.append(f"'meta.last_updated' is not a valid ISO-8601 timestamp: {lu!r}")
        if "today_status" in meta and meta["today_status"] is not None:
            if meta["today_status"] not in ("preliminary", "locked"):
                problems.append(f"'meta.today_status' must be 'preliminary' or 'locked' (got {meta['today_status']!r})")
        if "lock_time" in meta and meta["lock_time"] is not None:
            lt = str(meta["lock_time"]).strip()
            parts = lt.split(":")
            valid_lt = (
                len(parts) == 2
                and len(parts[0]) == 2
                and len(parts[1]) == 2
                and parts[0].isdigit()
                and parts[1].isdigit()
                and 0 <= int(parts[0]) <= 23
                and 0 <= int(parts[1]) <= 59
            )
            if not valid_lt:
                problems.append(f"'meta.lock_time' must be 'HH:MM' 24-hour format (got {lt!r})")

    cr = data.get("compliance_rules")
    if not isinstance(cr, dict):
        problems.append("missing 'compliance_rules' object")
    else:
        for k in ("tier1_cap_usd", "tier2_per_issuer_usd", "tier2_max_maturity_months", "tier2_portfolio_cap_pct", "direct_bank_limits"):
            if k not in cr:
                problems.append(f"'compliance_rules.{k}' is missing")
        dm = cr.get("daily_master_total_cash_usd")
        if dm is not None:
            expected_t1 = compute_tier1_cap(dm, cr.get("tier1_pct", 0.03), cr.get("tier1_buffer_usd", 10_000_000.0))
            if abs(float(cr.get("tier1_cap_usd", 0.0)) - expected_t1) > 1.0:
                problems.append(f"tier1_cap_usd ({cr.get('tier1_cap_usd')}) does not match 3% * Daily Master - $10M ({expected_t1})")

    scopes = data.get("scopes")
    if not isinstance(scopes, dict):
        problems.append("missing 'scopes' object")
        return problems

    def _is_num(v: Any) -> bool:
        return isinstance(v, (int, float)) and not isinstance(v, bool)

    def _is_num_or_none(v: Any) -> bool:
        return v is None or _is_num(v)

    def _check_bench_map(bmap: Any, prefix: str) -> None:
        if not isinstance(bmap, dict):
            problems.append(f"'{prefix}' must be an object")
            return
        for bname, bobj in bmap.items():
            if not isinstance(bobj, dict):
                problems.append(f"'{prefix}.{bname}' must be an object")
                continue
            if not _is_num_or_none(bobj.get("rate_pct")):
                problems.append(f"'{prefix}.{bname}.rate_pct' must be a number or null")
            if not _is_num_or_none(bobj.get("spread_bps")):
                problems.append(f"'{prefix}.{bname}.spread_bps' must be a number or null")
            if "status" in bobj and bobj["status"] is not None and not isinstance(bobj["status"], str):
                problems.append(f"'{prefix}.{bname}.status' must be a string or null")

    for s in ("combined", "onshore", "offshore"):
        sc = scopes.get(s)
        if not isinstance(sc, dict):
            problems.append(f"'scopes.{s}' is missing")
            continue
        kpis = sc.get("kpis") or {}
        for k in ("total_portfolio_usd", "book_yield_pct", "benchmarks", "wam_days", "wal_days", "compliance_status"):
            if k not in kpis:
                problems.append(f"'scopes.{s}.kpis.{k}' is missing")
        if "wal_days" in kpis and not _is_num_or_none(kpis.get("wal_days")):
            problems.append(f"'scopes.{s}.kpis.wal_days' must be a number or null")
        bm = kpis.get("benchmarks") or {}
        _check_bench_map(bm, f"scopes.{s}.kpis.benchmarks")
        for bname in BENCHMARK_CHOICES:
            if bname not in bm:
                problems.append(f"'scopes.{s}.kpis.benchmarks.{bname}' is missing")

        # Optional P3: kpis.composition
        comp = kpis.get("composition")
        if comp is not None:
            if not isinstance(comp, list):
                problems.append(f"'scopes.{s}.kpis.composition' must be a list")
            else:
                for idx, item in enumerate(comp):
                    if not isinstance(item, dict) or not isinstance(item.get("label"), str) or not _is_num(item.get("usd")):
                        problems.append(f"'scopes.{s}.kpis.composition[{idx}]' must have string 'label' and numeric 'usd'")

        # Optional P5: kpis.wam_breakdown
        wb = kpis.get("wam_breakdown")
        if wb is not None:
            if not isinstance(wb, list):
                problems.append(f"'scopes.{s}.kpis.wam_breakdown' must be a list")
            else:
                for idx, item in enumerate(wb):
                    if not isinstance(item, dict) or not isinstance(item.get("label"), str) or not _is_num_or_none(item.get("wam_days")):
                        problems.append(f"'scopes.{s}.kpis.wam_breakdown[{idx}]' must have string 'label' and numeric/null 'wam_days'")

        wf = sc.get("waterfall") or {}
        if "horizon_label" in wf and wf["horizon_label"] is not None and not isinstance(wf["horizon_label"], str):
            problems.append(f"'scopes.{s}.waterfall.horizon_label' must be a string or null")
        flows = wf.get("flows") or []
        if flows:
            op = float(wf.get("opening_cash", 0.0))
            end = float(wf.get("projected_ending_cash", 0.0))
            net_flows = sum(float(f.get("amount", 0.0)) for f in flows if not f.get("is_subtotal"))
            if abs((op + net_flows) - end) > 0.05:
                problems.append(
                    f"'scopes.{s}.waterfall' identity failed: opening({op}) + flows({net_flows:.2f}) != ending({end})"
                )

        blotter = sc.get("blotter") or {}
        for deprecated_key in ("planned_count", "planned_usd"):
            if deprecated_key in blotter:
                problems.append(
                    f"'scopes.{s}.blotter.{deprecated_key}' is deprecated and must be removed (no daily trade plan)"
                )
        inc = blotter.get("income_today_vs_budget")
        if inc is not None:
            if not isinstance(inc, dict):
                problems.append(f"'scopes.{s}.blotter.income_today_vs_budget' must be an object")
            else:
                for rk in ("actual_usd", "budget_usd", "annual_budget_usd"):
                    if rk not in inc:
                        problems.append(f"'scopes.{s}.blotter.income_today_vs_budget.{rk}' is missing")
                for nk in ("actual_usd", "budget_usd", "annual_budget_usd", "variance_usd", "pct_of_budget"):
                    if nk in inc and not _is_num_or_none(inc.get(nk)):
                        problems.append(f"'scopes.{s}.blotter.income_today_vs_budget.{nk}' must be a number or null")

        yw = kpis.get("yield_windows")
        if yw is not None:
            if not isinstance(yw, dict):
                problems.append(f"'scopes.{s}.kpis.yield_windows' must be an object")
            else:
                for wk in ("today", "mtd", "ytd"):
                    if wk not in yw:
                        problems.append(f"'scopes.{s}.kpis.yield_windows.{wk}' is missing")
                    elif isinstance(yw[wk], dict) and yw[wk].get("benchmarks") is not None:
                        _check_bench_map(yw[wk]["benchmarks"], f"scopes.{s}.kpis.yield_windows.{wk}.benchmarks")

        ml = sc.get("maturity_ladder") or {}
        if "bucketing_mode" in ml and ml["bucketing_mode"] not in ("weekly", "weekly_then_monthly"):
            problems.append(f"'scopes.{s}.maturity_ladder.bucketing_mode' must be 'weekly' or 'weekly_then_monthly'")
        for bidx, bkt in enumerate(ml.get("buckets") or []):
            if isinstance(bkt, dict):
                for ok in ("tier1_cp_usd", "tier2_cp_usd", "avg_yield_pct"):
                    if ok in bkt and not _is_num_or_none(bkt.get(ok)):
                        problems.append(f"'scopes.{s}.maturity_ladder.buckets[{bidx}].{ok}' must be a number or null")

        # Optional P18: lvnav_stability[].history
        for lidx, lv in enumerate(sc.get("lvnav_stability") or []):
            if isinstance(lv, dict) and lv.get("history") is not None:
                if not isinstance(lv["history"], list):
                    problems.append(f"'scopes.{s}.lvnav_stability[{lidx}].history' must be a list")
                else:
                    for hidx, pt in enumerate(lv["history"]):
                        if not isinstance(pt, dict) or not isinstance(pt.get("date"), str) or not _is_num(pt.get("mtm_nav")):
                            problems.append(f"'scopes.{s}.lvnav_stability[{lidx}].history[{hidx}]' must have string 'date' and numeric 'mtm_nav'")

        # Optional P19: rate_sensitivity_100bp.by_bucket[].impact_minus_100bp_usd
        rs = sc.get("rate_sensitivity_100bp") or {}
        for ridx, rbk in enumerate(rs.get("by_bucket") or []):
            if isinstance(rbk, dict) and "impact_minus_100bp_usd" in rbk:
                if not _is_num_or_none(rbk.get("impact_minus_100bp_usd")):
                    problems.append(f"'scopes.{s}.rate_sensitivity_100bp.by_bucket[{ridx}].impact_minus_100bp_usd' must be a number or null")

        ib = sc.get("industry_breakdown")
        if ib is not None:
            if not isinstance(ib, dict) or not isinstance(ib.get("rows"), list):
                problems.append(f"'scopes.{s}.industry_breakdown' must be an object with 'rows' list")
            else:
                tot_ind = sum(float(r.get("exposure_usd", 0.0)) for r in ib["rows"])
                port_tot = float(kpis.get("total_portfolio_usd", 0.0))
                if port_tot > 0 and abs(tot_ind - port_tot) > max(1.0, port_tot * 0.001):
                    problems.append(
                        f"'scopes.{s}.industry_breakdown' sum ({tot_ind:.2f}) does not tie to total_portfolio_usd ({port_tot:.2f})"
                    )

    # Optional P17: bank_exposure.funds[].holdings_as_of_date (YYYY-MM-DD)
    be = data.get("bank_exposure")
    if isinstance(be, dict) and isinstance(be.get("funds"), list):
        for fidx, fund in enumerate(be["funds"]):
            if isinstance(fund, dict) and "holdings_as_of_date" in fund and fund["holdings_as_of_date"] is not None:
                hdate = fund["holdings_as_of_date"]
                if not isinstance(hdate, str):
                    problems.append(f"'bank_exposure.funds[{fidx}].holdings_as_of_date' must be a YYYY-MM-DD string or null")
                else:
                    try:
                        date.fromisoformat(hdate)
                    except ValueError:
                        problems.append(f"'bank_exposure.funds[{fidx}].holdings_as_of_date' is not a valid YYYY-MM-DD date: {hdate!r}")

    return problems


def _json_safe(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {str(k): _json_safe(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_json_safe(v) for v in obj]
    if isinstance(obj, float) and (math.isnan(obj) or math.isinf(obj)):
        return None
    if hasattr(obj, "isoformat") and not isinstance(obj, str):
        return obj.isoformat()
    return obj


def load_sample_data() -> Dict[str, Any]:
    return json.loads(SAMPLE_PATH.read_text(encoding="utf-8"))
