"""Unit tests for app_shell (Command Center dark shell & Streamlit navigation)."""

from __future__ import annotations

import hashlib
from pathlib import Path
import unittest

from app_shell import home, shell

REPO_ROOT = Path(__file__).resolve().parents[2]
EXPECTED_COMMAND_CENTER_SHA256 = (
    "0911257fd68f7e84d0c99f5264c4b9a60a35a2a5e6034589b7eea49ed33bb971"
)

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
    def test_command_center_html_hash_matches_approved_v3(self) -> None:
        raw = shell.COMMAND_CENTER_HTML_PATH.read_bytes().replace(b"\r\n", b"\n")
        digest = hashlib.sha256(raw).hexdigest()
        self.assertEqual(digest, EXPECTED_COMMAND_CENTER_SHA256)

    def test_theme_css_hides_streamlit_chrome_and_styles_widgets_dark(self) -> None:
        css = shell.get_theme_css()
        for selector in (
            'header[data-testid="stHeader"]',
            '[data-testid="stToolbar"]',
            '[data-testid="stSidebar"]',
            ".tcc-topbar-wrap",
            ".tcc-page-header",
            "details.tcc-ds-pill",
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

    def test_build_top_nav_html_includes_groups_pages_and_ctrl_k(self) -> None:
        html = shell.build_top_nav_html(active_page="performance_analytics")
        for group in ("Overview", "Forecast", "Analytics", "Performance", "Trading", "Risk"):
            self.assertIn(group, html)
        self.assertIn("tcc-cmdk-trigger", html)
        self.assertIn("Ctrl K", html)
        self.assertIn("Live · Official", html)
        self.assertIn('href="/performance_analytics"', html)
        self.assertIn("MERCK", html)

    def test_build_top_nav_html_query_param_fallback(self) -> None:
        html = shell.build_top_nav_html(active_page="trading", query_param_mode=True)
        self.assertIn('href="?page=trading"', html)

    def test_page_header_and_data_sources_pill_html(self) -> None:
        hdr = shell.build_page_header_html(
            title="Performance Analytics",
            breadcrumbs=("Command Center", "Performance"),
            subtitle="Yield attribution",
        )
        self.assertIn("tcc-page-header", hdr)
        self.assertIn("Performance Analytics", hdr)
        self.assertIn("Command Center", hdr)

        pill = shell.build_data_sources_pill_html(["Line A", "Line B"])
        self.assertIn("tcc-ds-pill", pill)
        self.assertIn("(2)", pill)
        self.assertIn("Line A", pill)

    def test_embedded_home_html_routes_to_parent(self) -> None:
        embedded = home.build_embedded_home_html()
        self.assertIn("window.parent.location.assign", embedded)
        self.assertIn("/executive_dashboard_new", embedded)
        self.assertIn("/performance_analytics", embedded)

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
