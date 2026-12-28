"""Unit tests for executive_dashboard/ module."""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# Also make sibling modules importable for real integration tests
for sibling in ("/workspace/treasury-exec-cashflow-table", "/workspace/treasury-perf-bank-exposure"):
    if Path(sibling).exists() and sibling not in sys.path:
        sys.path.insert(0, sibling)

from executive_dashboard.build_payload import (
    GENERIC_SAMPLE_PATH,
    SAMPLE_PATH,
    compute_tier1_cap,
    load_sample_data,
    normalize_entity,
    validate_payload,
)
from executive_dashboard.page_executive_dashboard import build_dashboard_html


class TestExecutiveDashboard(unittest.TestCase):
    def test_entity_normalization(self):
        self.assertEqual(normalize_entity("4ZT1")["account"], "4ZTI")
        self.assertEqual(normalize_entity("Domestic")["account"], "4ZT2")
        self.assertNotIn("Domestic", normalize_entity("Domestic")["label"])

    def test_tier1_cap_formula(self):
        # 3% of $4,203,920,000 - $10,000,000 = $116,117,600
        self.assertAlmostEqual(compute_tier1_cap(4_203_920_000.0), 116_117_600.0)

    def test_default_sample_valid(self):
        data = load_sample_data()
        self.assertEqual(validate_payload(data), [])
        self.assertNotIn("domestic", json.dumps(data["meta"]).lower())
        cr = data["compliance_rules"]
        self.assertEqual(cr["tier2_portfolio_cap_pct"], 5.0)
        self.assertNotIn("tier2_portfolio_cap_label", cr)
        self.assertIn("5%", cr["tier2_portfolio_cap_status"])
        self.assertEqual(cr["direct_bank_limits"]["status"], "loaded")  # synthetic Bank Allocation sample

    def test_lvnav_10bp_flag(self):
        data = load_sample_data()
        lv = data["scopes"]["combined"]["lvnav_stability"]
        flagged = [r for r in lv if r["flagged"]]
        ok = [r for r in lv if not r["flagged"]]
        self.assertEqual(len(flagged), 1)
        self.assertEqual(flagged[0]["fund_name"], "JPM USD Liquidity LVNAV")
        self.assertEqual(len(ok), 2)

    def test_generic_keys_sample_valid(self):
        data = json.loads(GENERIC_SAMPLE_PATH.read_text(encoding="utf-8"))
        self.assertEqual(validate_payload(data), [])
        self.assertEqual(len(data["scopes"]["combined"]["waterfall"]["flow_keys"]), 15)
        self.assertEqual(data["meta"]["entity_labels"]["onshore"], "Entity A (4ZT2)")

    def test_html_injection_with_real_cashflow_fragment(self):
        data = load_sample_data()
        html = build_dashboard_html(data)
        self.assertNotIn("/*__EXEC_DASHBOARD_JSON__*/null", html)
        self.assertNotIn("<!--__CASHFLOW_TABLE_FRAGMENT__-->", html)
        # Real cashflow_table fragment injected inline with its scoped .cf-wrap class
        self.assertIn("cf-wrap", html)
        self.assertIn("Line / Detail", html)


if __name__ == "__main__":
    unittest.main()


class TestApprovedContractAdditions(unittest.TestCase):
    def test_deprecated_blotter_plan_fields_rejected(self):
        data = json.loads(SAMPLE_PATH.read_text(encoding="utf-8"))
        assert "planned_count" not in data["scopes"]["combined"]["blotter"]
        assert "planned_usd" not in data["scopes"]["combined"]["blotter"]
        assert "income_today_vs_budget" in data["scopes"]["combined"]["blotter"]
        assert "yield_windows" in data["scopes"]["combined"]["kpis"]
        assert "industry_breakdown" in data["scopes"]["combined"]
        assert data["scopes"]["combined"]["maturity_ladder"]["bucketing_mode"] == "weekly_then_monthly"
        assert data["scopes"]["onshore"]["maturity_ladder"]["bucketing_mode"] == "weekly"

        bad = json.loads(SAMPLE_PATH.read_text(encoding="utf-8"))
        bad["scopes"]["combined"]["blotter"]["planned_count"] = 5
        bad["scopes"]["combined"]["blotter"]["planned_usd"] = 100_000_000.0
        errs = validate_payload(bad)
        assert any("planned_count" in e for e in errs)
        assert any("planned_usd" in e for e in errs)

