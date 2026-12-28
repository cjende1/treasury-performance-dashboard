"""Shared resolver for Christian's live operational input files (OneDrive for Business).

Locates, read-only:
  * Daily Master          <live>/Daily_Master YYYY.xlsm            (exact; copies with a suffix after the year are excluded)
  * Current-month blotter <live>/Trading Blotter (MM.YYYY Month).xlsm (latest MM.YYYY in the live folder)
  * Prior-month blotters  <live>/adhoc/Monthly Trading Blotters/    (archive; only the '(MM.YYYY' part is parsed)

Rules:
  * The live folder always wins for the current month; the archive is used only for prior months.
  * Several archive files for one month: prefer the base name 'Trading Blotter (MM.YYYY Month).xlsm',
    then the latest modification time; a warning is logged.
  * '~$' Excel lock files are skipped. Files are never written; open_readonly() copies a file to a
    temporary folder first (OneDrive / Excel may hold it open or locked).

The OneDrive root is resolved on the machine at runtime (explicit override -> config -> ONE drive env
vars -> %USERPROFILE%/<onedrive_folder_name> or ~/<onedrive_folder_name>). No user profile is hardcoded.
Defaults live in executive_dashboard/config/executive_config.json -> "input_paths".
"""

from __future__ import annotations

import datetime as dt
import json
import logging
import os
import re
import shutil
import tempfile
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Tuple

log = logging.getLogger(__name__)

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG_PATH = REPO_ROOT / "executive_dashboard" / "config" / "executive_config.json"

DEFAULT_INPUT_PATHS: Dict[str, Any] = {
    "onedrive_root": None,
    "onedrive_folder_name": "OneDrive - Merck Sharp & Dohme LLC",
    "live_folder": "Documents - GCM/Daily Trading/01 - Operational Files",
    "archive_folder": "Documents - GCM/Daily Trading/01 - Operational Files/adhoc/Monthly Trading Blotters",
    "daily_master_regex": r"^Daily_Master (\d{4})\.xlsm$",
    "blotter_regex": r"^Trading Blotter \((\d{2})\.(\d{4})(?: [^)]*)?\).*\.xlsm$",
    "blotter_base_regex": r"^Trading Blotter \((\d{2})\.(\d{4})(?: [^)]*)?\)\.xlsm$",
    "breakeven_folder": "Documents - GCM/Daily Trading/01 - Operational Files/Breakeven Trade Analysis",
    "bank_allocation_folder": "Documents - GCM/Month End/Cash and CP Forecast/Cash_Forecast_Manager/inputs/Bank Allocation for dashboard",
    "bank_allocation_glob": "Bank Allocation for Dashboard - *.xlsx",
    "ignore_files": [
        "2026 and 2027 Offshore Activity.xlsx",
        "New TSAPI_2026.xlsm",
        "GCM IC Loans as of 9_15_26.xlsx",
    ],
    "copy_to_temp_before_read": True,
}


def load_input_paths_config(config_path: Optional[Any] = None) -> Dict[str, Any]:
    cfg = dict(DEFAULT_INPUT_PATHS)
    p = Path(config_path) if config_path else DEFAULT_CONFIG_PATH
    try:
        user = json.loads(p.read_text(encoding="utf-8")).get("input_paths") or {}
        cfg.update({k: v for k, v in user.items() if not k.startswith("_")})
    except Exception:
        pass
    return cfg


def resolve_onedrive_root(cfg: Optional[Dict[str, Any]] = None, override: Optional[Any] = None) -> Path:
    """Explicit override -> config onedrive_root -> %OneDriveCommercial% / %OneDrive% -> profile folder."""
    cfg = cfg or load_input_paths_config()
    if override:
        return Path(os.path.expandvars(str(override))).expanduser()
    if cfg.get("onedrive_root"):
        return Path(os.path.expandvars(str(cfg["onedrive_root"]))).expanduser()
    name = cfg.get("onedrive_folder_name") or DEFAULT_INPUT_PATHS["onedrive_folder_name"]
    for env in ("OneDriveCommercial", "OneDrive"):
        v = os.environ.get(env)
        if v and Path(v).name == name and Path(v).is_dir():
            return Path(v)
    base = os.environ.get("USERPROFILE") or str(Path.home())
    return Path(base) / name


def _folder(cfg: Dict[str, Any], key: str, root: Optional[Any], override: Optional[Any]) -> Path:
    if override:
        return Path(os.path.expandvars(str(override))).expanduser()
    rel = Path(cfg[key])
    return rel if rel.is_absolute() else resolve_onedrive_root(cfg, root) / rel


def live_folder(cfg=None, root=None, override=None) -> Path:
    return _folder(cfg or load_input_paths_config(), "live_folder", root, override)


def archive_folder(cfg=None, root=None, override=None) -> Path:
    return _folder(cfg or load_input_paths_config(), "archive_folder", root, override)


def _files(folder: Path) -> List[Path]:
    if not folder.is_dir():
        return []
    return [p for p in folder.iterdir() if p.is_file() and not p.name.startswith("~$")]


def find_daily_master(cfg=None, root=None, folder=None, year: Optional[int] = None) -> Dict[str, Any]:
    """Latest 'Daily_Master YYYY.xlsm' (or the given year). Suffixed copies are excluded and listed."""
    cfg = cfg or load_input_paths_config()
    f = live_folder(cfg, root, folder)
    rx = re.compile(cfg["daily_master_regex"], re.IGNORECASE)
    found: List[Tuple[int, Path]] = []
    excluded: List[str] = []
    for p in _files(f):
        m = rx.match(p.name)
        if m:
            found.append((int(m.group(1)), p))
        elif p.name.lower().startswith("daily_master"):
            excluded.append(p.name)
    if year is not None:
        found = [x for x in found if x[0] == year]
    found.sort(key=lambda x: x[0])
    warnings = []
    if not found:
        warnings.append(f"No Daily_Master YYYY.xlsm found in {f}")
    return {"path": found[-1][1] if found else None, "year": found[-1][0] if found else None,
            "excluded": sorted(excluded), "warnings": warnings, "folder": f}


def _blotter_month(name: str, rx: re.Pattern) -> Optional[Tuple[int, int]]:
    m = rx.match(name)
    if not m:
        return None
    mm, yyyy = int(m.group(1)), int(m.group(2))
    return (yyyy, mm) if 1 <= mm <= 12 else None


def find_current_blotter(cfg=None, root=None, folder=None) -> Dict[str, Any]:
    """Latest MM.YYYY 'Trading Blotter (MM.YYYY Month).xlsm' in the live folder."""
    cfg = cfg or load_input_paths_config()
    f = live_folder(cfg, root, folder)
    rx = re.compile(cfg["blotter_regex"], re.IGNORECASE)
    cands = [(mo, p) for p in _files(f) for mo in [_blotter_month(p.name, rx)] if mo]
    cands.sort(key=lambda x: (x[0], x[1].stat().st_mtime))
    warnings = [] if cands else [f"No Trading Blotter (MM.YYYY Month).xlsm found in {f}"]
    if len(cands) > 1:
        warnings.append(f"{len(cands)} blotter files in the live folder; using latest month {cands[-1][1].name}")
    return {"path": cands[-1][1] if cands else None,
            "month": f"{cands[-1][0][0]:04d}-{cands[-1][0][1]:02d}" if cands else None,
            "warnings": warnings, "folder": f}


def list_archive_blotters(cfg=None, root=None, folder=None) -> Dict[str, Any]:
    """{'YYYY-MM': Path} for archive blotters, one file per month."""
    cfg = cfg or load_input_paths_config()
    f = archive_folder(cfg, root, folder)
    rx = re.compile(cfg["blotter_regex"], re.IGNORECASE)
    base_rx = re.compile(cfg["blotter_base_regex"], re.IGNORECASE)
    by_month: Dict[Tuple[int, int], List[Path]] = {}
    for p in _files(f):
        mo = _blotter_month(p.name, rx)
        if mo:
            by_month.setdefault(mo, []).append(p)
    out: Dict[str, Path] = {}
    warnings: List[str] = []
    for mo, paths in sorted(by_month.items()):
        key = f"{mo[0]:04d}-{mo[1]:02d}"
        if len(paths) > 1:
            base = [p for p in paths if base_rx.match(p.name)]
            pool = base or paths
            chosen = max(pool, key=lambda p: p.stat().st_mtime)
            msg = (f"Archive month {key} has {len(paths)} files ({', '.join(sorted(p.name for p in paths))}); "
                   f"using {chosen.name}")
            warnings.append(msg)
            log.warning(msg)
        else:
            chosen = paths[0]
        out[key] = chosen
    return {"months": out, "warnings": warnings, "folder": f}


def blotter_for_month(month: Any, cfg=None, root=None, live=None, archive=None) -> Dict[str, Any]:
    """Blotter for 'YYYY-MM' (or date). Live folder wins for the current month; archive only for prior months."""
    cfg = cfg or load_input_paths_config()
    if isinstance(month, (dt.date, dt.datetime)):
        key = f"{month.year:04d}-{month.month:02d}"
    else:
        s = str(month)
        m = re.match(r"^(\d{4})-(\d{1,2})", s) or re.match(r"^(\d{1,2})\.(\d{4})$", s)
        if not m:
            raise ValueError(f"month must be 'YYYY-MM', got {month!r}")
        key = f"{int(m.group(1)):04d}-{int(m.group(2)):02d}" if "-" in s else f"{int(m.group(2)):04d}-{int(m.group(1)):02d}"
    cur = find_current_blotter(cfg, root, live)
    if cur["month"] == key:
        return {"path": cur["path"], "month": key, "source": "live", "warnings": cur["warnings"]}
    arc = list_archive_blotters(cfg, root, archive)
    p = arc["months"].get(key)
    warnings = list(arc["warnings"])
    if cur["month"] and key > cur["month"]:
        warnings.append(f"Requested month {key} is after the live blotter month {cur['month']}")
    if p is None:
        warnings.append(f"No blotter found for {key}")
    return {"path": p, "month": key, "source": "archive" if p else None, "warnings": warnings}


def resolve_all(cfg=None, root=None) -> Dict[str, Any]:
    cfg = cfg or load_input_paths_config()
    dm = find_daily_master(cfg, root)
    cur = find_current_blotter(cfg, root)
    arc = list_archive_blotters(cfg, root)
    history = {k: v for k, v in arc["months"].items() if not cur["month"] or k < cur["month"]}
    r = resolve_onedrive_root(cfg, root)
    return {
        "onedrive_root": r,
        "daily_master": dm["path"],
        "daily_master_excluded": dm["excluded"],
        "current_blotter": cur["path"],
        "current_month": cur["month"],
        "history_blotters": history,
        "breakeven_folder": r / cfg["breakeven_folder"],
        "bank_allocation_folder": r / cfg["bank_allocation_folder"],
        "warnings": dm["warnings"] + cur["warnings"] + arc["warnings"],
    }


@contextmanager
def open_readonly(path: Any, copy_to_temp: Optional[bool] = None, cfg=None) -> Iterator[Path]:
    """Yield a path that can be opened read-only. By default the file is copied to a temporary
    folder first (the source is only read) and the copy is deleted afterwards."""
    src = Path(path)
    if copy_to_temp is None:
        copy_to_temp = bool((cfg or load_input_paths_config()).get("copy_to_temp_before_read", True))
    if not copy_to_temp:
        yield src
        return
    with tempfile.TemporaryDirectory(prefix="treasury_input_") as d:
        dst = Path(d) / src.name
        shutil.copyfile(src, dst)  # reads src, never writes it
        yield dst
