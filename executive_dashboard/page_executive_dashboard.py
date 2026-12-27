"""
Merck Treasury — Executive Dashboard & Market & Policy: drop-in Streamlit page
==============================================================================
Renders the offline, self-contained dark-mode Apache ECharts Executive Dashboard
(executive_dashboard_template.html) from ONE JSON payload following
DATA_CONTRACT_EXECUTIVE.md.

Embeds:
  - Past Week / Week Ahead cash flow table via cashflow_table.render_cashflow_table_fragment(payload)
    directly in the HTML markup (so scripts run cleanly and follow the host Print Ready theme).
  - Real bank_exposure/v1 payload inside the 4 exposure tabs, plus optional standalone
    render_bank_exposure_section() from bank_exposure.page_bank_exposure.
  - Real market_policy/v1 payload for both the landing page Market & Policy strip and the
    dedicated Market & Policy tab.

Standalone preview:
    streamlit run executive_dashboard/page_executive_dashboard.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any, Dict, Optional

BASE_DIR = Path(__file__).resolve().parent
REPO_ROOT = BASE_DIR.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from executive_dashboard.build_payload import (
    CASHFLOW_FRAGMENT_PLACEHOLDER,
    DATA_PLACEHOLDER,
    TEMPLATE_PATH,
    _json_safe,
    load_sample_data,
    validate_payload,
)
from market_policy.build_payload import (
    build_market_policy_html,
    load_sample_data as load_market_policy_sample,
    validate_payload as validate_market_policy_payload,
)

# Optional imports of sibling modules (available when staged together in repo)
try:
    from cashflow_table.build_payload import render_cashflow_table_fragment  # type: ignore
except Exception:  # pragma: no cover
    render_cashflow_table_fragment = None  # type: ignore

try:
    from bank_exposure.page_bank_exposure import render_bank_exposure_section  # type: ignore
except Exception:  # pragma: no cover
    render_bank_exposure_section = None  # type: ignore


def build_dashboard_html(
    data: Dict[str, Any],
    template_path: Path = TEMPLATE_PATH,
) -> str:
    """Inject executive_dashboard/v1 payload + cashflow_table fragment into the offline template."""
    template = Path(template_path).read_text(encoding="utf-8")
    n = template.count(DATA_PLACEHOLDER)
    if n != 1:
        raise ValueError(f"Template {template_path} must contain {DATA_PLACEHOLDER} exactly once (found {n})")

    cf_fragment = ""
    cf_payload = data.get("cashflow_table")
    if isinstance(cf_payload, dict) and render_cashflow_table_fragment is not None:
        cf_fragment = render_cashflow_table_fragment(cf_payload)
    elif isinstance(cf_payload, dict):
        cf_fragment = (
            '<div class="card"><div class="card-title">Past Week &amp; Week Ahead Cash Flows</div>'
            '<div class="muted">cashflow_table module not on PYTHONPATH; showing fallback summary.</div></div>'
        )
    else:
        cf_fragment = (
            '<div class="card"><div class="card-title">Past Week &amp; Week Ahead Cash Flows</div>'
            '<div class="muted">No cashflow_table payload supplied.</div></div>'
        )

    if CASHFLOW_FRAGMENT_PLACEHOLDER in template:
        template = template.replace(CASHFLOW_FRAGMENT_PLACEHOLDER, cf_fragment, 1)

    payload_json = json.dumps(_json_safe(data), allow_nan=False).replace("</", "<\\/")
    return template.replace(DATA_PLACEHOLDER, payload_json, 1)


def render_executive_dashboard_page(
    data_dict: Optional[Dict[str, Any]] = None,
    height: int = 2400,
    show_validation: bool = True,
    show_full_bank_exposure_section: bool = False,
) -> None:
    """Render the Executive Dashboard inside a Streamlit page."""
    import streamlit as st
    import streamlit.components.v1 as components

    data = data_dict if data_dict is not None else load_sample_data()
    if show_validation:
        problems = validate_payload(data)
        if problems:
            st.warning("Executive Dashboard payload validation issues:\n\n- " + "\n- ".join(problems))
    components.html(build_dashboard_html(data), height=height, scrolling=True)

    if show_full_bank_exposure_section and render_bank_exposure_section is not None and isinstance(data.get("bank_exposure"), dict):
        st.divider()
        render_bank_exposure_section(data["bank_exposure"])


def render_market_policy_page(
    data_dict: Optional[Dict[str, Any]] = None,
    height: int = 1350,
    show_validation: bool = True,
) -> None:
    """Render the standalone Market & Policy tab inside a Streamlit page."""
    import streamlit as st
    import streamlit.components.v1 as components

    data = data_dict if data_dict is not None else load_market_policy_sample()
    if show_validation:
        problems = validate_market_policy_payload(data)
        if problems:
            st.warning("Market & Policy payload validation issues:\n\n- " + "\n- ".join(problems))
    components.html(build_market_policy_html(data), height=height, scrolling=True)


if __name__ == "__main__":
    import streamlit as st

    st.set_page_config(page_title="Merck Treasury — Executive Dashboard", layout="wide", initial_sidebar_state="collapsed")
    render_executive_dashboard_page()
