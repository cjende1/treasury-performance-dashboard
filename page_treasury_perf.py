"""
Treasury — 2026 Performance Desk: drop-in Streamlit page
=========================================================
Renders the offline, self-contained dark-mode Apache ECharts dashboard
(perf_dashboard_template.html) from ONE JSON payload that follows
DATA_CONTRACT.md.

The page does no performance math. Any Python calculation engine can feed it:
pass the dict your engine produces (mapped to DATA_CONTRACT.md) as data_dict.
If no dict is given, the bundled synthetic sample_data.json is shown.

Standalone preview:
    streamlit run page_treasury_perf.py

Inside an existing Streamlit app:
    from page_treasury_perf import render_treasury_performance_page
    render_treasury_performance_page(my_engine_output_dict)

Requires: streamlit (no network access; ECharts is bundled inline in the template).
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Dict, List, Optional

import streamlit as st
import streamlit.components.v1 as components

BASE_DIR = Path(__file__).resolve().parent
TEMPLATE_PATH = BASE_DIR / "perf_dashboard_template.html"
SAMPLE_DATA_PATH = BASE_DIR / "sample_data.json"
DATA_PLACEHOLDER = "/*__PERF_DATA_JSON__*/null"

# Slices the template reads. The first six appear as portfolio-view pills.
REQUIRED_SLICES = ["combined", "onshore", "offshore", "all_cp", "4zt2_mmf", "4zt1_lvnav"]
ALLOCATION_SLICES = ["4zt2_cp", "4zt1_cp"]
DAILY_SERIES = ["bv_m", "book_yield_pct", "spread_bps", "cum_twr_pct", "bench_cum_twr_pct", "cum_alpha"]


def load_sample_data() -> Dict[str, Any]:
    """Load the bundled synthetic sample payload."""
    return json.loads(SAMPLE_DATA_PATH.read_text(encoding="utf-8"))


def validate_payload(data: Dict[str, Any]) -> List[str]:
    """Return a list of human-readable problems (empty list = payload looks valid)."""
    problems: List[str] = []
    if not isinstance(data, dict):
        return ["payload must be a dict / JSON object"]
    dates = data.get("dates")
    if not isinstance(dates, list) or not dates:
        problems.append("'dates' must be a non-empty list of 'YYYY-MM-DD' strings")
        n = 0
    else:
        n = len(dates)
    for key in ("sofr_daily_pct", "bench_daily_pct"):
        v = data.get(key)
        if not isinstance(v, list) or (n and len(v) != n):
            problems.append(f"'{key}' must be a list with the same length as 'dates' ({n})")
    for block in ("summary", "daily", "monthly", "quarterly"):
        b = data.get(block)
        if not isinstance(b, dict):
            problems.append(f"'{block}' must be an object keyed by slice")
            continue
        for s in REQUIRED_SLICES:
            if s not in b:
                problems.append(f"'{block}.{s}' is missing")
    daily = data.get("daily") or {}
    for s in REQUIRED_SLICES + ALLOCATION_SLICES:
        d = daily.get(s)
        if not isinstance(d, dict):
            if s in ALLOCATION_SLICES:
                problems.append(f"'daily.{s}' is missing (needed for the allocation chart)")
            continue
        for series in DAILY_SERIES:
            v = d.get(series)
            if not isinstance(v, list) or (n and len(v) != n):
                problems.append(f"'daily.{s}.{series}' must be a list of length {n}")
    cp = data.get("cp_analytics")
    if not isinstance(cp, dict) or not all(isinstance(cp.get(k), list) for k in ("by_tenor", "by_dealer", "by_issuer")):
        problems.append("'cp_analytics' must contain lists 'by_tenor', 'by_dealer', 'by_issuer'")
    return problems


def _json_safe(obj: Any) -> Any:
    """Convert numpy / pandas scalars, dates and NaN/Inf to plain JSON values."""
    if isinstance(obj, dict):
        return {str(k): _json_safe(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_json_safe(v) for v in obj]
    if hasattr(obj, "tolist") and not isinstance(obj, (str, bytes)):
        return _json_safe(obj.tolist())
    if hasattr(obj, "item") and not isinstance(obj, (str, bytes)):
        try:
            obj = obj.item()
        except Exception:  # pragma: no cover
            pass
    if isinstance(obj, float) and (math.isnan(obj) or math.isinf(obj)):
        return None
    if hasattr(obj, "isoformat") and not isinstance(obj, str):
        return obj.isoformat()
    return obj


def build_dashboard_html(data: Dict[str, Any], template_path: Path = TEMPLATE_PATH) -> str:
    """Inject a payload into the offline template and return the full HTML."""
    template = template_path.read_text(encoding="utf-8")
    if DATA_PLACEHOLDER not in template:
        raise ValueError(f"Template {template_path} is missing the data placeholder {DATA_PLACEHOLDER}")
    payload = json.dumps(_json_safe(data), allow_nan=False).replace("</", "<\\/")
    return template.replace(DATA_PLACEHOLDER, payload)


def render_treasury_performance_page(
    data_dict: Optional[Dict[str, Any]] = None,
    height: int = 1920,
    show_validation: bool = True,
) -> None:
    """Render the Treasury Performance dashboard.

    Parameters
    ----------
    data_dict:
        Any dict matching DATA_CONTRACT.md (e.g. the mapped output of your own
        calculation engine). None falls back to sample_data.json.
    height:
        Iframe height in pixels (default 1920).
    show_validation:
        Show a Streamlit warning listing contract problems, if any.
    """
    data = data_dict if data_dict is not None else load_sample_data()
    if show_validation:
        problems = validate_payload(data)
        if problems:
            st.warning("Performance payload does not fully match DATA_CONTRACT.md:\n\n- " + "\n- ".join(problems))
    components.html(build_dashboard_html(data), height=height, scrolling=True)


if __name__ == "__main__":
    st.set_page_config(page_title="Treasury — 2026 Performance Desk", layout="wide", initial_sidebar_state="collapsed")
    render_treasury_performance_page()

