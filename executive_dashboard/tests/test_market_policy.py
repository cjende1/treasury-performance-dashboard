"""Unit tests for market_policy/ module."""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from market_policy.build_payload import (
    SAMPLE_PM_PATH,
    SAMPLE_WIRP_PATH,
    build_market_policy_html,
    build_market_policy_payload,
    validate_payload,
)
from market_policy.calc.breakeven import (
    ReferenceBreakevenAdapter,
    breakeven_rate,
    register_breakeven_adapter,
)
from market_policy.calc.rate_sensitivity import dollar_impact, nav_drift_bps
from market_policy.ingest.cme_fedwatch import fetch_cme_fedwatch_eod, parse_cme_fedwatch_response
from market_policy.ingest.pm_holdings import ingest_pm_holdings, normalize_account
from market_policy.ingest.wirp import ingest_wirp


class TestMarketPolicy(unittest.TestCase):
    def test_wirp_ingest(self):
        data = ingest_wirp(SAMPLE_WIRP_PATH, as_of_override="2026-12-18")
        self.assertEqual(data["source"], "bloomberg_wirp")
        self.assertEqual(len(data["meetings"]), 6)
        self.assertEqual(data["next_meeting"]["meeting_date"], "2027-01-28")
        self.assertAlmostEqual(data["next_meeting"]["prob_hold_pct"], 71.0)
        self.assertEqual(data["next_meeting"]["days_away"], 41)

    def test_cme_fedwatch_disabled_by_default(self):
        with self.assertRaises(RuntimeError):
            fetch_cme_fedwatch_eod()

    def test_cme_fedwatch_parser(self):
        raw = {
            "asOfDate": "2026-12-18",
            "currentTargetMidPct": 4.33,
            "meetings": [
                {"meetingDate": "2027-01-28", "impliedRatePct": 4.28, "probabilities": {"cut": 0.22, "hold": 0.72, "hike": 0.06}},
            ],
        }
        parsed = parse_cme_fedwatch_response(raw)
        self.assertEqual(parsed["source"], "cme_fedwatch_api")
        self.assertAlmostEqual(parsed["next_meeting"]["prob_hold_pct"], 72.0)

    def test_pm_entity_normalization(self):
        self.assertEqual(normalize_account("4ZT1")["account_code"], "4ZTI")
        self.assertEqual(normalize_account("Domestic")["account_code"], "4ZT2")
        self.assertNotIn("Domestic", normalize_account("Domestic")["entity_label"])
        holdings = ingest_pm_holdings(SAMPLE_PM_PATH)
        self.assertTrue(all(h["account"] in ("4ZT2", "4ZTI") for h in holdings))

    def test_rate_sensitivity_math(self):
        # $100M with 90 days left -> -$62,500 at +25bp, -$125,000 at +50bp
        self.assertAlmostEqual(dollar_impact(100_000_000, 90, 25), -62500.0)
        self.assertAlmostEqual(dollar_impact(100_000_000, 90, 50), -125000.0)
        self.assertAlmostEqual(nav_drift_bps(36, 100), -10.0)

    def test_breakeven_adapter(self):
        h = {"ask_yield_pct": 4.54, "days_to_maturity": 90}
        res = breakeven_rate(h, {"current_rate_pct": 4.33, "days_to_fomc": 41, "shock_bps": 25})
        self.assertEqual(res["engine"], "reference_adapter")
        self.assertGreater(res["breakeven_overnight_pct"], 4.54)

        class CustomAdapter:
            engine_name = "app.ui_trading"
            def breakeven_rate(self, holding, scenario):
                return {"breakeven_overnight_pct": 4.99, "blended_overnight_pct": 4.40, "cushion_bps": 14.0, "engine": self.engine_name, "note": "custom"}

        try:
            register_breakeven_adapter(CustomAdapter())
            c_res = breakeven_rate(h, {})
            self.assertEqual(c_res["engine"], "app.ui_trading")
            self.assertAlmostEqual(c_res["breakeven_overnight_pct"], 4.99)
        finally:
            register_breakeven_adapter(ReferenceBreakevenAdapter())

    def test_payload_and_template_injection(self):
        payload = build_market_policy_payload(synthetic=True)
        self.assertEqual(validate_payload(payload), [])
        self.assertEqual(len(payload["strip"]["combined"]["top3_sensitive"]), 3)
        html = build_market_policy_html(payload)
        self.assertNotIn("/*__MARKET_POLICY_JSON__*/null", html)
        self.assertIn("Synthetic Pacific Banking Corp", html)


if __name__ == "__main__":
    unittest.main()
