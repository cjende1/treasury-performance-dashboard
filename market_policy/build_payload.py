"""Build and validate the market_policy/v1 JSON payload."""

from __future__ import annotations

import json
import math
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from .calc.breakeven import BreakevenAdapter, get_breakeven_adapter
from .calc.rate_sensitivity import compute_scope_sensitivity
from .ingest.pm_holdings import ingest_pm_holdings
from .ingest.wirp import ingest_wirp

HERE = Path(__file__).resolve().parent
SAMPLE_WIRP_PATH = HERE / "sample_inputs" / "wirp_synthetic.csv"
SAMPLE_PM_PATH = HERE / "sample_inputs" / "pm_holdings_synthetic.csv"
SAMPLE_OUTPUT_PATH = HERE / "sample_market_policy.json"
TEMPLATE_PATH = HERE / "market_policy_template.html"
DATA_PLACEHOLDER = "/*__MARKET_POLICY_JSON__*/null"
SCHEMA = "market_policy/v1"

DEFAULT_ENTITY_LABELS = {
    "combined": "Combined",
    "onshore": "Onshore (4ZT2)",
    "offshore": "Offshore (4ZTI)",
}


def build_market_policy_payload(
    *,
    wirp_path: Optional[Path | str] = None,
    policy_data: Optional[Dict[str, Any]] = None,
    pm_holdings_path: Optional[Path | str] = None,
    holdings: Optional[List[Dict[str, Any]]] = None,
    as_of: Optional[str] = None,
    synthetic: bool = False,
    entity_labels: Optional[Dict[str, str]] = None,
    breakeven_adapter: Optional[BreakevenAdapter] = None,
) -> Dict[str, Any]:
    """Assemble a complete market_policy/v1 payload from WIRP/CME + Bloomberg PM holdings."""
    if policy_data is None:
        wpath = Path(wirp_path) if wirp_path else SAMPLE_WIRP_PATH
        policy_data = ingest_wirp(wpath, as_of_override=as_of)

    if holdings is None:
        pmpath = Path(pm_holdings_path) if pm_holdings_path else SAMPLE_PM_PATH
        holdings = ingest_pm_holdings(pmpath)

    effective_as_of = as_of or policy_data.get("as_of") or "2026-12-18"
    current_rate = float(policy_data.get("current_rate_pct", 4.33))
    next_mtg = policy_data.get("next_meeting") or (policy_data.get("meetings") or [None])[0]
    days_to_fomc = float(next_mtg.get("days_away", 30)) if isinstance(next_mtg, dict) and next_mtg.get("days_away") is not None else 30.0

    scope_map = {
        "combined": holdings,
        "onshore": [h for h in holdings if h.get("scope") == "onshore"],
        "offshore": [h for h in holdings if h.get("scope") == "offshore"],
    }

    scopes: Dict[str, Any] = {}
    strip: Dict[str, Any] = {}
    for scope_key, subset in scope_map.items():
        sens = compute_scope_sensitivity(
            subset,
            current_rate_pct=current_rate,
            days_to_fomc=days_to_fomc,
            breakeven_adapter=breakeven_adapter,
        )
        scopes[scope_key] = sens
        strip[scope_key] = {
            "next_meeting_date": next_mtg["meeting_date"] if next_mtg else None,
            "days_to_fomc": int(round(days_to_fomc)),
            "prob_cut_pct": next_mtg["prob_cut_pct"] if next_mtg else 0.0,
            "prob_hold_pct": next_mtg["prob_hold_pct"] if next_mtg else 0.0,
            "prob_hike_pct": next_mtg["prob_hike_pct"] if next_mtg else 0.0,
            "implied_rate_pct": next_mtg["implied_rate_pct"] if next_mtg else current_rate,
            "portfolio_impact_25bp": sens["impacts"]["+25bp"],
            "portfolio_impact_50bp": sens["impacts"]["+50bp"],
            "portfolio_impact_100bp": sens["impacts"]["+100bp"],
            "top3_sensitive": [
                {
                    "parent": r["parent"],
                    "mv_usd": r["mv_usd"],
                    "weighted_days": r["weighted_days"],
                    "impact_25bp": r["impact_25bp"],
                    "impact_50bp": r["impact_50bp"],
                    "breakeven_overnight_pct": r["breakeven_overnight_pct"],
                }
                for r in sens["top3_sensitive"]
            ],
        }

    adapter_name = (breakeven_adapter or get_breakeven_adapter()).engine_name
    labels = dict(DEFAULT_ENTITY_LABELS)
    if entity_labels:
        labels.update(entity_labels)

    return {
        "schema": SCHEMA,
        "meta": {
            "title": "Market & Policy — Fed Rate Path & Portfolio Rate Sensitivity",
            "as_of": effective_as_of,
            "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "source": policy_data.get("source", "bloomberg_wirp"),
            "synthetic": bool(synthetic),
            "entity_labels": labels,
            "scopes": ["combined", "onshore", "offshore"],
            "breakeven_engine": adapter_name,
            "cp_opportunity_cost_note": (
                "CP holdings are held to maturity: mark-to-market impacts under a rate hike "
                "represent opportunity cost vs. rolling overnight, not realized accounting losses."
            ),
        },
        "policy": {
            "current_rate_pct": current_rate,
            "next_meeting": next_mtg,
            "meetings": policy_data.get("meetings", []),
        },
        "scopes": scopes,
        "strip": strip,
        "warnings": list(policy_data.get("warnings", [])),
    }


def validate_payload(data: Dict[str, Any]) -> List[str]:
    """Validate a market_policy/v1 payload. Returns list of error messages ([] = valid)."""
    problems: List[str] = []
    if not isinstance(data, dict):
        return ["payload must be a JSON object / dict"]
    if data.get("schema") != SCHEMA:
        problems.append(f"schema must be '{SCHEMA}' (got {data.get('schema')!r})")
    for req in ("meta", "policy", "scopes", "strip"):
        if not isinstance(data.get(req), dict):
            problems.append(f"missing or invalid top-level object '{req}'")
    policy = data.get("policy") or {}
    if not isinstance(policy.get("meetings"), list) or not policy["meetings"]:
        problems.append("'policy.meetings' must be a non-empty list")
    if not isinstance(policy.get("next_meeting"), dict):
        problems.append("'policy.next_meeting' must be an object")
    scopes = data.get("scopes") or {}
    strip = data.get("strip") or {}
    for s in ("combined", "onshore", "offshore"):
        if s not in scopes or not isinstance(scopes[s], dict):
            problems.append(f"'scopes.{s}' is missing")
        else:
            sc = scopes[s]
            for k in ("portfolio_mv_usd", "impacts", "top3_sensitive", "by_parent", "holdings"):
                if k not in sc:
                    problems.append(f"'scopes.{s}.{k}' is missing")
            imp = sc.get("impacts") or {}
            for shock in ("+25bp", "+50bp", "+100bp"):
                if shock not in imp:
                    problems.append(f"'scopes.{s}.impacts.{shock}' is missing")
        if s not in strip or not isinstance(strip[s], dict):
            problems.append(f"'strip.{s}' is missing")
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
    return json.loads(SAMPLE_OUTPUT_PATH.read_text(encoding="utf-8"))


def build_market_policy_html(data: Dict[str, Any], template_path: Path = TEMPLATE_PATH) -> str:
    template = Path(template_path).read_text(encoding="utf-8")
    if template.count(DATA_PLACEHOLDER) != 1:
        raise ValueError(f"Template must contain {DATA_PLACEHOLDER} exactly once")
    payload = json.dumps(_json_safe(data), allow_nan=False).replace("</", "<\\/")
    return template.replace(DATA_PLACEHOLDER, payload)


def generate_sample_file(output_path: Path = SAMPLE_OUTPUT_PATH) -> Dict[str, Any]:
    payload = build_market_policy_payload(
        wirp_path=SAMPLE_WIRP_PATH,
        pm_holdings_path=SAMPLE_PM_PATH,
        as_of="2026-12-18",
        synthetic=True,
    )
    errs = validate_payload(payload)
    if errs:
        raise ValueError(f"Sample market_policy payload failed validation: {errs}")
    output_path.write_text(json.dumps(_json_safe(payload), indent=2) + "\n", encoding="utf-8")
    return payload


if __name__ == "__main__":
    p = generate_sample_file()
    print(f"Wrote {SAMPLE_OUTPUT_PATH} — combined +25bp={p['strip']['combined']['portfolio_impact_25bp']:,.0f}, top3={[x['parent'] for x in p['strip']['combined']['top3_sensitive']]}")
