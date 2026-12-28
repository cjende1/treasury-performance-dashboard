"""Tests for the per-bank 'Bank Exposure Allocation' limits (adapter, matching, basis, exceptions).

The synthetic workbook is generated here into a temporary directory; no .xlsx is committed.
All limit amounts are made up.
"""

from __future__ import annotations

import csv
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from bank_exposure.adapters.bank_limits_excel import (
    layout_from_config,
    parse_month_year,
    read_bank_limits,
    resolve_source,
)
from bank_exposure.build_payload import build_bank_exposure_payload, validate_payload
from bank_exposure.calc.bank_limits import evaluate_bank_limits, load_bank_limits, normalize_bank_name
from bank_exposure.make_sample import INPUTS, read_csv, sample_limits
from executive_dashboard.build_payload import load_sample_data

LIMITS_CFG = ROOT / "bank_exposure/config/limits.json"

# Made-up synthetic rows (amounts in $ millions)
SYN_ROWS = [
    ("US", "SYNTHETIC BANK A", 150.0, None),
    ("US", "SYNTHETIC BANK B", 70.0, None),
    ("GB", "SYNTHETIC BANK C", 80.0, None),
    ("CA", "SYNTHETIC BANK D", 0.0, "Allocation reduced to 0"),
    ("SE", "SYN BK E", 60.0, None),
    ("JP", "SYNTHETIC BANK Z", 90.0, None),
]


def write_workbook(path: Path, as_of="December 2024", rows=SYN_ROWS, sheet="Bank Allocations", units="$Millions"):
    import openpyxl
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = sheet
    ws["A1"] = "Synthetic Treasury Co."
    ws["A2"] = "Bank Exposure Allocation"
    ws["A3"] = "As of"
    ws["B3"] = as_of
    ws["C5"] = units
    for col, h in zip("ABCD", ("Country", "Bloomberg Bank Name", "Total", "Comments")):
        ws[f"{col}6"] = h
    for i, (country, name, lim, comment) in enumerate(rows, start=7):
        ws[f"A{i}"], ws[f"B{i}"], ws[f"C{i}"], ws[f"D{i}"] = country, name, lim, comment
    wb.save(path)
    wb.close()
    return path


def limits_with(**kw):
    cfg = json.loads(LIMITS_CFG.read_text(encoding="utf-8"))
    cfg.update(kw)
    return cfg


def build(limits):
    return build_bank_exposure_payload(
        portfolio_manager=read_csv("portfolio_manager_synthetic.csv"),
        fund_balances=read_csv("blotter_fund_balances_synthetic.csv"),
        as_of="2026-12-18", synthetic=True, limits=limits)


class TestBankLimitsAdapter(unittest.TestCase):
    def test_month_parsing(self):
        self.assertEqual(parse_month_year("December 2024"), (2024, 12))
        self.assertEqual(parse_month_year("Dec 2026"), (2026, 12))
        self.assertEqual(parse_month_year("Nov-26"), (2026, 11))

    def test_reads_generated_workbook_and_flags_as_of_mismatch(self):
        with tempfile.TemporaryDirectory() as d:
            p = write_workbook(Path(d) / "Bank Allocation for Dashboard - Dec 2026.xlsx")
            r = read_bank_limits(p)
        self.assertEqual(r["as_of"], "December 2024")
        self.assertEqual(r["filename_month"], "2026-12")
        self.assertTrue(r["as_of_mismatch"])
        self.assertTrue(any("filename" in w for w in r["warnings"]))
        self.assertEqual(r["unit"], "millions")
        self.assertEqual(len(r["rows"]), 6)
        zero = [x for x in r["rows"] if x["limit_usd"] == 0]
        self.assertEqual(len(zero), 1)
        self.assertEqual(zero[0]["comment"], "Allocation reduced to 0")
        self.assertEqual(r["rows"][0]["limit_usd"], 150_000_000.0)

    def test_matching_as_of_when_months_agree(self):
        with tempfile.TemporaryDirectory() as d:
            p = write_workbook(Path(d) / "Bank Allocation for Dashboard - Dec 2024.xlsx")
            r = read_bank_limits(p)
        self.assertFalse(r["as_of_mismatch"])

    def test_stops_at_first_blank_row_and_custom_layout(self):
        with tempfile.TemporaryDirectory() as d:
            p = write_workbook(Path(d) / "Bank Allocation for Dashboard - Jan 2027.xlsx")
            import openpyxl
            wb = openpyxl.load_workbook(p)
            ws = wb["Bank Allocations"]
            ws["A14"], ws["B14"], ws["C14"] = "US", "SYNTHETIC BANK AFTER BLANK", 10.0
            wb.save(p)
            r = read_bank_limits(p)
            self.assertEqual(len(r["rows"]), 6)
            # custom sheet name
            wb = openpyxl.load_workbook(p)
            wb["Bank Allocations"].title = "Alloc"
            wb.save(p)
            r2 = read_bank_limits(p, {"sheet_name": "Alloc"})
            self.assertEqual(len(r2["rows"]), 6)

    def test_latest_file_in_folder_and_explicit_override(self):
        with tempfile.TemporaryDirectory() as d:
            write_workbook(Path(d) / "Bank Allocation for Dashboard - Nov 2026.xlsx", as_of="November 2026")
            dec = write_workbook(Path(d) / "Bank Allocation for Dashboard - Dec 2026.xlsx")
            (Path(d) / "~$Bank Allocation for Dashboard - Jan 2027.xlsx").write_text("lock")
            chosen, _ = resolve_source(None, d)
            self.assertEqual(chosen.name, dec.name)
            chosen2, _ = resolve_source(Path(d) / "Bank Allocation for Dashboard - Nov 2026.xlsx", d)
            self.assertEqual(chosen2.name, "Bank Allocation for Dashboard - Nov 2026.xlsx")
            loaded = load_bank_limits(limits_with(direct_bank_limits_folder=d))
            self.assertEqual(loaded["status"], "loaded")
            self.assertEqual(loaded["source_file"], dec.name)
            self.assertTrue(loaded["as_of_mismatch"])

    def test_layout_defaults_configurable(self):
        lay = layout_from_config(json.loads(LIMITS_CFG.read_text()))
        self.assertEqual(lay["sheet_name"], "Bank Allocations")
        self.assertEqual(lay["header_row"], 6)
        self.assertEqual(lay["as_of_cell"], "B3")
        self.assertEqual(lay["columns"]["comments"], "D")
        self.assertEqual(lay["file_glob"], "Bank Allocation for Dashboard - *.xlsx")
        cfg = json.loads(LIMITS_CFG.read_text())
        self.assertIsNone(cfg["direct_bank_limits_source"])
        self.assertEqual(cfg["direct_bank_limits"]["bank_limit_basis"], "direct")

    def test_missing_source_reports_status(self):
        self.assertEqual(load_bank_limits(limits_with())["status"], "awaiting_source")
        self.assertEqual(load_bank_limits(limits_with(direct_bank_limits_source="/nonexistent/x.xlsx"))["status"], "source_missing")


class TestBankLimitChecks(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.wb = write_workbook(Path(self.tmp.name) / "Bank Allocation for Dashboard - Dec 2026.xlsx")

    def tearDown(self):
        self.tmp.cleanup()

    def rows(self, payload, scope="combined"):
        return {r["name"]: r for r in payload["compliance"]["scopes"][scope]["direct_bank_limits"]}

    def test_direct_basis_statuses_zero_limit_and_comment(self):
        p = build(limits_with(direct_bank_limits_source=str(self.wb)))
        self.assertEqual(validate_payload(p), [])
        rows = self.rows(p)
        self.assertEqual(rows["Synthetic Bank A"]["status"], "PASS")
        self.assertEqual(rows["Synthetic Bank C"]["status"], "BREACH")
        d = rows["Synthetic Bank D"]
        self.assertEqual(d["status"], "BREACH")
        self.assertEqual(d["limit"], 0.0)
        self.assertTrue(d["zero_limit"])
        self.assertEqual(d["comment"], "Allocation reduced to 0")
        self.assertIsNone(d["utilization"])
        self.assertLess(d["headroom"], 0)
        # alias: exposure 'Synthetic Bank E' has no exact row; 'SYN BK E' maps via alias map
        e = rows["Synthetic Bank E"]
        self.assertEqual(e["match_method"], "alias")
        self.assertEqual(e["limit"], 60_000_000.0)
        self.assertEqual(e["status"], "PASS")
        unused = p["compliance"]["scopes"]["combined"]["bank_limit_rows_without_exposure"]
        self.assertEqual([u["bloomberg_bank_name"] for u in unused], ["SYNTHETIC BANK Z"])
        summ = p["compliance"]["direct_bank_limits"]
        self.assertEqual(summ["basis"], "direct")
        self.assertEqual(summ["as_of"], "December 2024")
        self.assertTrue(summ["as_of_mismatch"])
        self.assertIn("as of December 2024", summ["footnote"])
        cats = {(x["category"], x["scope"]) for x in p["compliance"]["bank_limit_exceptions"]}
        self.assertIn(("bank_limits_as_of_mismatch", "combined"), cats)

    def test_warn_threshold_90_pct(self):
        rows = [r if r[1] != "SYNTHETIC BANK B" else ("US", "SYNTHETIC BANK B", 48.0, None) for r in SYN_ROWS]
        wb = write_workbook(Path(self.tmp.name) / "Bank Allocation for Dashboard - Dec 2024.xlsx", as_of="December 2024", rows=rows)
        p = build(limits_with(direct_bank_limits_source=str(wb)))
        b = self.rows(p)["Synthetic Bank B"]
        self.assertGreaterEqual(b["utilization"], 0.90)
        self.assertEqual(b["status"], "WARN")
        cfg = limits_with(direct_bank_limits_source=str(wb))
        cfg["direct_bank_limits"]["warn_utilization"] = 0.95
        b2 = self.rows(build(cfg))["Synthetic Bank B"]
        self.assertEqual(b2["status"], "PASS")

    def test_no_allocation_on_file_exception(self):
        rows = [r for r in SYN_ROWS if r[1] != "SYN BK E"]
        wb = write_workbook(Path(self.tmp.name) / "Bank Allocation for Dashboard - Dec 2024.xlsx", rows=rows)
        p = build(limits_with(direct_bank_limits_source=str(wb)))
        e = self.rows(p)["Synthetic Bank E"]
        self.assertEqual(e["status"], "NO_ALLOCATION")
        self.assertEqual(e["note"], "No allocation on file")
        titles = [x["title"] for x in p["compliance"]["bank_limit_exceptions"] if x["scope"] == "combined"]
        self.assertIn("No allocation on file: Synthetic Bank E", titles)

    def test_direct_plus_lookthrough_basis(self):
        cfg = limits_with(direct_bank_limits_source=str(self.wb))
        cfg["direct_bank_limits"]["bank_limit_basis"] = "direct_plus_lookthrough"
        p = build(cfg)
        self.assertEqual(validate_payload(p), [])
        self.assertEqual(p["compliance"]["direct_bank_limits"]["basis"], "direct_plus_lookthrough")
        rows = self.rows(p)
        lt_only = [r for r in rows.values() if r["direct"] == 0 and r["lookthrough"] > 0]
        self.assertTrue(lt_only)
        for r in lt_only:
            self.assertAlmostEqual(r["amount"], r["lookthrough"], places=2)
        base = self.rows(build(limits_with(direct_bank_limits_source=str(self.wb))))
        self.assertFalse([r for r in base.values() if r["direct"] == 0])

    def test_normalization(self):
        self.assertEqual(normalize_bank_name("JPMorgan Chase & Co"), "JPMORGAN CHASE AND CO")
        self.assertEqual(normalize_bank_name("  bank of america corp "), "BANK OF AMERICA CORP")


class TestSamplePayloads(unittest.TestCase):
    def test_committed_sample_uses_synthetic_csv(self):
        p = build(sample_limits())
        self.assertEqual(validate_payload(p), [])
        self.assertEqual(p["compliance"]["direct_bank_limits"]["source_file"], "bank_allocation_synthetic.csv")
        with (INPUTS / "bank_allocation_synthetic.csv").open() as fh:
            vals = [c for row in csv.reader(fh) for c in row]
        for forbidden in ("250.00", "220.00", "210.00"):
            self.assertNotIn(forbidden, vals)

    def test_executive_samples_carry_bank_limit_exceptions(self):
        d = load_sample_data()
        self.assertEqual(d["compliance_rules"]["direct_bank_limits"]["status"], "loaded")
        titles = [e["title"] for e in d["scopes"]["combined"]["exceptions"]]
        self.assertIn("No allocation on file: Synthetic Bank E", titles)
        self.assertIn("Bank allocation breach: Synthetic Bank D", titles)

    def test_override_still_works(self):
        from executive_dashboard.build_payload import build_executive_payload
        src = load_sample_data()
        out = build_executive_payload(as_of=src["meta"]["as_of"], daily_master_total_cash_usd=1.0,
                                      scopes_input={}, direct_bank_limits_override={"status": "custom", "message": "x"})
        self.assertEqual(out["compliance_rules"]["direct_bank_limits"]["status"], "custom")


if __name__ == "__main__":
    unittest.main()
