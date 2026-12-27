"""Business-day noon lock for Merck Treasury Executive Dashboard.

Evaluates whether a run is preliminary (pre-noon, weekend, or configured holiday)
or locked (at or after configured lock_time on a business day), stamps payload
metadata (last_updated, today_status, lock_time), validates the payload, and
persists locked daily snapshots to a local directory outside version control.

Synthetic/local JSON only — never commit real Treasury balances or snapshots.
"""

from __future__ import annotations

import argparse
import json
import re
from datetime import date, datetime, time
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, Optional, Set
from zoneinfo import ZoneInfo

from executive_dashboard.build_payload import load_sample_data, validate_payload

HERE = Path(__file__).resolve().parent
DEFAULT_CONFIG_PATH = HERE / "config" / "executive_config.json"

DAY_NAME_TO_WEEKDAY = {
    "MON": 0, "MONDAY": 0,
    "TUE": 1, "TUES": 1, "TUESDAY": 1,
    "WED": 2, "WEDNESDAY": 2,
    "THU": 3, "THUR": 3, "THURS": 3, "THURSDAY": 3,
    "FRI": 4, "FRIDAY": 4,
    "SAT": 5, "SATURDAY": 5,
    "SUN": 6, "SUNDAY": 6,
}

DEFAULT_NOON_LOCK_CONFIG: Dict[str, Any] = {
    "lock_time": "12:05",
    "timezone": "America/New_York",
    "business_days": ["Mon", "Tue", "Wed", "Thu", "Fri"],
    "holidays_path": None,
    "snapshot_dir": "snapshots",
}

LOCK_TIME_RE = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")


def load_noon_lock_config(config_path: Optional[Path | str] = None) -> Dict[str, Any]:
    """Load noon_lock settings from executive_config.json with safe defaults."""
    cfg = dict(DEFAULT_NOON_LOCK_CONFIG)
    path = Path(config_path) if config_path else DEFAULT_CONFIG_PATH
    if path.exists():
        raw = json.loads(path.read_text(encoding="utf-8"))
        nl = raw.get("noon_lock")
        if isinstance(nl, dict):
            cfg.update(nl)
    return cfg


def parse_lock_time(lock_time_str: str) -> time:
    """Parse HH:MM (24-hour) string into datetime.time."""
    m = LOCK_TIME_RE.match(str(lock_time_str).strip())
    if not m:
        raise ValueError(f"Invalid lock_time {lock_time_str!r}; expected 'HH:MM' (24-hour)")
    return time(hour=int(m.group(1)), minute=int(m.group(2)))


def load_holidays(holidays_path: Optional[Path | str]) -> Set[date]:
    """Load holiday dates (YYYY-MM-DD) from an optional JSON list or line/CSV file."""
    if not holidays_path:
        return set()
    p = Path(holidays_path)
    if not p.exists():
        return set()
    text = p.read_text(encoding="utf-8").strip()
    if not text:
        return set()
    holidays: Set[date] = set()
    if p.suffix.lower() == ".json":
        parsed = json.loads(text)
        items = parsed.get("holidays", parsed) if isinstance(parsed, dict) else parsed
        for item in items:
            holidays.add(date.fromisoformat(str(item).strip()[:10]))
    else:
        for line in text.splitlines():
            token = line.split(",")[0].strip()
            if not token or token.startswith("#") or token.lower() == "date":
                continue
            holidays.add(date.fromisoformat(token[:10]))
    return holidays


def is_business_day(
    d: date,
    business_days: Iterable[str] = ("Mon", "Tue", "Wed", "Thu", "Fri"),
    holidays: Optional[Set[date]] = None,
) -> bool:
    """Return True if date d is a configured business day and not a holiday."""
    allowed = {DAY_NAME_TO_WEEKDAY[str(day).strip().upper()] for day in business_days}
    if d.weekday() not in allowed:
        return False
    if holidays and d in holidays:
        return False
    return True


def evaluate_lock_status(
    now: Optional[datetime] = None,
    config: Optional[Dict[str, Any]] = None,
    holidays: Optional[Set[date]] = None,
) -> Dict[str, Any]:
    """Evaluate preliminary vs locked status for the given timestamp."""
    cfg = dict(DEFAULT_NOON_LOCK_CONFIG)
    if config:
        cfg.update(config)

    tz_name = str(cfg.get("timezone") or "America/New_York")
    tz = ZoneInfo(tz_name)
    lock_time_str = str(cfg.get("lock_time") or "12:05")
    lock_t = parse_lock_time(lock_time_str)

    if now is None:
        local_now = datetime.now(tz)
    elif now.tzinfo is None:
        local_now = now.replace(tzinfo=tz)
    else:
        local_now = now.astimezone(tz)

    hols = holidays if holidays is not None else load_holidays(cfg.get("holidays_path"))
    biz_days = cfg.get("business_days") or ["Mon", "Tue", "Wed", "Thu", "Fri"]
    biz_ok = is_business_day(local_now.date(), biz_days, hols)

    if not biz_ok:
        today_status = "preliminary"
        reason = "holiday" if local_now.date() in hols else "weekend"
    elif local_now.time() >= lock_t:
        today_status = "locked"
        reason = "noon_lock_reached"
    else:
        today_status = "preliminary"
        reason = "pre_noon"

    return {
        "last_updated": local_now.isoformat(timespec="seconds"),
        "today_status": today_status,
        "lock_time": lock_time_str,
        "timezone": tz_name,
        "as_of_date": local_now.date().isoformat(),
        "is_business_day": biz_ok,
        "reason": reason,
    }


def stamp_payload_lock_status(
    payload: Dict[str, Any],
    now: Optional[datetime] = None,
    config: Optional[Dict[str, Any]] = None,
    holidays: Optional[Set[date]] = None,
) -> Dict[str, Any]:
    """Stamp last_updated, today_status, and lock_time onto payload['meta']."""
    info = evaluate_lock_status(now=now, config=config, holidays=holidays)
    meta = payload.setdefault("meta", {})
    meta["last_updated"] = info["last_updated"]
    meta["today_status"] = info["today_status"]
    meta["lock_time"] = info["lock_time"]
    meta["lock_timezone"] = info["timezone"]
    return info


def run_noon_lock_refresh(
    payload_builder: Optional[Callable[[], Dict[str, Any]]] = None,
    now: Optional[datetime] = None,
    config_path: Optional[Path | str] = None,
    snapshot_dir: Optional[Path | str] = None,
    holidays: Optional[Set[date]] = None,
) -> Dict[str, Any]:
    """Build payload, stamp noon-lock status, validate, and persist locked snapshot."""
    cfg = load_noon_lock_config(config_path)
    payload = payload_builder() if payload_builder else load_sample_data()
    info = stamp_payload_lock_status(payload, now=now, config=cfg, holidays=holidays)

    issues = validate_payload(payload)
    if issues:
        raise ValueError("Payload validation failed: " + "; ".join(issues))

    snapshot_path: Optional[Path] = None
    if info["today_status"] == "locked" and snapshot_dir is not None:
        out_dir = Path(snapshot_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        snapshot_path = out_dir / f"executive_dashboard_{info['as_of_date']}_locked.json"
        snapshot_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")

    return {
        "payload": payload,
        "status_info": info,
        "snapshot_path": str(snapshot_path) if snapshot_path else None,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Executive Dashboard noon-lock refresh (synthetic/local).")
    parser.add_argument("--config", type=str, default=str(DEFAULT_CONFIG_PATH), help="Path to executive_config.json")
    parser.add_argument("--snapshot-dir", type=str, default=None, help="Directory to persist locked daily JSON snapshot")
    parser.add_argument("--now", type=str, default=None, help="Optional ISO timestamp override for testing")
    args = parser.parse_args()

    now_dt = datetime.fromisoformat(args.now) if args.now else None
    result = run_noon_lock_refresh(
        now=now_dt,
        config_path=args.config,
        snapshot_dir=args.snapshot_dir,
    )
    print(json.dumps({
        "status_info": result["status_info"],
        "snapshot_path": result["snapshot_path"],
    }, indent=2))


if __name__ == "__main__":
    main()
