"""Runnable Streamlit demo for the Merck Global Treasury Command Center shell.

Run locally:
    streamlit run app_shell/demo_app.py --server.headless true
"""

from __future__ import annotations

import datetime as dt
import sys
from pathlib import Path
from typing import Callable

_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

import streamlit as st

from app_shell.home import render_home
from app_shell.shell import (
    ALL_PAGES,
    apply_theme,
    build_navigation,
    data_sources_pill,
    page_header,
    render_top_nav,
    toolbar,
)

st.set_page_config(
    page_title="MERCK · Global Treasury — Command Center",
    layout="wide",
    initial_sidebar_state="collapsed",
)


def _render_dashboard_placeholder(template_name: str, route_label: str) -> None:
    st.markdown(
        f"""
        <div class="tcc-dashboard-mount">
          <span class="tcc-mount-badge">SHA-256 Verified · Dark Shell Active · Zero White Header Strip</span>
          <h3 class="tcc-mount-title">Approved dashboard renders here unchanged</h3>
          <p class="tcc-mount-copy">
            Template <code>{template_name}</code> mounts verbatim below the dark header band and toolbar
            with zero visual, CSS, or chart edits. Synthetic demo route: <code>{route_label}</code>.
          </p>
        </div>
        """,
        unsafe_allow_html=True,
    )


def page_command_center() -> None:
    render_home(as_of="Dec 28, 2026", status="Live · Official")


def page_performance_analytics() -> None:
    apply_theme()
    render_top_nav("performance_analytics")
    page_header(
        title="Performance Analytics",
        breadcrumbs=("Command Center", "Performance"),
        subtitle="Portfolio yield attribution, benchmark spreads, and income vs budget.",
    )
    with toolbar():
        c1, c2, c3, c4 = st.columns([1.2, 1.1, 1.3, 0.8])
        with c1:
            st.date_input("As-of date", value=dt.date(2026, 12, 28), key="pa_asof")
        with c2:
            st.selectbox("Period", ["MTD", "QTD", "YTD", "Trailing 12M"], index=2, key="pa_period")
        with c3:
            st.selectbox("Portfolio", ["Consolidated", "Onshore", "Offshore (4ZTI)"], index=0, key="pa_port")
        with c4:
            st.markdown("<div style='height:26px'></div>", unsafe_allow_html=True)
            st.button("Refresh", type="primary", use_container_width=True, key="pa_refresh")

    data_sources_pill(
        [
            "Payload mode: Synthetic demo (no real Merck data)",
            "Template: perf_dashboard_template.html (SHA-256 verified)",
            "Clearwater Performance page remains untouched on /performance",
        ]
    )
    _render_dashboard_placeholder("perf_dashboard_template.html", "/performance_analytics")


def page_executive_dashboard_new() -> None:
    apply_theme()
    render_top_nav("executive_dashboard_new")
    page_header(
        title="Executive Dashboard (New)",
        breadcrumbs=("Command Center", "Overview"),
        subtitle="Consolidated daily liquidity, compliance limits, maturity ladder, and market strip.",
    )
    with toolbar():
        c1, c2, c3 = st.columns([1.4, 1.4, 2.2])
        with c1:
            st.markdown("<div style='height:26px'></div>", unsafe_allow_html=True)
            st.button("Copy latest blotter", type="primary", use_container_width=True, key="ex_copy_blotter")
        with c2:
            st.markdown("<div style='height:26px'></div>", unsafe_allow_html=True)
            st.button("Reload Daily Master", use_container_width=True, key="ex_reload_master")
        with c3:
            st.selectbox("Entity Scope", ["Consolidated", "Onshore", "Offshore (4ZTI)"], key="ex_scope")

    data_sources_pill(
        [
            "Blotter sync: synthetic_blotter_2026_12.xlsm (Demo mode · mtime-resolved)",
            "Daily Master: synthetic_daily_master.xlsx (Demo mode · noon lock active)",
            "Bank Exposure: direct + LVNAV look-through (synthetic sample holdings)",
            "Template: executive_dashboard/executive_dashboard_template.html (SHA-256 verified)",
        ],
        label="Data Sources & Sync Status",
    )
    _render_dashboard_placeholder(
        "executive_dashboard/executive_dashboard_template.html",
        "/executive_dashboard_new",
    )


def _make_generic_stub(spec: dict) -> Callable[[], None]:
    def _stub() -> None:
        apply_theme()
        render_top_nav(spec["id"])
        page_header(
            title=spec["title"],
            breadcrumbs=("Command Center", spec["group_label"]),
            subtitle=spec["desc"],
        )
        data_sources_pill(
            [
                f"Workspace: {spec['title']} (/{spec['url_path']})",
                "Mode: Synthetic shell demo — approved inner page mounts below unchanged.",
            ]
        )
        _render_dashboard_placeholder(f"{spec['url_path']}_template.html", f"/{spec['url_path']}")

    _stub.__name__ = f"page_{spec['id']}"
    return _stub


PAGE_CALLABLES: dict[str, Callable[[], None]] = {
    "command_center": page_command_center,
    "performance_analytics": page_performance_analytics,
    "executive_dashboard_new": page_executive_dashboard_new,
}
for _spec in ALL_PAGES:
    if _spec["id"] not in PAGE_CALLABLES:
        PAGE_CALLABLES[_spec["id"]] = _make_generic_stub(_spec)

nav = build_navigation(PAGE_CALLABLES)
nav.run()
