"""Drop-in Merck Global Treasury dark shell & navigation for Streamlit.

Supports:
- Streamlit >= 1.36 via st.navigation(pages, position="hidden") + query-param fallback
- Full-screen workspace mode on the top-level app document (document.documentElement)
- Generic deep-link sub-views (?view=<slug>) via subview_tabs()
- Print Ready toggle in every page_header() + automatic @media print light styles
- Operational dark-shell helpers: section(), kpi_strip(), status_table(), deliverable_card()
"""

from __future__ import annotations

import base64
from contextlib import contextmanager
from html import escape
import json
from pathlib import Path
import re
from typing import Any, Iterator, Sequence

SHELL_DIR = Path(__file__).resolve().parent
THEME_CSS_PATH = SHELL_DIR / "theme.css"
COMMAND_CENTER_HTML_PATH = SHELL_DIR / "command_center.html"

TRADING_SUBVIEWS: list[dict[str, str]] = [
    {"slug": "breakeven-analysis", "title": "Breakeven Analysis"},
    {"slug": "breakeven-analysis-enhanced", "title": "Breakeven Analysis (Enhanced)"},
    {"slug": "horizon-analysis", "title": "Horizon Analysis"},
    {"slug": "cp-maturity-ladder", "title": "CP Maturity Ladder"},
    {"slug": "show-the-math", "title": "Show the Math"},
    {"slug": "horizon-show-the-math", "title": "Horizon Show the Math"},
]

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
        "wide": True,
        "items": [
            {
                "id": "trading",
                "url_path": "trading",
                "title": "Trading",
                "desc": "Daily Trading CP ladder, breakeven & horizon analytics, and blotter execution.",
                "sub_views": TRADING_SUBVIEWS,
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


def slugify(label: str) -> str:
    """Convert a human-readable sub-view label to a URL-safe slug."""
    s = re.sub(r"[^a-z0-9]+", "-", label.strip().lower()).strip("-")
    return s or "view"


def _normalize_subview_options(
    options: Sequence[str | tuple[str, str] | dict[str, str]],
) -> list[tuple[str, str]]:
    """Normalize subview options into a list of (slug, title) pairs."""
    out: list[tuple[str, str]] = []
    for opt in options:
        if isinstance(opt, dict):
            title = str(opt.get("title") or opt.get("label") or opt.get("slug") or "")
            slug = str(opt.get("slug") or slugify(title))
            out.append((slug, title))
        elif isinstance(opt, tuple) and len(opt) >= 2:
            out.append((str(opt[0]), str(opt[1])))
        else:
            title = str(opt)
            out.append((slugify(title), title))
    return out


def parse_subview_param(
    options: Sequence[str | tuple[str, str] | dict[str, str]],
    raw_value: Any = None,
) -> str:
    """Validate a ?view= query param value against options; return matched slug or default."""
    norm = _normalize_subview_options(options)
    if not norm:
        raise ValueError("subview_tabs requires at least one option")
    if isinstance(raw_value, (list, tuple)):
        raw_value = raw_value[0] if raw_value else None
    if raw_value is None:
        return norm[0][0]
    candidate = str(raw_value).strip().lower()
    for slug, title in norm:
        if candidate == slug.lower() or candidate == title.lower() or candidate == slugify(title):
            return slug
    return norm[0][0]


def subview_tabs(
    options: Sequence[str | tuple[str, str] | dict[str, str]],
    key: str = "subview",
    param: str = "view",
) -> str:
    """Render dark tab-style navigation driven by ?view=<slug> and return selected slug."""
    import streamlit as st

    norm = _normalize_subview_options(options)
    slug_to_title = {slug: title for slug, title in norm}
    title_to_slug = {title: slug for slug, title in norm}
    titles = [title for _, title in norm]

    qp = getattr(st, "query_params", {})
    raw_qp = qp.get(param) if hasattr(qp, "get") else None
    qp_slug = parse_subview_param(norm, raw_qp)

    # Sync widget state when arriving via a deep link (?view=<slug>)
    last_qp_key = f"__tcc_last_qp_{key}"
    if raw_qp is not None and st.session_state.get(last_qp_key) != qp_slug:
        st.session_state[key] = slug_to_title[qp_slug]
        st.session_state[last_qp_key] = qp_slug

    default_idx = next((i for i, (s, _) in enumerate(norm) if s == qp_slug), 0)

    box = st.container()
    with box:
        st.markdown('<span class="tcc-subtabs-anchor" style="display:none"></span>', unsafe_allow_html=True)
        selected_title = st.radio(
            label="Sub-view",
            options=titles,
            index=default_idx,
            horizontal=True,
            label_visibility="collapsed",
            key=key,
        )

    selected_slug = title_to_slug.get(selected_title, norm[0][0])
    st.session_state[last_qp_key] = selected_slug
    try:
        if hasattr(st, "query_params") and st.query_params.get(param) != selected_slug:
            st.query_params[param] = selected_slug
    except Exception:
        pass
    return selected_slug


def _page_href(
    url_path: str,
    base_path: str = "",
    query_param_mode: bool = False,
    view: str | None = None,
) -> str:
    if query_param_mode:
        base = f"?page={url_path}"
        return f"{base}&view={view}" if view else base
    prefix = base_path.rstrip("/")
    if not url_path or url_path == "command_center":
        base = f"{prefix}/" if prefix else "/"
    else:
        base = f"{prefix}/{url_path.lstrip('/')}"
    return f"{base}?view={view}" if view else base


def load_logo_data_uri(logo_path: str | Path | None = None) -> str | None:
    """Return a data URI if local assets/merck_logo.svg exists, else None."""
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
    as_of: str = "Dec 29, 2026",
    status: str = "Live · Official",
    base_path: str = "",
    query_param_mode: bool = False,
    logo_data_uri: str | None = None,
) -> str:
    """Build pure HTML for the native parent-DOM top mega-menu bar + Full Screen controls."""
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
            sub_views = it.get("sub_views") or []
            sub_html = ""
            if sub_views:
                links = "".join(
                    f'<a class="tcc-sublink" href="{escape(_page_href(it["url_path"], base_path, query_param_mode, view=sv["slug"]))}" target="_self" data-tcc-nav="1">'
                    f'{escape(sv["title"])}</a>'
                    for sv in sub_views
                )
                sub_html = f'<div class="tcc-sublinks">{links}</div>'
            items_html.append(
                f'<a class="tcc-mega-item{cur_cls}" href="{escape(href)}" target="_self" data-tcc-nav="1">'
                f'<div class="tcc-mega-title">{escape(it["title"])}</div>'
                f'<div class="tcc-mega-desc">{escape(it["desc"])}</div>'
                f"</a>{sub_html}"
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
        f'<a class="tcc-brand" href="{escape(home_href)}" target="_self" data-tcc-nav="1">'
        f"{logo_markup}"
        '<span class="tcc-brand-sep"></span>'
        '<span class="tcc-brand-sub">Global Treasury</span>'
        "</a>"
        f'<nav class="tcc-nav" aria-label="Primary navigation">{"".join(groups_html)}</nav>'
        '<div class="tcc-right">'
        '<button class="tcc-fs-resume" id="tcc-fs-resume" type="button" title="Resume full-screen workspace">&#x26F6; Enter full screen</button>'
        '<button class="tcc-fs-btn" id="tcc-fs-toggle" type="button" title="Toggle full-screen workspace (Esc to exit)">&#x26F6; Full Screen</button>'
        '<button class="tcc-cmdk" id="tcc-cmdk-trigger" type="button">'
        '<span>Jump to</span><span class="tcc-kbd">Ctrl K</span>'
        "</button>"
        f'<span class="tcc-asof">{escape(as_of)}</span>'
        f'<span class="tcc-status"><span class="tcc-status-dot"></span>{escape(status)}</span>'
        "</div>"
        "</div>"
        "</div>"
    )


def _render_shell_runtime(
    active_page: str = "command_center",
    base_path: str = "",
    query_param_mode: bool = False,
) -> None:
    """Mount a 0px helper in the parent DOM for Ctrl+K palette, Full-Screen workspace mode, and Print Ready toggle."""
    import streamlit.components.v1 as components

    pages_payload: list[dict[str, str]] = []
    for p in ALL_PAGES:
        pages_payload.append(
            {
                "id": p["id"],
                "title": p["title"],
                "desc": p["desc"],
                "group": p["group_label"],
                "href": _page_href(p["url_path"], base_path, query_param_mode),
            }
        )
        for sv in p.get("sub_views") or []:
            pages_payload.append(
                {
                    "id": f"{p['id']}__{sv['slug']}",
                    "title": f"{p['title']} · {sv['title']}",
                    "desc": f"Direct deep link to {sv['title']} inside {p['title']}.",
                    "group": p["group_label"],
                    "href": _page_href(p["url_path"], base_path, query_param_mode, view=sv["slug"]),
                }
            )

    pages_json = json.dumps(pages_payload).replace("</", "<\\/")
    is_home_js = "true" if active_page == "command_center" else "false"

    script = f"""<script>
(function() {{
  try {{
    const pDoc = window.parent.document;
    const pWin = window.parent;
    const PAGES = {pages_json};
    const IS_HOME = {is_home_js};
    const FS_KEY = "cc_fullscreen";

    function isNativeFs() {{
      return Boolean(pDoc.fullscreenElement || pDoc.webkitFullscreenElement);
    }}
    function isFallbackFs() {{
      return pDoc.documentElement.classList.contains("tcc-fs-fallback");
    }}
    function isAnyFs() {{
      return isNativeFs() || isFallbackFs();
    }}

    function syncFsUI() {{
      const btn = pDoc.getElementById("tcc-fs-toggle");
      const resume = pDoc.getElementById("tcc-fs-resume");
      const active = isAnyFs();
      const pref = pWin.localStorage && pWin.localStorage.getItem(FS_KEY) === "1";
      if (btn) {{
        btn.classList.toggle("active", active);
        btn.innerHTML = active
          ? '&#x2715; Exit Full Screen <span class="tcc-fs-esc">Esc</span>'
          : '&#x26F6; Full Screen';
      }}
      if (resume) {{
        resume.classList.toggle("visible", pref && !active);
      }}
    }}

    function requestTopFullscreen() {{
      try {{ pWin.localStorage && pWin.localStorage.setItem(FS_KEY, "1"); }} catch (e) {{}}
      if (isNativeFs()) {{ syncFsUI(); return Promise.resolve(true); }}
      const el = pDoc.documentElement;
      const fn = el.requestFullscreen || el.webkitRequestFullscreen;
      if (typeof fn === "function") {{
        try {{
          const res = fn.call(el);
          if (res && typeof res.then === "function") {{
            return res.then(() => {{ syncFsUI(); return true; }}).catch(() => {{
              el.classList.add("tcc-fs-fallback");
              syncFsUI();
              return false;
            }});
          }}
          syncFsUI();
          return Promise.resolve(true);
        }} catch (e) {{
          el.classList.add("tcc-fs-fallback");
          syncFsUI();
          return Promise.resolve(false);
        }}
      }}
      el.classList.add("tcc-fs-fallback");
      syncFsUI();
      return Promise.resolve(false);
    }}

    function exitTopFullscreen() {{
      try {{ pWin.localStorage && pWin.localStorage.setItem(FS_KEY, "0"); }} catch (e) {{}}
      pDoc.documentElement.classList.remove("tcc-fs-fallback");
      const fn = pDoc.exitFullscreen || pDoc.webkitExitFullscreen;
      if (isNativeFs() && typeof fn === "function") {{
        try {{ fn.call(pDoc); }} catch (e) {{}}
      }}
      syncFsUI();
    }}

    function navigateClientOrAssign(href, opts) {{
      const wantFs = Boolean((opts && opts.fromCommandCenter) || (pWin.localStorage && pWin.localStorage.getItem(FS_KEY) === "1"));
      const isGoingHome = href === "/" || href.endsWith("?page=command_center");
      if (wantFs && !isGoingHome) {{
        requestTopFullscreen();
      }}
      // Try client-side history navigation first so browser Fullscreen API stays active
      try {{
        const target = new URL(href, pWin.location.origin);
        if (target.origin === pWin.location.origin) {{
          pWin.history.pushState({{}}, "", target.pathname + target.search + target.hash);
          pWin.dispatchEvent(new PopStateEvent("popstate"));
          // Fallback safety: if Streamlit router did not pick up the path change within 450ms, do full navigation
          setTimeout(() => {{
            const cur = pWin.location.pathname + pWin.location.search;
            if (cur !== target.pathname + target.search) {{
              pWin.location.assign(href);
            }}
          }}, 450);
          return;
        }}
      }} catch (e) {{}}
      pWin.location.assign(href);
    }}

    pWin.__tccNavigate = navigateClientOrAssign;
    pWin.__tccRequestFs = requestTopFullscreen;

    // Print Ready sticky bar (created once in parent body)
    let printBar = pDoc.getElementById("tcc-print-bar");
    if (!printBar) {{
      printBar = pDoc.createElement("div");
      printBar.id = "tcc-print-bar";
      printBar.innerHTML =
        '<span><strong>MERCK · Global Treasury</strong> — Print Ready Light View</span>' +
        '<div class="tcc-print-bar-actions">' +
        '  <button class="tcc-print-bar-btn primary" id="tcc-do-print" type="button">Print / Save as PDF</button>' +
        '  <button class="tcc-print-bar-btn" id="tcc-print-exit" type="button">Back to Dark</button>' +
        '</div>';
      pDoc.body.insertBefore(printBar, pDoc.body.firstChild);
    }}

    // Command Palette overlay
    let overlay = pDoc.getElementById("tcc-palette-overlay");
    if (!overlay) {{
      overlay = pDoc.createElement("div");
      overlay.id = "tcc-palette-overlay";
      overlay.innerHTML =
        '<div class="tcc-pal-box">' +
        '  <div class="tcc-pal-row">' +
        '    <input id="tcc-pal-input" type="text" placeholder="Search workspaces, sub-views, forecasts, analytics, risk..." autocomplete="off" />' +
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
        '<a class="tcc-pal-item ' + (i === sel ? 'selected' : '') + '" href="' + p.href + '" target="_self" data-tcc-nav="1" data-idx="' + i + '">' +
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
    function closePal() {{ overlay.classList.remove("open"); }}

    overlay.onclick = (e) => {{ if (e.target === overlay) closePal(); }};
    input.oninput = () => {{ sel = 0; renderList(); }};

    if (!pWin.__tccRuntimeBound) {{
      pWin.__tccRuntimeBound = true;
      pDoc.addEventListener("fullscreenchange", syncFsUI);
      pDoc.addEventListener("webkitfullscreenchange", syncFsUI);

      pDoc.addEventListener("click", (e) => {{
        const target = e.target && e.target.closest ? e.target : null;
        if (!target) return;
        if (target.closest("#tcc-cmdk-trigger")) {{
          e.preventDefault();
          openPal();
          return;
        }}
        if (target.closest("#tcc-fs-toggle")) {{
          e.preventDefault();
          isAnyFs() ? exitTopFullscreen() : requestTopFullscreen();
          return;
        }}
        if (target.closest("#tcc-fs-resume")) {{
          e.preventDefault();
          requestTopFullscreen();
          return;
        }}
        if (target.closest("#tcc-print-toggle")) {{
          e.preventDefault();
          pDoc.documentElement.classList.add("tcc-print-mode");
          return;
        }}
        if (target.closest("#tcc-print-exit")) {{
          e.preventDefault();
          pDoc.documentElement.classList.remove("tcc-print-mode");
          return;
        }}
        if (target.closest("#tcc-do-print")) {{
          e.preventDefault();
          pWin.print();
          return;
        }}
        const navLink = target.closest('a[data-tcc-nav="1"]');
        if (navLink && navLink.getAttribute("href")) {{
          e.preventDefault();
          closePal();
          navigateClientOrAssign(navLink.getAttribute("href"), {{ fromCommandCenter: IS_HOME }});
        }}
      }});

      pWin.addEventListener("keydown", (e) => {{
        if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {{
          e.preventDefault();
          overlay.classList.contains("open") ? closePal() : openPal();
          return;
        }}
        if (e.key === "Escape" && isFallbackFs()) {{
          exitTopFullscreen();
        }}
        if (!overlay.classList.contains("open")) return;
        if (e.key === "Escape") {{ e.preventDefault(); closePal(); }}
        else if (e.key === "ArrowDown") {{ e.preventDefault(); sel = (sel + 1) % Math.max(1, filtered.length); renderList(); }}
        else if (e.key === "ArrowUp") {{ e.preventDefault(); sel = (sel - 1 + Math.max(1, filtered.length)) % Math.max(1, filtered.length); renderList(); }}
        else if (e.key === "Enter" && filtered[sel]) {{
          e.preventDefault();
          closePal();
          navigateClientOrAssign(filtered[sel].href, {{ fromCommandCenter: IS_HOME }});
        }}
      }});
    }}

    syncFsUI();
  }} catch (err) {{}}
}})();
</script>"""
    components.html(script, height=0)


def render_top_nav(
    active_page: str = "command_center",
    as_of: str = "Dec 29, 2026",
    status: str = "Live · Official",
    base_path: str = "",
    query_param_mode: bool = False,
) -> None:
    """Render the frosted top mega-menu bar + Full Screen mode + Ctrl/Cmd+K palette."""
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
    _render_shell_runtime(
        active_page=active_page,
        base_path=base_path,
        query_param_mode=query_param_mode,
    )


def build_page_header_html(
    title: str,
    breadcrumbs: Sequence[str] = ("Command Center",),
    subtitle: str = "",
    home_href: str = "/",
    chips: Sequence[str] = (),
) -> str:
    """Build pure HTML for the dark inner-page header band (includes Print Ready button)."""
    crumbs: list[str] = [f'<a href="{escape(home_href)}" target="_self" data-tcc-nav="1">Command Center</a>']
    for item in breadcrumbs:
        if item == "Command Center":
            continue
        crumbs.append(f"<span>/</span><span>{escape(item)}</span>")
    crumbs.append(f'<span>/</span><span style="color:#F4F8FB;">{escape(title)}</span>')

    sub_html = f'<p class="tcc-page-sub">{escape(subtitle)}</p>' if subtitle else ""
    chips_html = ""
    if chips:
        chip_els = "".join(
            f'<span class="tcc-chip{"" if idx == 0 else " neutral"}">{escape(c)}</span>'
            for idx, c in enumerate(chips)
            if c
        )
        chips_html = f'<div class="tcc-header-chips">{chip_els}</div>'

    printer_svg = (
        '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
        'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
        '<polyline points="6 9 6 2 18 2 18 9"/>'
        '<path d="M6 18H4a2 2 0 0 1-2-2v-5a2 2 0 0 1 2-2h16a2 2 0 0 1 2 2v5a2 2 0 0 1-2 2h-2"/>'
        '<rect x="6" y="14" width="12" height="8"/></svg>'
    )

    return (
        '<div class="tcc-page-header">'
        "<div>"
        f'<div class="tcc-crumb">{"".join(crumbs)}</div>'
        f'<h2 class="tcc-page-title">{escape(title)}</h2>'
        f"{sub_html}"
        f"{chips_html}"
        "</div>"
        '<div class="tcc-header-actions">'
        f'<button class="tcc-print-btn" id="tcc-print-toggle" type="button" title="Switch to light print view">{printer_svg}<span>Print Ready</span></button>'
        f'<a class="tcc-home-link" href="{escape(home_href)}" target="_self" data-tcc-nav="1">&#8592; Command Center</a>'
        "</div>"
        "</div>"
    )


def page_header(
    title: str,
    breadcrumbs: Sequence[str] = ("Command Center",),
    subtitle: str = "",
    home_href: str = "/",
    chips: Sequence[str] = (),
) -> None:
    """Render the dark inner-page header band with automatic Print Ready button."""
    import streamlit as st

    st.markdown(
        build_page_header_html(
            title=title,
            breadcrumbs=breadcrumbs,
            subtitle=subtitle,
            home_href=home_href,
            chips=chips,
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


# ── Operational Page Helpers (for light/form-heavy pages like Run Forecast) ──

def build_section_html(title: str, badge: str = "") -> str:
    """Build HTML for a dark Merck-teal hairline section header."""
    badge_html = f'<span class="tcc-section-badge">{escape(badge)}</span>' if badge else ""
    return (
        '<div class="tcc-section-hdr">'
        f'<h3 class="tcc-section-title">{escape(title)}</h3>'
        f"{badge_html}"
        "</div>"
    )


def section(title: str, badge: str = "") -> None:
    """Render a dark Merck-teal hairline section header."""
    import streamlit as st

    st.markdown(build_section_html(title, badge=badge), unsafe_allow_html=True)


def build_kpi_strip_html(
    items: Sequence[tuple[str, str]],
    pill: str = "",
) -> str:
    """Build HTML for a dark horizontal KPI/context strip with optional readiness pill."""
    cells = "".join(
        '<div class="tcc-kpi-item">'
        f'<span class="tcc-kpi-label">{escape(str(label))}</span>'
        f'<span class="tcc-kpi-value">{escape(str(val))}</span>'
        "</div>"
        for label, val in items
    )
    pill_html = (
        f'<span class="tcc-ready-pill"><span class="tcc-ready-dot"></span>{escape(pill)}</span>'
        if pill
        else ""
    )
    return f'<div class="tcc-kpi-strip"><div class="tcc-kpi-items">{cells}</div>{pill_html}</div>'


def kpi_strip(items: Sequence[tuple[str, str]], pill: str = "") -> None:
    """Render a dark KPI/context strip replacing white summary cards."""
    import streamlit as st

    st.markdown(build_kpi_strip_html(items, pill=pill), unsafe_allow_html=True)


def build_status_table_html(
    rows: Sequence[dict[str, str]],
    headers: Sequence[str] = ("Step", "Status", "Detail"),
) -> str:
    """Build HTML for a dark operational step-status table."""
    th = "".join(f"<th>{escape(h)}</th>" for h in headers)
    trs: list[str] = []
    for r in rows:
        step = escape(str(r.get("step", "")))
        status = str(r.get("status", "Complete"))
        detail = escape(str(r.get("detail", "")))
        cls = " warn" if status.lower() in ("pending", "warning", "running") else ""
        trs.append(
            "<tr>"
            f"<td><strong>{step}</strong></td>"
            f'<td><span class="tcc-st-badge{cls}">{escape(status)}</span></td>'
            f"<td>{detail}</td>"
            "</tr>"
        )
    return f'<table class="tcc-status-table"><thead><tr>{th}</tr></thead><tbody>{"".join(trs)}</tbody></table>'


def status_table(
    rows: Sequence[dict[str, str]],
    headers: Sequence[str] = ("Step", "Status", "Detail"),
) -> None:
    """Render a dark operational step-status table."""
    import streamlit as st

    st.markdown(build_status_table_html(rows, headers=headers), unsafe_allow_html=True)


def build_deliverable_card_html(
    title: str,
    meta: str = "",
    badge: str = "Deliverable",
) -> str:
    """Build HTML for a dark deliverable card (pair with st.download_button underneath)."""
    return (
        '<div class="tcc-deliv-card">'
        f'<div class="tcc-deliv-badge">{escape(badge)}</div>'
        f'<div class="tcc-deliv-title">{escape(title)}</div>'
        f'<div class="tcc-deliv-meta">{escape(meta)}</div>'
        "</div>"
    )


def deliverable_card(title: str, meta: str = "", badge: str = "Deliverable") -> None:
    """Render a dark deliverable card."""
    import streamlit as st

    st.markdown(build_deliverable_card_html(title, meta=meta, badge=badge), unsafe_allow_html=True)


def build_navigation(page_callables: dict[str, Any]) -> Any:
    """Register pages with st.navigation(..., position="hidden") on Streamlit >= 1.36."""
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
