"""Command Center homepage for Streamlit (Cash Forecast Manager)."""

from __future__ import annotations

import json
from pathlib import Path

from .shell import (
    COMMAND_CENTER_HTML_PATH,
    apply_theme,
    load_logo_data_uri,
    render_top_nav,
)

_TILE_ROUTE_MAP: dict[str, str] = {
    "command-center": "/",
    "executive-dashboard": "/executive_dashboard_new",
    "project-overview": "/project_overview",
    "run-forecast": "/run_forecast",
    "results": "/results",
    "reconciliation": "/reconciliation",
    "reports": "/reports",
    "week-ahead": "/week_ahead",
    "variance-analysis": "/variance_analysis",
    "forecast-vs-prior": "/forecast_vs_prior",
    "forecast-revisions": "/forecast_revisions",
    "ic-funding": "/ic_funding",
    "performance": "/performance",
    "performance-analytics": "/performance_analytics",
    "trading": "/trading",
    "exposure-compliance": "/exposure_compliance",
}


def build_embedded_home_html(
    html_path: Path | None = None,
    base_path: str = "",
    query_param_mode: bool = False,
) -> str:
    """Prepare the approved command_center.html for seamless embedding under render_top_nav."""
    src = (html_path or COMMAND_CENTER_HTML_PATH).read_text(encoding="utf-8")

    logo_uri = load_logo_data_uri()
    if logo_uri:
        src = src.replace('src="assets/merck_logo.svg"', f'src="{logo_uri}"')

    prefix = base_path.rstrip("/")
    route_map = {}
    for k, v in _TILE_ROUTE_MAP.items():
        slug = v.strip("/") or "command_center"
        if query_param_mode:
            route_map[k] = f"?page={slug}"
        else:
            route_map[k] = f"{prefix}{v}" if prefix else v

    bridge = f"""
<style>
  .topbar, .mobile-drawer {{ display: none !important; }}
  main {{ padding-top: 4px !important; padding-bottom: 24px !important; }}
</style>
<script>
  (function() {{
    const ROUTE_MAP = {json.dumps(route_map)};
    const QP_MODE = {"true" if query_param_mode else "false"};
    const origNav = window.navigateTo;
    window.navigateTo = function(pageId, viewSlug) {{
      let dest = ROUTE_MAP[pageId];
      if (dest && viewSlug) {{
        dest = dest + (QP_MODE || dest.includes("?") ? "&view=" : "?view=") + encodeURIComponent(viewSlug);
      }}
      if (dest && window.parent && window.parent !== window) {{
        // Invoke top-level document Fullscreen API inside the click gesture before navigating
        if (typeof window.parent.__tccNavigate === "function") {{
          window.parent.__tccNavigate(dest, {{ fromCommandCenter: true }});
        }} else {{
          try {{
            const el = window.parent.document.documentElement;
            if (el.requestFullscreen) el.requestFullscreen().catch(() => {{}});
          }} catch (e) {{}}
          window.parent.location.assign(dest);
        }}
        return;
      }}
      if (typeof origNav === "function") origNav(pageId, viewSlug);
    }};
  }})();
</script>
"""
    return src.replace("</body>", bridge + "\n</body>")


def render_home(
    as_of: str = "Dec 29, 2026",
    status: str = "Live · Official",
    base_path: str = "",
    query_param_mode: bool = False,
) -> None:
    """Render the Merck Global Treasury Command Center homepage in Streamlit."""
    import streamlit.components.v1 as components

    apply_theme()
    render_top_nav(
        active_page="command_center",
        as_of=as_of,
        status=status,
        base_path=base_path,
        query_param_mode=query_param_mode,
    )
    embedded = build_embedded_home_html(
        base_path=base_path,
        query_param_mode=query_param_mode,
    )
    components.html(embedded, height=920, scrolling=False)
