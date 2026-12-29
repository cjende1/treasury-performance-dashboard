"""Drop-in Merck Global Treasury dark shell & navigation for Streamlit.

Supports Streamlit >= 1.36 via st.navigation(pages, position="hidden") and
includes a documented query-param / st.page_link fallback for older versions.
"""

from __future__ import annotations

import base64
from contextlib import contextmanager
from html import escape
import json
from pathlib import Path
from typing import Any, Iterator, Sequence

SHELL_DIR = Path(__file__).resolve().parent
THEME_CSS_PATH = SHELL_DIR / "theme.css"
COMMAND_CENTER_HTML_PATH = SHELL_DIR / "command_center.html"

# Complete navigation model mirroring Cash_Forecast_Manager (17 pages, 6 groups)
NAV_GROUPS: list[dict[str, Any]] = [
    {
        "id": "overview",
        "label": "Overview",
        "wide": False,
        "items": [
            {
                "id": "command_center",
                "url_path": "command_center",
                "title": "Command Center",
                "desc": "Global Treasury front door and workspace directory.",
                "is_home": True,
            },
            {
                "id": "executive_dashboard",
                "url_path": "executive_dashboard",
                "title": "Executive Dashboard",
                "desc": "Executive liquidity summary and portfolio overview.",
            },
            {
                "id": "executive_dashboard_new",
                "url_path": "executive_dashboard_new",
                "title": "Executive Dashboard (New)",
                "desc": "Consolidated daily liquidity, compliance limits, maturity ladder, and market strip.",
            },
            {
                "id": "project_overview",
                "url_path": "project_overview",
                "title": "Project Overview",
                "desc": "Architecture notes, data lineage, and governance documentation.",
            },
        ],
    },
    {
        "id": "forecast",
        "label": "Forecast",
        "wide": True,
        "items": [
            {
                "id": "run_forecast",
                "url_path": "run_forecast",
                "title": "Run Forecast",
                "desc": "Load source workbook snapshots and execute monthly cash forecast cycles.",
            },
            {
                "id": "results",
                "url_path": "results",
                "title": "Results",
                "desc": "Interactive dark-mode monthly cash flow forecast and two-stage waterfall.",
            },
            {
                "id": "reconciliation",
                "url_path": "reconciliation",
                "title": "Reconciliation",
                "desc": "Tie-out checks across Onshore, Offshore (4ZTI), and Consolidated books.",
            },
            {
                "id": "reports",
                "url_path": "reports",
                "title": "Reports",
                "desc": "Print-ready executive packages and board-formatted PDF exports.",
            },
            {
                "id": "week_ahead",
                "url_path": "week_ahead",
                "title": "The Week Ahead",
                "desc": "Rolling past-week actuals and upcoming five-day operational cash flows.",
            },
        ],
    },
    {
        "id": "analytics",
        "label": "Analytics",
        "wide": True,
        "items": [
            {
                "id": "variance_analysis",
                "url_path": "variance_analysis",
                "title": "Variance Analysis",
                "desc": "Driver decomposition across actuals, forecast, and budget baselines.",
            },
            {
                "id": "forecast_vs_prior",
                "url_path": "forecast_vs_prior",
                "title": "Forecast vs Prior",
                "desc": "Cycle-over-cycle movement with closed-month restatement isolation.",
            },
            {
                "id": "forecast_revisions",
                "url_path": "forecast_revisions",
                "title": "Forecast Revisions",
                "desc": "Audit trail of line-item updates and version comparisons.",
            },
            {
                "id": "ic_funding",
                "url_path": "ic_funding",
                "title": "I/C Funding",
                "desc": "Intercompany funding flows between Onshore and Offshore (4ZTI) pools.",
            },
        ],
    },
    {
        "id": "performance",
        "label": "Performance",
        "wide": False,
        "items": [
            {
                "id": "performance",
                "url_path": "performance",
                "title": "Performance",
                "desc": "Clearwater tie-out and official accounting yield reconciliation.",
            },
            {
                "id": "performance_analytics",
                "url_path": "performance_analytics",
                "title": "Performance Analytics",
                "desc": "Portfolio yield attribution, benchmark spreads, and income vs budget.",
            },
        ],
    },
    {
        "id": "trading",
        "label": "Trading",
        "wide": False,
        "items": [
            {
                "id": "trading",
                "url_path": "trading",
                "title": "Trading",
                "desc": "Commercial paper ladder, daily blotter sync, and execution analytics.",
            },
        ],
    },
    {
        "id": "risk",
        "label": "Risk",
        "wide": False,
        "items": [
            {
                "id": "exposure_compliance",
                "url_path": "exposure_compliance",
                "title": "Exposure + Compliance",
                "desc": "Unsecured bank exposure, LVNAV look-through, Tier 1/Tier 2 policy limits.",
            },
        ],
    },
]

ALL_PAGES: list[dict[str, Any]] = [
    {**item, "group_id": group["id"], "group_label": group["label"]}
    for group in NAV_GROUPS
    for item in group["items"]
]


def _page_href(url_path: str, base_path: str = "", query_param_mode: bool = False) -> str:
    if query_param_mode:
        return f"?page={url_path}"
    prefix = base_path.rstrip("/")
    if not url_path or url_path == "command_center":
        return f"{prefix}/" if prefix else "/"
    return f"{prefix}/{url_path.lstrip('/')}"


def load_logo_data_uri(logo_path: str | Path | None = None) -> str | None:
    """Return a data URI if local assets/merck_logo.svg exists, else None.

    The official logo is never committed to the repository; placing it locally
    on the work computer enables automatic display in both the top bar and hero.
    """
    candidates: list[Path] = []
    if logo_path is not None:
        candidates.append(Path(logo_path))
    candidates.extend(
        [
            Path.cwd() / "assets" / "merck_logo.svg",
            SHELL_DIR.parent / "assets" / "merck_logo.svg",
        ]
    )
    for path in candidates:
        if path.is_file():
            raw = path.read_bytes()
            encoded = base64.b64encode(raw).decode("ascii")
            return f"data:image/svg+xml;base64,{encoded}"
    return None


def get_theme_css() -> str:
    """Read the approved shell stylesheet from app_shell/theme.css."""
    return THEME_CSS_PATH.read_text(encoding="utf-8")


def apply_theme() -> None:
    """Inject the dark Merck shell CSS and hide default Streamlit chrome."""
    import streamlit as st

    css = get_theme_css()
    st.markdown(f"<style>{css}</style>", unsafe_allow_html=True)


def build_top_nav_html(
    active_page: str = "command_center",
    as_of: str = "Dec 28, 2026",
    status: str = "Live · Official",
    base_path: str = "",
    query_param_mode: bool = False,
    logo_data_uri: str | None = None,
) -> str:
    """Build pure HTML for the native parent-DOM top mega-menu bar."""
    home_href = _page_href("command_center", base_path, query_param_mode)
    if logo_data_uri:
        logo_markup = f'<img class="tcc-logo-img" src="{logo_data_uri}" alt="Merck" />'
    else:
        logo_markup = '<span class="tcc-logo-pip"></span><span class="tcc-brand-mark">MERCK</span>'

    groups_html: list[str] = []
    for group in NAV_GROUPS:
        is_group_active = any(
            it["id"] == active_page or it["url_path"] == active_page
            for it in group["items"]
        )
        active_cls = " active" if is_group_active else ""
        wide_cls = " wide" if group.get("wide") else ""
        items_html: list[str] = []
        for it in group["items"]:
            href = _page_href(it["url_path"], base_path, query_param_mode)
            cur_cls = " current" if (it["id"] == active_page or it["url_path"] == active_page) else ""
            items_html.append(
                f'<a class="tcc-mega-item{cur_cls}" href="{escape(href)}" target="_self">'
                f'<div class="tcc-mega-title">{escape(it["title"])}</div>'
                f'<div class="tcc-mega-desc">{escape(it["desc"])}</div>'
                f"</a>"
            )
        groups_html.append(
            f'<div class="tcc-nav-group" data-group="{escape(group["id"])}">'
            f'<button class="tcc-nav-trigger{active_cls}" type="button">{escape(group["label"])} &#9662;</button>'
            f'<div class="tcc-mega{wide_cls}">'
            f'<div class="tcc-mega-eyebrow">{escape(group["label"])}</div>'
            f'{"".join(items_html)}'
            f"</div></div>"
        )

    return (
        '<div class="tcc-topbar-wrap">'
        '<div class="tcc-topbar-inner">'
        f'<a class="tcc-brand" href="{escape(home_href)}" target="_self">'
        f"{logo_markup}"
        '<span class="tcc-brand-sep"></span>'
        '<span class="tcc-brand-sub">Global Treasury</span>'
        "</a>"
        f'<nav class="tcc-nav" aria-label="Primary navigation">{"".join(groups_html)}</nav>'
        '<div class="tcc-right">'
        '<button class="tcc-cmdk" id="tcc-cmdk-trigger" type="button">'
        '<span>Jump to</span><span class="tcc-kbd">Ctrl K</span>'
        "</button>"
        f'<span class="tcc-asof">{escape(as_of)}</span>'
        f'<span class="tcc-status"><span class="tcc-status-dot"></span>{escape(status)}</span>'
        "</div>"
        "</div>"
        "</div>"
    )


def _render_palette_binder(base_path: str = "", query_param_mode: bool = False) -> None:
    """Mount a 0px helper that binds Ctrl/Cmd+K & search modal in the parent DOM."""
    import streamlit.components.v1 as components

    pages_payload = [
        {
            "id": p["id"],
            "title": p["title"],
            "desc": p["desc"],
            "group": p["group_label"],
            "href": _page_href(p["url_path"], base_path, query_param_mode),
        }
        for p in ALL_PAGES
    ]
    pages_json = json.dumps(pages_payload).replace("</", "<\\/")

    script = f"""<script>
(function() {{
  try {{
    const pDoc = window.parent.document;
    const pWin = window.parent;
    const PAGES = {pages_json};

    let overlay = pDoc.getElementById("tcc-palette-overlay");
    if (!overlay) {{
      overlay = pDoc.createElement("div");
      overlay.id = "tcc-palette-overlay";
      overlay.innerHTML =
        '<div class="tcc-pal-box">' +
        '  <div class="tcc-pal-row">' +
        '    <input id="tcc-pal-input" type="text" placeholder="Search workspaces, forecasts, analytics, risk..." autocomplete="off" />' +
        '    <span class="tcc-kbd">Esc</span>' +
        '  </div>' +
        '  <div id="tcc-pal-list"></div>' +
        '  <div class="tcc-pal-foot"><span>MERCK · Global Treasury</span><span>↑↓ Navigate · ↵ Open · Esc Close</span></div>' +
        '</div>';
      pDoc.body.appendChild(overlay);
    }}

    const input = pDoc.getElementById("tcc-pal-input");
    const list = pDoc.getElementById("tcc-pal-list");
    let sel = 0;
    let filtered = PAGES.slice();

    function renderList() {{
      const q = (input.value || "").trim().toLowerCase();
      filtered = PAGES.filter(p =>
        !q || p.title.toLowerCase().includes(q) || p.group.toLowerCase().includes(q) || p.desc.toLowerCase().includes(q)
      );
      if (sel >= filtered.length) sel = 0;
      if (!filtered.length) {{
        list.innerHTML = '<div style="padding:18px;text-align:center;color:#768AA3;font-size:13px;">No matching workspaces.</div>';
        return;
      }}
      list.innerHTML = filtered.map((p, i) =>
        '<a class="tcc-pal-item ' + (i === sel ? 'selected' : '') + '" href="' + p.href + '" target="_self" data-idx="' + i + '">' +
        '  <div><div class="tcc-pal-name">' + p.title + '</div><div class="tcc-pal-desc">' + p.desc + '</div></div>' +
        '  <span class="tcc-pal-pill">' + p.group + '</span>' +
        '</a>'
      ).join("");
    }}

    function openPal() {{
      overlay.classList.add("open");
      input.value = "";
      sel = 0;
      renderList();
      setTimeout(() => input.focus(), 20);
    }}

    function closePal() {{
      overlay.classList.remove("open");
    }}

    overlay.onclick = (e) => {{ if (e.target === overlay) closePal(); }};
    input.oninput = () => {{ sel = 0; renderList(); }};

    if (!pWin.__tccClickBound) {{
      pWin.__tccClickBound = true;
      pDoc.addEventListener("click", (e) => {{
        if (e.target && e.target.closest && e.target.closest("#tcc-cmdk-trigger")) {{
          e.preventDefault();
          openPal();
        }}
      }});
    }}

    if (!pWin.__tccKeyBound) {{
      pWin.__tccKeyBound = true;
      pWin.addEventListener("keydown", (e) => {{
        if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {{
          e.preventDefault();
          overlay.classList.contains("open") ? closePal() : openPal();
          return;
        }}
        if (!overlay.classList.contains("open")) return;
        if (e.key === "Escape") {{ e.preventDefault(); closePal(); }}
        else if (e.key === "ArrowDown") {{ e.preventDefault(); sel = (sel + 1) % Math.max(1, filtered.length); renderList(); }}
        else if (e.key === "ArrowUp") {{ e.preventDefault(); sel = (sel - 1 + Math.max(1, filtered.length)) % Math.max(1, filtered.length); renderList(); }}
        else if (e.key === "Enter" && filtered[sel]) {{ e.preventDefault(); closePal(); pWin.location.assign(filtered[sel].href); }}
      }});
    }}
  }} catch (err) {{}}
}})();
</script>"""
    components.html(script, height=0)


def render_top_nav(
    active_page: str = "command_center",
    as_of: str = "Dec 28, 2026",
    status: str = "Live · Official",
    base_path: str = "",
    query_param_mode: bool = False,
) -> None:
    """Render the frosted top mega-menu bar + Ctrl/Cmd+K command palette."""
    import streamlit as st

    logo_uri = load_logo_data_uri()
    html = build_top_nav_html(
        active_page=active_page,
        as_of=as_of,
        status=status,
        base_path=base_path,
        query_param_mode=query_param_mode,
        logo_data_uri=logo_uri,
    )
    st.markdown(html, unsafe_allow_html=True)
    _render_palette_binder(base_path=base_path, query_param_mode=query_param_mode)


def build_page_header_html(
    title: str,
    breadcrumbs: Sequence[str] = ("Command Center",),
    subtitle: str = "",
    home_href: str = "/",
) -> str:
    """Build pure HTML for the dark inner-page header band."""
    crumbs: list[str] = [f'<a href="{escape(home_href)}" target="_self">Command Center</a>']
    for item in breadcrumbs:
        if item == "Command Center":
            continue
        crumbs.append(f"<span>/</span><span>{escape(item)}</span>")
    crumbs.append(f'<span>/</span><span style="color:#F4F8FB;">{escape(title)}</span>')

    sub_html = f'<p class="tcc-page-sub">{escape(subtitle)}</p>' if subtitle else ""
    return (
        '<div class="tcc-page-header">'
        "<div>"
        f'<div class="tcc-crumb">{"".join(crumbs)}</div>'
        f'<h2 class="tcc-page-title">{escape(title)}</h2>'
        f"{sub_html}"
        "</div>"
        f'<a class="tcc-home-link" href="{escape(home_href)}" target="_self">&#8592; Command Center</a>'
        "</div>"
    )


def page_header(
    title: str,
    breadcrumbs: Sequence[str] = ("Command Center",),
    subtitle: str = "",
    home_href: str = "/",
) -> None:
    """Render the dark inner-page header band matching the approved dashboards."""
    import streamlit as st

    st.markdown(
        build_page_header_html(
            title=title,
            breadcrumbs=breadcrumbs,
            subtitle=subtitle,
            home_href=home_href,
        ),
        unsafe_allow_html=True,
    )


@contextmanager
def toolbar() -> Iterator[Any]:
    """Context manager returning a dark-styled container for page selectors/buttons."""
    import streamlit as st

    box = st.container(border=True)
    with box:
        st.markdown('<span class="tcc-toolbar-anchor" style="display:none"></span>', unsafe_allow_html=True)
        yield box


def build_data_sources_pill_html(
    lines: Sequence[str],
    label: str = "Data Sources & Status",
) -> str:
    """Build HTML for the collapsible dark data-sources/status pill."""
    rows = "<br/>".join(escape(line) for line in lines if line)
    count = len([line for line in lines if line])
    return (
        '<details class="tcc-ds-pill">'
        f'<summary><span>&#9679; {escape(label)} ({count})</span><span>&#9662;</span></summary>'
        f'<div class="tcc-ds-body">{rows}</div>'
        "</details>"
    )


def data_sources_pill(lines: Sequence[str], label: str = "Data Sources & Status") -> None:
    """Render a collapsible dark status pill replacing gray debug/status text."""
    import streamlit as st

    st.markdown(build_data_sources_pill_html(lines, label=label), unsafe_allow_html=True)


def build_navigation(page_callables: dict[str, Any]) -> Any:
    """Register pages with st.navigation(..., position="hidden") on Streamlit >= 1.36.

    page_callables maps page id (from ALL_PAGES) to a callable or script path.
    Returns the selected st.Page object (call .run()) on >= 1.36, or falls back
    to query-param dispatch on older Streamlit versions.
    """
    import streamlit as st

    if hasattr(st, "navigation") and hasattr(st, "Page"):
        pages = []
        for spec in ALL_PAGES:
            target = page_callables.get(spec["id"])
            if target is None:
                continue
            pages.append(
                st.Page(
                    target,
                    title=spec["title"],
                    url_path="" if spec.get("is_home") else spec["url_path"],
                    default=bool(spec.get("is_home")),
                )
            )
        return st.navigation(pages, position="hidden")

    # Fallback for Streamlit < 1.36 using st.query_params
    qp = getattr(st, "query_params", {})
    req = qp.get("page", "command_center") if hasattr(qp, "get") else "command_center"
    if isinstance(req, list):
        req = req[0] if req else "command_center"
    fn = page_callables.get(req) or page_callables.get("command_center")

    class _FallbackPage:
        def run(self) -> None:
            if callable(fn):
                fn()

    return _FallbackPage()
