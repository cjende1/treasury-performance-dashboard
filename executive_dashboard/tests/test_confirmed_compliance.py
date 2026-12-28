
import json, sys, unittest
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from bank_exposure.build_payload import build_bank_exposure_payload, validate_payload as be_validate
from bank_exposure.make_sample import build_sample
from bank_exposure.ingest.sectors import estimate_from_sectors
from executive_dashboard.build_payload import load_sample_data, validate_payload as ex_validate

REPO = ROOT
LIMITS = json.loads((REPO / "bank_exposure/config/limits.json").read_text())
EXEC_CFG = json.loads((REPO / "executive_dashboard/config/executive_config.json").read_text())
FUND_MAP = json.loads((REPO / "bank_exposure/fund_map.json").read_text())
LOOKTHROUGH = json.loads((REPO / "bank_exposure/data/fund_bank_pct.json").read_text())


class TestConfirmedCompliance(unittest.TestCase):
    def test_tier2_cap_config_is_5_pct(self):
        self.assertEqual(EXEC_CFG["compliance"]["tier2_portfolio_cap_pct"], 5.0)
        self.assertEqual(LIMITS["tier2"]["combined_cap_pct"], 0.05)
        self.assertFalse(LIMITS["tier2"]["combined_cap_placeholder"])
        self.assertNotIn("PLACEHOLDER", json.dumps(LIMITS["tier2"]))
        # unchanged rules
        self.assertEqual(LIMITS["tier1"]["issuer_cap_pct"], 0.03)
        self.assertEqual(LIMITS["tier1"]["buffer_usd"], 10000000)
        self.assertEqual(LIMITS["tier2"]["issuer_cap_usd"], 25000000)
        self.assertEqual(LIMITS["tier2"]["max_maturity_months"], 3)

    def test_executive_sample_tier2_cap_5_and_tier1_unchanged(self):
        for data in (load_sample_data(),):
            self.assertEqual(ex_validate(data), [])
            cr = data["compliance_rules"]
            self.assertEqual(cr["tier2_portfolio_cap_pct"], 5.0)
            self.assertNotIn("tier2_portfolio_cap_label", cr)
            self.assertNotIn("PLACEHOLDER", json.dumps(cr))
            self.assertEqual(cr["tier1_pct"], 0.03)
            self.assertEqual(cr["tier1_buffer_usd"], 10000000.0)
            self.assertEqual(cr["tier2_per_issuer_usd"], 25000000.0)
            self.assertEqual(cr["tier2_max_maturity_months"], 3)

    def test_bank_sample_tier2_combined_5_pct_no_placeholder(self):
        s = build_sample()
        self.assertEqual(be_validate(s), [])
        for sc, v in s["compliance"]["scopes"].items():
            tc = v["tier2_combined"]
            self.assertEqual(tc["limit_pct"], 5.0, sc)
            self.assertAlmostEqual(tc["limit"], 0.05 * v["portfolio_total"], places=1)
            self.assertFalse(tc["placeholder"])
            self.assertIsNone(tc["placeholder_label"])

    def test_ssb_dir_confirmed_fund_no_ambiguity_warning(self):
        self.assertEqual(FUND_MAP["ssb_dir_treatment"], "fund")
        self.assertEqual(EXEC_CFG["compliance"]["ssb_dir_treatment"], "fund")
        s = build_sample()
        self.assertEqual(s["ssb_dir"]["treatment"], "fund")
        self.assertTrue(s["ssb_dir"]["present"])
        self.assertFalse(any(w.get("code") == "ssb_dir_ambiguity" for w in s["warnings"]))
        self.assertNotIn("AMBIGUITY", json.dumps(s))
        self.assertNotIn("AMBIGUITY", json.dumps(LOOKTHROUGH))
        ssb = [f for f in s["bank_exposure"]["scopes"]["offshore"]["by_fund"] if f["fund_label"] == "SSB DIR"]
        self.assertEqual(len(ssb), 1)
        self.assertEqual(ssb[0]["fund_id"], "state_street_usd_lvnav")
        self.assertEqual(ssb[0]["treatment"], "fund")

    def test_direct_deposit_override_still_available(self):
        from bank_exposure.make_sample import read_csv
        s = build_bank_exposure_payload(
            portfolio_manager=read_csv("portfolio_manager_synthetic.csv"),
            fund_balances=read_csv("blotter_fund_balances_synthetic.csv"),
            as_of="2026-12-18", synthetic=True, ssb_dir_treatment="direct_deposit")
        self.assertEqual(s["ssb_dir"]["treatment"], "bank_deposit")
        self.assertFalse(any(w.get("code") == "ssb_dir_ambiguity" for w in s["warnings"]))

    def test_state_street_monthly_report_weights(self):
        ss = LOOKTHROUGH["funds"]["state_street_usd_lvnav"]
        self.assertAlmostEqual(sum(ss["sectors_pct"].values()), 100.0, places=6)
        self.assertEqual(ss["sectors_pct"]["Commercial Paper"], 30.5)
        self.assertEqual(ss["sectors_pct"]["Time Deposits"], 19.42)
        self.assertEqual(ss["sectors_pct"]["Certificates of Deposit"], 18.3)
        # TD + CD + 75% x CP + 50% x Corporate and Bank Notes
        self.assertAlmostEqual(ss["unsecured_bank_pct"], 19.42 + 18.30 + 0.75 * 30.50 + 0.5 * 3.53, places=4)
        self.assertEqual(ss["unsecured_bank_pct"], 62.36)
        self.assertEqual(ss["bank_repo_pct"], 7.4)
        self.assertEqual(ss["holdings_as_of"], "latest monthly report (provided Dec 27, 2026)")
        self.assertFalse(ss["stale"])
        assumptions = json.loads((REPO / "bank_exposure/sector_assumptions.json").read_text())
        est = estimate_from_sectors("state_street_usd_lvnav", ss["sectors_pct"], assumptions)
        self.assertEqual(est["unsecured_bank_pct"], ss["unsecured_bank_pct"])
        foot = build_sample()["bank_exposure"]["footnotes"]["text"]
        self.assertIn("State Street holdings as of latest monthly report (provided Dec 27, 2026)", foot)


if __name__ == "__main__":
    unittest.main()
