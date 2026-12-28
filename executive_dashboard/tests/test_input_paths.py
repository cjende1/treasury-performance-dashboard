"""Tests for common/input_paths.py using temporary folders with dummy empty files (no .xlsm committed)."""

from __future__ import annotations

import json
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from common import input_paths as ip

LIVE_FILES = [
    "Daily_Master 2026.xlsm",
    "Trading Blotter (12.2026 December).xlsm",
    "Daily_Master 2026 - Forecast as of 12-4.xlsm",
    "2026 and 2027 Offshore Activity.xlsx",
    "New TSAPI_2026.xlsm",
    "GCM IC Loans as of 9_15_26.xlsx",
    "~$Daily_Master 2027.xlsm",
    "~$Trading Blotter (01.2027 January).xlsm",
]
ARCHIVE_FILES = [
    "Trading Blotter (12.2026 December).xlsm",
    "Trading Blotter (11.2026 November).xlsm",
    "Trading Blotter (02.2026 February) v1.xlsm",
    "Trading Blotter (02.2026 February).xlsm",
    "Trading Blotter (05.2025 May) MMF Calcs.xlsm",
    "Trading Blotter (05.2025 May).xlsm",
    "Trading Blotter (02.2025 Feb).xlsm",
    "Trading Blotter (03.2025 Mar).xlsm",
    "Trading Blotter (04.2025 Apr).xlsm",
    "Trading Blotter (01.2025 Jan).xlsm",
]


def _repo_module(name):
    """Import a module from THIS repo. Another test inserts a sibling checkout
    (/workspace/treasury-exec-cashflow-table) at the front of sys.path, so pin the repo first
    and drop any cashflow_table modules already imported from elsewhere."""
    import importlib
    root = str(ROOT)
    if root in sys.path:
        sys.path.remove(root)
    sys.path.insert(0, root)
    for key in [k for k in list(sys.modules) if k == "cashflow_table" or k.startswith("cashflow_table.")]:
        f = getattr(sys.modules[key], "__file__", "") or ""
        if not f.startswith(root):
            del sys.modules[key]
    return importlib.import_module(name)


class ResolverFixture(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "OneDrive - Merck Sharp & Dohme LLC"
        self.live = self.root / "Documents - GCM/Daily Trading/01 - Operational Files"
        self.archive = self.live / "adhoc/Monthly Trading Blotters"
        self.archive.mkdir(parents=True)
        (self.live / "Breakeven Trade Analysis").mkdir()
        for n in LIVE_FILES:
            (self.live / n).write_bytes(b"")
        for n in ARCHIVE_FILES:
            (self.archive / n).write_bytes(b"")
        self.cfg = ip.load_input_paths_config()

    def tearDown(self):
        self.tmp.cleanup()


class TestConfig(unittest.TestCase):
    def test_config_block_present_with_defaults(self):
        c = json.loads((ROOT / "executive_dashboard/config/executive_config.json").read_text())["input_paths"]
        self.assertEqual(c["onedrive_folder_name"], "OneDrive - Merck Sharp & Dohme LLC")
        self.assertEqual(c["live_folder"], "Documents - GCM/Daily Trading/01 - Operational Files")
        self.assertTrue(c["archive_folder"].endswith("adhoc/Monthly Trading Blotters"))
        self.assertIsNone(c["onedrive_root"])

    def test_root_override_and_env(self):
        cfg = dict(ip.DEFAULT_INPUT_PATHS)
        self.assertEqual(ip.resolve_onedrive_root(cfg, "/x/override"), Path("/x/override"))
        old = {k: os.environ.get(k) for k in ("OneDriveCommercial", "OneDrive", "USERPROFILE")}
        try:
            os.environ.pop("OneDriveCommercial", None)
            os.environ.pop("OneDrive", None)
            os.environ["USERPROFILE"] = "/profiles/someone"
            self.assertEqual(ip.resolve_onedrive_root(cfg), Path("/profiles/someone/OneDrive - Merck Sharp & Dohme LLC"))
        finally:
            for k, v in old.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v


class TestResolution(ResolverFixture):
    def test_daily_master_exact_excludes_suffixed_and_locks(self):
        r = ip.find_daily_master(self.cfg, root=self.root)
        self.assertEqual(r["path"].name, "Daily_Master 2026.xlsm")
        self.assertIn("Daily_Master 2026 - Forecast as of 12-4.xlsm", r["excluded"])
        self.assertNotIn("~$Daily_Master 2027.xlsm", r["excluded"])

    def test_daily_master_year_roll_picks_latest(self):
        (self.live / "Daily_Master 2027.xlsm").write_bytes(b"")
        self.assertEqual(ip.find_daily_master(self.cfg, root=self.root)["year"], 2027)
        self.assertEqual(ip.find_daily_master(self.cfg, root=self.root, year=2026)["year"], 2026)

    def test_current_blotter_latest_month_live(self):
        (self.live / "Trading Blotter (11.2026 November).xlsm").write_bytes(b"")
        r = ip.find_current_blotter(self.cfg, root=self.root)
        self.assertEqual(r["path"].name, "Trading Blotter (12.2026 December).xlsm")
        self.assertEqual(r["month"], "2026-12")

    def test_archive_parsing_and_duplicates(self):
        # make the v1 file newer than the base file: base name must still win
        base = self.archive / "Trading Blotter (02.2026 February).xlsm"
        v1 = self.archive / "Trading Blotter (02.2026 February) v1.xlsm"
        now = time.time()
        os.utime(base, (now - 1000, now - 1000))
        os.utime(v1, (now, now))
        with self.assertLogs("common.input_paths", level="WARNING") as cm:
            r = ip.list_archive_blotters(self.cfg, root=self.root)
        self.assertEqual(r["months"]["2026-02"].name, base.name)
        self.assertEqual(r["months"]["2025-05"].name, "Trading Blotter (05.2025 May).xlsm")
        self.assertEqual(r["months"]["2025-02"].name, "Trading Blotter (02.2025 Feb).xlsm")
        self.assertTrue(any("2026-02" in m for m in cm.output))
        self.assertEqual(min(r["months"]), "2025-01")

    def test_duplicate_base_files_latest_mtime(self):
        a = self.archive / "Trading Blotter (05.2025 May).xlsm"
        b = self.archive / "Trading Blotter (05.2025 May) MMF Calcs.xlsm"
        now = time.time()
        os.utime(a, (now - 500, now - 500))
        os.utime(b, (now, now))
        r = ip.list_archive_blotters(self.cfg, root=self.root)
        # base name preferred even if older
        self.assertEqual(r["months"]["2025-05"].name, a.name)

    def test_live_wins_for_current_month_archive_for_prior(self):
        cur = ip.blotter_for_month("2026-12", self.cfg, root=self.root)
        self.assertEqual(cur["source"], "live")
        self.assertEqual(cur["path"].parent, self.live)
        prev = ip.blotter_for_month("2026-11", self.cfg, root=self.root)
        self.assertEqual(prev["source"], "archive")
        self.assertEqual(prev["path"].name, "Trading Blotter (11.2026 November).xlsm")
        self.assertEqual(ip.blotter_for_month("02.2025", self.cfg, root=self.root)["path"].name,
                         "Trading Blotter (02.2025 Feb).xlsm")

    def test_resolve_all_history_excludes_current_month(self):
        r = ip.resolve_all(self.cfg, root=self.root)
        self.assertEqual(r["current_month"], "2026-12")
        self.assertNotIn("2026-12", r["history_blotters"])
        self.assertIn("2026-11", r["history_blotters"])
        self.assertEqual(r["daily_master"].name, "Daily_Master 2026.xlsm")
        self.assertTrue(str(r["breakeven_folder"]).endswith("Breakeven Trade Analysis"))

    def test_folder_override(self):
        r = ip.find_current_blotter(self.cfg, folder=self.live)
        self.assertEqual(r["month"], "2026-12")


class TestReadOnly(ResolverFixture):
    def test_open_readonly_copies_and_leaves_source_untouched(self):
        src = self.live / "Daily_Master 2026.xlsm"
        src.write_bytes(b"original")
        before = src.stat().st_mtime_ns
        with ip.open_readonly(src) as p:
            self.assertNotEqual(p, src)
            self.assertEqual(p.read_bytes(), b"original")
            tmp_path = p
        self.assertFalse(tmp_path.exists())
        self.assertEqual(src.read_bytes(), b"original")
        self.assertEqual(src.stat().st_mtime_ns, before)
        with ip.open_readonly(src, copy_to_temp=False) as p:
            self.assertEqual(p, src)

    def test_daily_master_loader_reads_via_temp_copy(self):
        import openpyxl
        dm = _repo_module("cashflow_table.loaders.daily_master")
        wb = openpyxl.Workbook()
        wb.active["A1"] = "x"
        path = self.live / "Daily_Master 2025.xlsm"
        wb.save(path)
        grid = dm._read_grid(path, None)
        self.assertEqual(grid[0][0], "x")


class TestWiring(ResolverFixture):
    def test_build_from_files_resolves_daily_master_when_asked(self):
        build_from_files = _repo_module("cashflow_table.build_payload").build_from_files
        # dummy empty xlsm cannot be parsed -> error proves the resolver picked it; without the flag nothing is loaded
        p = build_from_files(resolve_daily_master=False)
        self.assertIsInstance(p, dict)
        with self.assertRaises(Exception):
            build_from_files(resolve_daily_master=True, onedrive_root=self.root)


if __name__ == "__main__":
    unittest.main()
