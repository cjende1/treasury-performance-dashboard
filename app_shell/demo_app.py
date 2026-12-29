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
    TRADING_SUBVIEWS,
    apply_theme,
    build_navigation,
    data_sources_pill,
    deliverable_card,
    kpi_strip,
    page_header,
    render_top_nav,
    section,
    status_table,
    subview_tabs,
    toolbar,
)

st.set_page_config(
    page_title="MERCK · Global Treasury — Command Center",
    layout="wide",
    initial_sidebar_state="collapsed",
)


def _render_dashboard_placeholder(template_name: str, route_label: str, detail: str = "") -> None:
    extra = f"<br/><span>{detail}</span>" if detail else ""
    st.markdown(
        f"""
        <div class="tcc-dashboard-mount">
          <span class="tcc-mount-badge">SHA-256 Verified · Dark Shell Active · Zero White Header Strip</span>
          <h3 class="tcc-mount-title">Approved dashboard renders here unchanged</h3>
          <p class="tcc-mount-copy">
            Template <code>{template_name}</code> mounts verbatim below the dark header band and toolbar
            with zero visual, CSS, or chart edits. Synthetic demo route: <code>{route_label}</code>.{extra}
          </p>
        </div>
        """,
        unsafe_allow_html=True,
    )


def page_command_center() -> None:
    render_home(as_of="Dec 29, 2026", status="Live · Official")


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
            st.date_input("As-of date", value=dt.date(2026, 12, 29), key="pa_asof")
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


def page_trading() -> None:
    apply_theme()
    render_top_nav("trading")
    page_header(
        title="Daily Trading",
        breadcrumbs=("Command Center", "Trading"),
        subtitle="Commercial paper screening, rate-path breakeven analytics, and maturity ladder execution.",
        chips=(
            "33 CP offerings ranked · 32 Strong Buy · 0 Buy",
            "BOOM 12/29 8:27 AM",
            "WIRP 12/29 7:07 AM",
        ),
    )

    with toolbar():
        r1, r2, r3, r4, r5, r6 = st.columns([1.9, 1.0, 1.1, 1.0, 1.1, 0.9])
        with r1:
            st.radio(
                "Rate Path",
                ["Market Implied", "Next Meeting Conviction"],
                horizontal=True,
                key="tr_rate_path",
            )
        with r2:
            st.number_input("Threshold (%)", value=0.05, step=0.01, format="%.2f", key="tr_threshold")
        with r3:
            st.selectbox("Maturity Range", ["All (1D–90D)", "1D–14D", "15D–35D", "36D–90D"], key="tr_mat_range")
        with r4:
            st.selectbox("Cap at Ask", ["Yes", "No"], key="tr_cap_ask")
        with r5:
            st.number_input("Allocation ($MM)", value=250.0, step=25.0, format="%.0f", key="tr_alloc")
        with r6:
            st.markdown("<div style='height:26px'></div>", unsafe_allow_html=True)
            st.button("Refresh data", type="primary", use_container_width=True, key="tr_refresh")

    active_view = subview_tabs(TRADING_SUBVIEWS, key="trading_subview")
    view_titles = {sv["slug"]: sv["title"] for sv in TRADING_SUBVIEWS}
    active_title = view_titles.get(active_view, active_view)

    data_sources_pill(
        [
            "Offering feed: Synthetic CP universe (33 sample offerings, no real counterparties)",
            "Rate curve: Synthetic WIRP / BOOM snapshot (12/29 Demo)",
            f"Deep-link active sub-view: ?view={active_view}",
        ],
        label="Trading Feeds & Deep-Link State",
    )

    if active_view == "cp-maturity-ladder":
        _render_dashboard_placeholder(
            "cp_maturity_ladder_template.html",
            f"/trading?view={active_view}",
            detail=f"Active sub-view: {active_title} — direct deep link from Command Center / mega-menu.",
        )
    else:
        _render_dashboard_placeholder(
            f"trading_{active_view.replace('-', '_')}.html",
            f"/trading?view={active_view}",
            detail=f"Active sub-view: {active_title} — only this view is rendered; existing tab body logic stays unchanged.",
        )


def page_run_forecast() -> None:
    apply_theme()
    render_top_nav("run_forecast")
    page_header(
        title="Run Forecast",
        breadcrumbs=("Command Center", "Forecast"),
        subtitle="Configure monthly cash forecast cycle, validate source workbooks, and generate official executive deliverables.",
    )

    kpi_strip(
        [
            ("Forecast Period", "December 2026"),
            ("Current", "December Forecast"),
            ("Comparison", "Official - November Forecast"),
            ("Budget", "2026 Budget"),
            ("Actuals Through", "Dec 01, 2026"),
            ("Readiness", "4 / 4"),
        ],
        pill="Ready to run",
    )

    col_left, col_right = st.columns([1.0, 1.0], gap="medium")

    with col_left:
        with st.container(border=True):
            section("Forecast Context", badge="Cycle Inputs")
            st.selectbox("Forecast Period", ["December 2026", "November 2026", "October 2026"], key="rf_period")
            st.selectbox("Current Forecast", ["December Forecast", "December Preliminary"], key="rf_current")
            st.selectbox("Comparison Baseline", ["Official - November Forecast", "Official - October Forecast"], key="rf_comp")
            st.selectbox("Budget Baseline", ["2026 Budget", "2026 Revised Plan"], key="rf_budget")

        with st.container(border=True):
            section("Run Parameters", badge="Controls")
            p1, p2 = st.columns(2)
            with p1:
                st.date_input("As-of Date", value=dt.date(2026, 12, 29), key="rf_asof")
            with p2:
                st.date_input("Actuals Through", value=dt.date(2026, 12, 1), key="rf_act_thru")
            st.number_input("P&L Commentary Threshold ($MM)", value=25.0, step=5.0, format="%.1f", key="rf_pnl_thresh")
            with st.expander("Advanced settings"):
                st.checkbox("Enforce closed-month restatement guard", value=True, key="rf_guard")
                st.checkbox("Include Offshore (4ZTI) intercompany tie-out", value=True, key="rf_ic")

    with col_right:
        with st.container(border=True):
            section("Run Configuration", badge="Package Mode")
            st.selectbox("Forecast Snapshot", ["Official Monthly Lock", "Working Draft"], key="rf_snap")
            st.selectbox("Run Type", ["Full Official Package", "Validation Only", "Commentary Refresh"], key="rf_type")
            st.selectbox("Commentary Source", ["Automated Variance Engine + Analyst Notes", "Analyst Notes Only"], key="rf_comm")
            st.info("Synthetic demo mode: workbook ingestion and package generation are stubbed with zero real Merck data.")
            st.markdown(
                '<div class="tcc-header-chips">'
                '<span class="tcc-chip">Analysis Kit · Waterfall</span>'
                '<span class="tcc-chip neutral">Entity Split (Onshore / 4ZTI)</span>'
                '<span class="tcc-chip neutral">Variance Bridge</span>'
                '<span class="tcc-chip neutral">Reconciliation Tie-Out</span>'
                "</div>",
                unsafe_allow_html=True,
            )

        with st.container(border=True):
            section("Forecast Lifecycle", badge="Step 1 · Validate")
            st.markdown(
                '<div class="tcc-action-banner">'
                '<div>'
                '<p class="tcc-action-title">December 2026 — Official Forecast</p>'
                '<p class="tcc-action-sub">All 4 readiness checks passed · Ready to regenerate official package</p>'
                '</div>'
                '</div>',
                unsafe_allow_html=True,
            )
            st.button("Regenerate Official Package", type="primary", use_container_width=True, key="rf_regen")

    section("Forecast Run — Pipeline Steps", badge="6 / 6 Complete")
    status_table(
        [
            {"step": "1. Load", "status": "Complete", "detail": "Synthetic Daily Master + prior official snapshot loaded"},
            {"step": "2. Validate", "status": "Complete", "detail": "Schema, date alignment, and Onshore/4ZTI entity checks passed"},
            {"step": "3. Calculate", "status": "Complete", "detail": "Python forecast engine computed 12-month cash waterfall"},
            {"step": "4. Commentary", "status": "Complete", "detail": "Drivers above $25.0M threshold annotated"},
            {"step": "5. Generate outputs", "status": "Complete", "detail": "PDF brief, Excel workbook, and reconciliation package built"},
            {"step": "6. Reconcile", "status": "Complete", "detail": "Consolidated balance ties to $0.00 variance"},
        ]
    )

    section("Deliverables", badge="5 Files Ready")
    d_cols = st.columns(5)
    deliverables = [
        ("Forecast Report", "synthetic_dec_2026_report.pdf", "PDF · 1.2 MB"),
        ("Forecast Workbook", "synthetic_dec_2026_forecast.xlsx", "XLSX · 840 KB"),
        ("Reconciliation", "synthetic_dec_2026_recon.xlsx", "XLSX · 410 KB"),
        ("Selected DM + Daily Variance", "synthetic_selected_dm_var.xlsx", "XLSX · 520 KB"),
        ("Prior Official DM", "synthetic_nov_2026_official_dm.xlsx", "XLSX · 495 KB"),
    ]
    for idx, (col, (title, fname, meta)) in enumerate(zip(d_cols, deliverables)):
        with col:
            deliverable_card(title=title, meta=meta, badge="Official")
            st.download_button(
                label="Download",
                data=f"Synthetic placeholder for {fname}\n",
                file_name=fname,
                mime="text/plain",
                use_container_width=True,
                key=f"rf_dl_{idx}",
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
    "trading": page_trading,
    "run_forecast": page_run_forecast,
}
for _spec in ALL_PAGES:
    if _spec["id"] not in PAGE_CALLABLES:
        PAGE_CALLABLES[_spec["id"]] = _make_generic_stub(_spec)

nav = build_navigation(PAGE_CALLABLES)
nav.run()
