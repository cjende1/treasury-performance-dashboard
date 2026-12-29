"""Unit tests for app_shell (Command Center dark shell, deep links, fullscreen, print, operational helpers)."""

from __future__ import annotations

import hashlib
from pathlib import Path
import unittest

from app_shell import home, shell

REPO_ROOT = Path(__file__).resolve().parents[2]
EXPECTED_COMMAND_CENTER_SHA256 = "d8876aa1b641f15daf622fd94a1cef8efacae05e2fd93b8c8f10e02ecc311e19"

EXPECTED_PAGE_TITLES = {
    "Command Center",
    "Executive Dashboard",
    "Executive Dashboard (New)",
    "Project Overview",
    "Run Forecast",
    "Results",
    "Reconciliation",
    "Reports",
    "The Week Ahead",
    "Variance Analysis",
    "Forecast vs Prior",
    "Forecast Revisions",
    "I/C Funding",
    "Performance",
    "Performance Analytics",
    "Trading",
    "Exposure + Compliance",
}


class TestAppShell(unittest.TestCase):
    def test_command_center_html_hash_matches_approved_v3_plus_sublinks(self) -> None:
        raw = shell.COMMAND_CENTER_HTML_PATH.read_bytes().replace(b"\r\n", b"\n")
        digest = hashlib.sha256(raw).hexdigest()
        self.assertEqual(digest, EXPECTED_COMMAND_CENTER_SHA256)

    def test_theme_css_hides_streamlit_chrome_and_styles_widgets_and_print(self) -> None:
        css = shell.get_theme_css()
        for selector in (
            'header[data-testid="stHeader"]',
            '[data-testid="stToolbar"]',
            '[data-testid="stSidebar"]',
            ".tcc-topbar-wrap",
            ".tcc-page-header",
            "details.tcc-ds-pill",
            '[data-testid="stTabs"]',
            '[data-testid="stNumberInput"]',
            ".tcc-subtabs-anchor",
            ".tcc-fs-btn",
            "html.tcc-fs-fallback",
            "html.tcc-print-mode",
            "@media print",
            "#00857C",
            "#060D1A",
        ):
            self.assertIn(selector, css)

    def test_nav_page_list_matches_current_app(self) -> None:
        titles = {p["title"] for p in shell.ALL_PAGES}
        self.assertEqual(titles, EXPECTED_PAGE_TITLES)
        ids = [p["id"] for p in shell.ALL_PAGES]
        self.assertEqual(len(ids), len(set(ids)), "Duplicate page IDs found")
        paths = [p["url_path"] for p in shell.ALL_PAGES]
        self.assertEqual(len(paths), len(set(paths)), "Duplicate url_paths found")

    def test_build_top_nav_html_includes_groups_sublinks_fullscreen_and_ctrl_k(self) -> None:
        html = shell.build_top_nav_html(active_page="performance_analytics")
        for group in ("Overview", "Forecast", "Analytics", "Performance", "Trading", "Risk"):
            self.assertIn(group, html)
        self.assertIn("tcc-cmdk-trigger", html)
        self.assertIn("tcc-fs-toggle", html)
        self.assertIn("tcc-fs-resume", html)
        self.assertIn("Ctrl K", html)
        self.assertIn('href="/performance_analytics"', html)
        for sv in shell.TRADING_SUBVIEWS:
            self.assertIn(f'href="/trading?view={sv["slug"]}"', html)
            self.assertIn(sv["title"], html)

    def test_build_top_nav_html_query_param_fallback_with_sublinks(self) -> None:
        html = shell.build_top_nav_html(active_page="trading", query_param_mode=True)
        self.assertIn('href="?page=trading"', html)
        self.assertIn('href="?page=trading&amp;view=cp-maturity-ladder"', html)

    def test_subview_param_parsing(self) -> None:
        self.assertEqual(shell.parse_subview_param(shell.TRADING_SUBVIEWS, None), "breakeven-analysis")
        self.assertEqual(shell.parse_subview_param(shell.TRADING_SUBVIEWS, "cp-maturity-ladder"), "cp-maturity-ladder")
        self.assertEqual(shell.parse_subview_param(shell.TRADING_SUBVIEWS, ["horizon-analysis"]), "horizon-analysis")
        self.assertEqual(shell.parse_subview_param(shell.TRADING_SUBVIEWS, "Show the Math"), "show-the-math")
        self.assertEqual(shell.parse_subview_param(shell.TRADING_SUBVIEWS, "unknown-slug"), "breakeven-analysis")
        self.assertEqual(shell.slugify("Breakeven Analysis (Enhanced)"), "breakeven-analysis-enhanced")

    def test_page_header_includes_print_ready_and_chips(self) -> None:
        hdr = shell.build_page_header_html(
            title="Daily Trading",
            breadcrumbs=("Command Center", "Trading"),
            subtitle="CP execution",
            chips=("33 CP offerings ranked", "BOOM 12/29 8:27 AM"),
        )
        self.assertIn("tcc-page-header", hdr)
        self.assertIn("tcc-print-toggle", hdr)
        self.assertIn("Print Ready", hdr)
        self.assertIn("33 CP offerings ranked", hdr)
        self.assertIn("BOOM 12/29 8:27 AM", hdr)

    def test_operational_helpers_html(self) -> None:
        sec = shell.build_section_html("Forecast Context", badge="Cycle Inputs")
        self.assertIn("tcc-section-hdr", sec)
        self.assertIn("Forecast Context", sec)

        strip = shell.build_kpi_strip_html([("Forecast Period", "December 2026"), ("Readiness", "4 / 4")], pill="Ready to run")
        self.assertIn("tcc-kpi-strip", strip)
        self.assertIn("Ready to run", strip)

        tbl = shell.build_status_table_html([{"step": "1. Load", "status": "Complete", "detail": "OK"}])
        self.assertIn("tcc-status-table", tbl)
        self.assertIn("1. Load", tbl)

        card = shell.build_deliverable_card_html("Forecast Report", meta="PDF · 1.2 MB", badge="Official")
        self.assertIn("tcc-deliv-card", card)
        self.assertIn("Forecast Report", card)

    def test_embedded_home_html_routes_to_parent_with_fullscreen_and_view(self) -> None:
        embedded = home.build_embedded_home_html()
        self.assertIn("__tccNavigate", embedded)
        self.assertIn("fromCommandCenter: true", embedded)
        self.assertIn("cp-maturity-ladder", embedded)

    def test_logo_file_ignored_and_not_committed(self) -> None:
        gitignore = (REPO_ROOT / ".gitignore").read_text(encoding="utf-8")
        self.assertIn("assets/merck_logo.svg", gitignore)
        self.assertFalse((REPO_ROOT / "assets" / "merck_logo.svg").exists())

    def test_no_domestic_terminology_in_shell(self) -> None:
        for rel in ("shell.py", "home.py", "demo_app.py", "command_center.html"):
            text = (shell.SHELL_DIR / rel).read_text(encoding="utf-8")
            self.assertNotIn("Domestic", text, f"Found 'Domestic' in {rel}; use 'Onshore'")


if __name__ == "__main__":
    unittest.main()
