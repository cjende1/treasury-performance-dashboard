"""Streamlit helper for the Bank & Counterparty Exposure section.

Additive: does not modify page_treasury_perf.py. Use it as a new section on the existing
Performance Analytics page, or as its own tab::

    from bank_exposure.page_bank_exposure import render_bank_exposure_section
    from bank_exposure.build_payload import build_bank_exposure_payload

    payload = build_bank_exposure_payload(fund_balances=..., portfolio_manager=..., as_of=...)
    render_bank_exposure_section(payload)

With payload=None the bundled synthetic sample is shown.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Dict, Optional


from bank_exposure.build_payload import load_sample_payload, validate_payload

BASE_DIR = Path(__file__).resolve().parent
TEMPLATE_PATH = BASE_DIR / "bank_exposure_template.html"
DATA_PLACEHOLDER = "/*__BANK_EXPOSURE_JSON__*/null"


def _json_safe(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {str(k): _json_safe(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_json_safe(v) for v in obj]
    if isinstance(obj, float) and (math.isnan(obj) or math.isinf(obj)):
        return None
    if hasattr(obj, "isoformat") and not isinstance(obj, str):
        return obj.isoformat()
    if hasattr(obj, "item"):  # numpy scalar
        try:
            return obj.item()
        except Exception:
            return str(obj)
    return obj


def build_bank_exposure_html(data: Dict[str, Any], template_path: Path = TEMPLATE_PATH) -> str:
    """Inject a payload into the offline template (placeholder replaced exactly once)."""
    template = Path(template_path).read_text(encoding="utf-8")
    n = template.count(DATA_PLACEHOLDER)
    if n != 1:
        raise ValueError(f"Template must contain {DATA_PLACEHOLDER} exactly once (found {n})")
    payload = json.dumps(_json_safe(data), allow_nan=False).replace("</", "<\\/")
    return template.replace(DATA_PLACEHOLDER, payload)


def render_bank_exposure_section(
    payload: Optional[Dict[str, Any]] = None,
    height: int = 1750,
    show_validation: bool = True,
    show_refresh_button: bool = False,
) -> None:
    """Render the Bank & Counterparty Exposure section inside the current Streamlit page.

    show_refresh_button: adds a "Refresh fund look-through" button that reruns the monthly
    public-fund job (bank_exposure.fund_lookthrough.refresh). Off by default.
    """
    import streamlit as st
    import streamlit.components.v1 as components

    if show_refresh_button:
        if st.button("Refresh fund look-through", key="bank_exposure_refresh"):
            from bank_exposure.fund_lookthrough import refresh
            res = refresh()
            st.success("Fund look-through refreshed: " + "; ".join(
                f"{f.get('short_name')} as of {f.get('holdings_as_of')} [{f.get('status')}]"
                for f in res["funds"].values()))
    data = payload if payload is not None else load_sample_payload()
    if show_validation:
        problems = validate_payload(data)
        if problems:
            st.warning("Bank exposure payload problems:\n\n- " + "\n- ".join(problems))
    components.html(build_bank_exposure_html(data), height=height, scrolling=True)


if __name__ == "__main__":
    import streamlit as st

    st.set_page_config(page_title="Bank & Counterparty Exposure", layout="wide")
    render_bank_exposure_section(show_refresh_button=True)
