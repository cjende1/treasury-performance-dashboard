"""Tests for common/blotter_sync.py with temporary folders and dummy files (no .xlsm committed)."""

from __future__ import annotations

import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from common import blotter_sync as bs


class SyncFixture(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        base = Path(self.tmp.name)
        self.live = base / "live"
        self.archive = base / "archive"
        self.live.mkdir()
        self.archive.mkdir()
        self.now = time.time()

    def tearDown(self):
        self.tmp.cleanup()

    def put(self, folder, name, content=b"x", age=0):
        p = folder / name
        p.write_bytes(content)
        os.utime(p, (self.now - age, self.now - age))
        return p

    def run_sync(self, **kw):
        kw.setdefault("confirm_overwrite", True)
        return bs.sync_latest_blotter(source_folder=self.live, dest_folder=self.archive, **kw)


class TestSelection(SyncFixture):
    def test_newest_by_mtime_not_by_month(self):
        self.put(self.live, "Trading Blotter (12.2026 December).xlsm", b"dec", age=500)
        newest = self.put(self.live, "Trading Blotter (11.2026 November).xlsm", b"nov", age=10)
        res = self.run_sync()
        self.assertEqual(res["status"], "copied")
        self.assertEqual(res["source_name"], newest.name)
        self.assertEqual((self.archive / newest.name).read_bytes(), b"nov")

    def test_daily_master_and_others_excluded_even_if_newer(self):
        blot = self.put(self.live, "Trading Blotter (12.2026 December).xlsm", b"blot", age=100)
        self.put(self.live, "Daily_Master 2026.xlsm", b"dm", age=100)  # same timestamp as blotter
        self.put(self.live, "Daily_Master 2027.xlsm", b"dm2", age=0)
        self.put(self.live, "New TSAPI_2026.xlsm", b"t", age=0)
        self.put(self.live, "Trading Blotter notes.xlsx", b"n", age=0)
        res = self.run_sync()
        self.assertEqual(res["source_name"], blot.name)
        self.assertEqual(res["candidates"], [blot.name])

    def test_lock_files_skipped(self):
        blot = self.put(self.live, "Trading Blotter (12.2026 December).xlsm", b"blot", age=100)
        self.put(self.live, "~$Trading Blotter (12.2026 December).xlsm", b"lock", age=0)
        self.put(self.live, "~$Trading Blotter (01.2027 January).xlsm", b"lock", age=0)
        res = self.run_sync()
        self.assertEqual(res["source_name"], blot.name)
        self.assertEqual(len(res["skipped_locks"]), 2)
        self.assertFalse((self.archive / "~$Trading Blotter (12.2026 December).xlsm").exists())

    def test_no_matching_files(self):
        self.put(self.live, "Daily_Master 2026.xlsm")
        self.put(self.live, "~$Trading Blotter (12.2026 December).xlsm")
        res = self.run_sync()
        self.assertEqual(res["status"], "no_match")
        self.assertFalse(res["ok"])
        self.assertEqual(list(self.archive.iterdir()), [])


class TestCopy(SyncFixture):
    def test_overwrite_makes_backup_and_source_untouched(self):
        src = self.put(self.live, "Trading Blotter (12.2026 December).xlsm", b"fresh")
        old = self.put(self.archive, src.name, b"old", age=999)
        before = src.stat().st_mtime_ns
        res = self.run_sync()
        self.assertEqual(res["status"], "copied")
        self.assertTrue(res["overwritten"])
        self.assertEqual(old.read_bytes(), b"fresh")
        backup = Path(res["backup"])
        self.assertEqual(backup.parent, self.archive / "_backup")
        self.assertTrue(backup.name.startswith(src.name + "."))
        self.assertTrue(backup.name.endswith(".xlsm"))
        self.assertEqual(backup.read_bytes(), b"old")
        self.assertEqual(src.read_bytes(), b"fresh")
        self.assertEqual(src.stat().st_mtime_ns, before)
        self.assertFalse([p for p in self.archive.iterdir() if p.name.endswith(".tmp")])

    def test_confirmation_required_by_default(self):
        src = self.put(self.live, "Trading Blotter (12.2026 December).xlsm", b"fresh")
        self.put(self.archive, src.name, b"old")
        res = self.run_sync(confirm_overwrite=False)
        self.assertEqual(res["status"], "needs_confirmation")
        self.assertEqual((self.archive / src.name).read_bytes(), b"old")
        self.assertFalse((self.archive / "_backup").exists())

    def test_no_confirmation_needed_when_destination_absent(self):
        self.put(self.live, "Trading Blotter (12.2026 December).xlsm", b"fresh")
        res = self.run_sync(confirm_overwrite=False)
        self.assertEqual(res["status"], "copied")
        self.assertFalse(res["overwritten"])

    def test_dry_run_writes_nothing(self):
        src = self.put(self.live, "Trading Blotter (12.2026 December).xlsm", b"fresh")
        self.put(self.archive, src.name, b"old")
        res = self.run_sync(dry_run=True, confirm_overwrite=False)
        self.assertEqual(res["status"], "dry_run")
        self.assertTrue(res["destination_existed"])
        self.assertEqual((self.archive / src.name).read_bytes(), b"old")
        self.assertFalse((self.archive / "_backup").exists())

    def test_locked_source_falls_back_to_temp_copy(self):
        src = self.put(self.live, "Trading Blotter (12.2026 December).xlsm", b"fresh")
        real_open = open
        calls = {"n": 0}

        def flaky(path, *a, **k):
            if Path(path) == src and calls["n"] == 0:
                calls["n"] += 1
                raise PermissionError("locked")
            return real_open(path, *a, **k)

        with mock.patch("builtins.open", side_effect=flaky):
            res = self.run_sync()
        self.assertEqual(res["status"], "copied")
        self.assertEqual((self.archive / src.name).read_bytes(), b"fresh")

    def test_unreadable_source_clear_error(self):
        src = self.put(self.live, "Trading Blotter (12.2026 December).xlsm", b"fresh")
        with mock.patch("builtins.open", side_effect=PermissionError("locked")), \
             mock.patch("common.blotter_sync.shutil.copyfile", side_effect=PermissionError("locked")):
            res = self.run_sync()
        self.assertEqual(res["status"], "error")
        self.assertIn("locked", res["message"])
        self.assertFalse((self.archive / src.name).exists())

    def test_config_block(self):
        cfg = bs.load_blotter_sync_config()
        self.assertEqual(cfg["source_glob"], "Trading Blotter (*.xlsm")
        self.assertTrue(cfg["require_overwrite_confirmation"])
        self.assertEqual(cfg["backup_subdir"], "_backup")


if __name__ == "__main__":
    unittest.main()
