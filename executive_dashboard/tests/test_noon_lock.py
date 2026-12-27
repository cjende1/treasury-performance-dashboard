"""Unit tests for executive_dashboard/noon_lock.py and noon-lock payload validation."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from executive_dashboard.build_payload import load_sample_data, validate_payload
from executive_dashboard.noon_lock import (
    evaluate_lock_status,
    load_holidays,
    load_noon_lock_config,
    run_noon_lock_refresh,
)


class TestNoonLock(unittest.TestCase):
    def test_config_defaults_present(self):
        cfg = load_noon_lock_config()
        self.assertEqual(cfg["lock_time"], "12:05")
        self.assertEqual(cfg["timezone"], "America/New_York")
        self.assertEqual(cfg["business_days"], ["Mon", "Tue", "Wed", "Thu", "Fri"])

    def test_pre_noon_business_day_is_preliminary(self):
        # Monday Dec 28, 2026 at 11:59 ET
        now = datetime(2026, 12, 28, 11, 59, 0, tzinfo=ZoneInfo("America/New_York"))
        info = evaluate_lock_status(now=now)
        self.assertEqual(info["today_status"], "preliminary")
        self.assertEqual(info["reason"], "pre_noon")
        self.assertTrue(info["is_business_day"])
        self.assertEqual(info["lock_time"], "12:05")

    def test_exact_noon_lock_and_post_noon_business_day_is_locked(self):
        for hm in ((12, 5), (14, 30)):
            now = datetime(2026, 12, 28, hm[0], hm[1], 0, tzinfo=ZoneInfo("America/New_York"))
            info = evaluate_lock_status(now=now)
            self.assertEqual(info["today_status"], "locked")
            self.assertEqual(info["reason"], "noon_lock_reached")
            self.assertTrue(info["is_business_day"])

    def test_weekend_stays_preliminary(self):
        # Saturday Dec 26 & Sunday Dec 27, 2026 at 13:00 ET
        for day in (26, 27):
            now = datetime(2026, 12, day, 13, 0, 0, tzinfo=ZoneInfo("America/New_York"))
            info = evaluate_lock_status(now=now)
            self.assertEqual(info["today_status"], "preliminary")
            self.assertEqual(info["reason"], "weekend")
            self.assertFalse(info["is_business_day"])

    def test_holiday_stays_preliminary(self):
        # Friday Dec 25, 2026 at 13:00 ET with holiday file (both JSON and CSV)
        now = datetime(2026, 12, 25, 13, 0, 0, tzinfo=ZoneInfo("America/New_York"))
        with tempfile.TemporaryDirectory() as tmp:
            jpath = Path(tmp) / "holidays.json"
            jpath.write_text(json.dumps(["2026-12-25", "2027-01-01"]), encoding="utf-8")
            hols = load_holidays(jpath)
            self.assertIn(date(2026, 12, 25), hols)
            info = evaluate_lock_status(now=now, config={"holidays_path": str(jpath)})
            self.assertEqual(info["today_status"], "preliminary")
            self.assertEqual(info["reason"], "holiday")
            self.assertFalse(info["is_business_day"])

            cpath = Path(tmp) / "holidays.csv"
            cpath.write_text("date,name\n2026-12-25,Christmas\n", encoding="utf-8")
            self.assertIn(date(2026, 12, 25), load_holidays(cpath))

    def test_custom_timezone_conversion(self):
        # 17:10 UTC == 12:10 EST (America/New_York) -> locked
        now_utc = datetime(2026, 12, 28, 17, 10, 0, tzinfo=ZoneInfo("UTC"))
        info = evaluate_lock_status(now=now_utc)
        self.assertEqual(info["today_status"], "locked")
        self.assertTrue(info["last_updated"].endswith("-05:00"))

    def test_run_noon_lock_refresh_persists_only_when_locked(self):
        with tempfile.TemporaryDirectory() as tmp:
            pre_now = datetime(2026, 12, 28, 10, 42, 0, tzinfo=ZoneInfo("America/New_York"))
            res_pre = run_noon_lock_refresh(now=pre_now, snapshot_dir=tmp)
            self.assertEqual(res_pre["status_info"]["today_status"], "preliminary")
            self.assertIsNone(res_pre["snapshot_path"])
            self.assertEqual(validate_payload(res_pre["payload"]), [])

            lock_now = datetime(2026, 12, 28, 12, 5, 0, tzinfo=ZoneInfo("America/New_York"))
            res_lock = run_noon_lock_refresh(now=lock_now, snapshot_dir=tmp)
            self.assertEqual(res_lock["status_info"]["today_status"], "locked")
            self.assertIsNotNone(res_lock["snapshot_path"])
            snap = Path(res_lock["snapshot_path"])
            self.assertTrue(snap.exists())
            saved = json.loads(snap.read_text(encoding="utf-8"))
            self.assertEqual(saved["meta"]["today_status"], "locked")
            self.assertEqual(saved["meta"]["lock_time"], "12:05")
            self.assertEqual(validate_payload(saved), [])

    def test_validate_payload_catches_bad_lock_fields(self):
        data = load_sample_data()
        data["meta"]["last_updated"] = "2026-12-28T12:05:00"  # missing tz
        data["meta"]["today_status"] = "final"                # invalid enum
        data["meta"]["lock_time"] = "25:99"                   # invalid HH:MM
        issues = validate_payload(data)
        self.assertTrue(any("timezone" in i for i in issues))
        self.assertTrue(any("today_status" in i for i in issues))
        self.assertTrue(any("lock_time" in i for i in issues))


if __name__ == "__main__":
    unittest.main()
