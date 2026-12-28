"""Copy the latest live Trading Blotter into the monthly blotter archive (sidebar button backend).

Christian's request (Dec 27, 2026): a Streamlit SIDEBAR button copies the newest live trading blotter
into the archive folder so the Python engine reads fresh data.

  * Source folder: the live folder from common/input_paths.py (OneDrive root resolved at runtime).
  * Candidate files: names matching the glob 'Trading Blotter (*.xlsm' only (Daily_Master* and every
    other file are excluded), skipping '~$' Excel lock files. The newest by modification time wins;
    the choice is NOT tied to the current month.
  * Destination: the archive folder, same filename.
  * If the destination exists it is first backed up to <archive>/_backup/<name>.<timestamp>.xlsm.
    When blotter_sync.require_overwrite_confirmation is true (default) the copy stops with
    status 'needs_confirmation' unless confirm_overwrite=True.
  * The write is atomic: shutil.copy2 to a temp name in the destination folder, then os.replace.
  * The source is only read. If reading it fails (locked by Excel / OneDrive), it is copied to a
    temporary folder first and the copy is used; if that fails too a clear error is returned.
  * Every copy (and dry run) is logged.

The resolver rule in common/input_paths.py is unchanged: the live folder still wins for the current
month, and the archive is used for prior months.
"""

from __future__ import annotations

import datetime as dt
import fnmatch
import json
import logging
import os
import shutil
import tempfile
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

from common import input_paths as ip

log = logging.getLogger(__name__)

DEFAULT_BLOTTER_SYNC: Dict[str, Any] = {
    "enabled": True,
    "source_glob": "Trading Blotter (*.xlsm",
    "backup_subdir": "_backup",
    "backup_timestamp_format": "%Y%m%dT%H%M%S",
    "require_overwrite_confirmation": True,
    "button_label": "Copy latest blotter to archive",
}


def load_blotter_sync_config(config: Optional[Any] = None) -> Dict[str, Any]:
    """Merge defaults <- executive_config.json 'blotter_sync' <- explicit dict or file path."""
    cfg = dict(DEFAULT_BLOTTER_SYNC)
    try:
        user = json.loads(ip.DEFAULT_CONFIG_PATH.read_text(encoding="utf-8")).get("blotter_sync") or {}
        cfg.update({k: v for k, v in user.items() if not k.startswith("_")})
    except Exception:
        pass
    if isinstance(config, dict):
        block = config.get("blotter_sync", config)
        cfg.update({k: v for k, v in block.items() if not k.startswith("_")})
    elif config:
        user = json.loads(Path(config).read_text(encoding="utf-8")).get("blotter_sync") or {}
        cfg.update({k: v for k, v in user.items() if not k.startswith("_")})
    return cfg


def _input_cfg(config: Optional[Any]) -> Dict[str, Any]:
    if isinstance(config, dict) and "input_paths" in config:
        cfg = dict(ip.DEFAULT_INPUT_PATHS)
        cfg.update({k: v for k, v in config["input_paths"].items() if not k.startswith("_")})
        return cfg
    if config and not isinstance(config, dict):
        return ip.load_input_paths_config(config)
    return ip.load_input_paths_config()


def _mtime_iso(p: Path) -> str:
    return dt.datetime.fromtimestamp(p.stat().st_mtime).isoformat(timespec="seconds")


def find_latest_live_blotter(folder: Path, glob: str) -> Dict[str, Any]:
    """Newest file by mtime whose name matches glob (case-insensitive); '~$' lock files skipped."""
    candidates: List[Path] = []
    skipped_locks: List[str] = []
    if folder.is_dir():
        for p in folder.iterdir():
            if not p.is_file():
                continue
            if p.name.startswith("~$"):
                if fnmatch.fnmatch(p.name[2:].lower(), glob.lower()) or p.name.lower().startswith("~$trading blotter"):
                    skipped_locks.append(p.name)
                continue
            if fnmatch.fnmatch(p.name.lower(), glob.lower()):
                candidates.append(p)
    candidates.sort(key=lambda p: (p.stat().st_mtime, p.name))
    return {"path": candidates[-1] if candidates else None,
            "candidates": [p.name for p in candidates], "skipped_locks": sorted(skipped_locks)}


def _copy_source_to_temp(src: Path, tmpdir: Path) -> Path:
    dst = tmpdir / src.name
    shutil.copyfile(src, dst)  # reads src only
    return dst


def _stage_and_replace(readable: Path, dest: Path) -> None:
    tmp = dest.parent / f".{dest.name}.{uuid.uuid4().hex}.tmp"
    try:
        shutil.copy2(readable, tmp)
        os.replace(tmp, dest)
    finally:
        if tmp.exists():
            try:
                tmp.unlink()
            except OSError:
                pass


def sync_latest_blotter(config: Optional[Any] = None, dry_run: bool = False, *,
                        confirm_overwrite: bool = False, onedrive_root: Optional[Any] = None,
                        source_folder: Optional[Any] = None, dest_folder: Optional[Any] = None) -> Dict[str, Any]:
    """Copy the newest live 'Trading Blotter (*.xlsm' into the archive folder.

    Returns a dict with at least: status, ok, source, source_mtime, destination, overwritten,
    backup, message. status is one of: 'copied', 'dry_run', 'needs_confirmation', 'no_match',
    'error', 'disabled'.
    """
    sync_cfg = load_blotter_sync_config(config)
    in_cfg = _input_cfg(config)
    src_dir = ip.live_folder(in_cfg, onedrive_root, source_folder)
    dst_dir = ip.archive_folder(in_cfg, onedrive_root, dest_folder)
    result: Dict[str, Any] = {
        "status": None, "ok": False, "dry_run": bool(dry_run),
        "source_folder": str(src_dir), "destination_folder": str(dst_dir),
        "source": None, "source_name": None, "source_mtime": None,
        "destination": None, "destination_existed": False, "overwritten": False,
        "backup": None, "candidates": [], "skipped_locks": [], "message": "",
    }
    if not sync_cfg.get("enabled", True):
        result.update(status="disabled", message="Blotter sync is disabled in config (blotter_sync.enabled).")
        return result

    found = find_latest_live_blotter(src_dir, sync_cfg["source_glob"])
    result["candidates"] = found["candidates"]
    result["skipped_locks"] = found["skipped_locks"]
    src = found["path"]
    if src is None:
        result.update(status="no_match",
                      message=f"No file matching '{sync_cfg['source_glob']}' found in {src_dir}")
        log.warning("Blotter sync: %s", result["message"])
        return result

    dest = dst_dir / src.name
    exists = dest.exists()
    result.update(source=str(src), source_name=src.name, source_mtime=_mtime_iso(src),
                  destination=str(dest), destination_existed=exists)

    if dry_run:
        result.update(status="dry_run", ok=True,
                      message=(f"Dry run: would copy {src.name} to {dest}"
                               + (" (destination exists; a backup would be made first)" if exists else "")))
        log.info("Blotter sync dry run: %s -> %s (exists=%s)", src, dest, exists)
        return result

    if exists and sync_cfg.get("require_overwrite_confirmation", True) and not confirm_overwrite:
        result.update(status="needs_confirmation",
                      message=f"{dest.name} already exists in the archive. Confirm to back it up and overwrite it.")
        log.info("Blotter sync: overwrite confirmation required for %s", dest)
        return result

    if not dst_dir.is_dir():
        result.update(status="error", message=f"Archive folder not found: {dst_dir}")
        log.error("Blotter sync: %s", result["message"])
        return result

    with tempfile.TemporaryDirectory(prefix="blotter_sync_") as td:
        readable = src
        try:
            with open(src, "rb") as fh:
                fh.read(1)
        except OSError as first:
            try:
                readable = _copy_source_to_temp(src, Path(td))
                log.warning("Blotter sync: source %s could not be opened directly (%s); using a temp copy", src, first)
            except OSError as second:
                result.update(status="error",
                              message=(f"Could not read the source blotter {src.name}. It may be locked by Excel or "
                                       f"OneDrive, and copying it to a temp file also failed: {second}"))
                log.error("Blotter sync: %s", result["message"])
                return result

        if exists:
            backup_dir = dst_dir / sync_cfg.get("backup_subdir", "_backup")
            try:
                backup_dir.mkdir(parents=True, exist_ok=True)
                stamp = dt.datetime.now().strftime(sync_cfg.get("backup_timestamp_format", "%Y%m%dT%H%M%S"))
                backup = backup_dir / f"{dest.name}.{stamp}.xlsm"
                n = 1
                while backup.exists():
                    backup = backup_dir / f"{dest.name}.{stamp}-{n}.xlsm"
                    n += 1
                shutil.copy2(dest, backup)
                result["backup"] = str(backup)
            except OSError as exc:
                result.update(status="error", message=f"Safety backup of {dest.name} failed; nothing was overwritten: {exc}")
                log.error("Blotter sync: %s", result["message"])
                return result

        try:
            _stage_and_replace(readable, dest)
        except OSError as exc:
            result.update(status="error", message=f"Copying {src.name} to {dest} failed: {exc}")
            log.error("Blotter sync: %s", result["message"])
            return result

    result.update(status="copied", ok=True, overwritten=exists,
                  message=(f"Copied {src.name} to {dest}"
                           + (f" (overwrote existing file; backup: {result['backup']})" if exists else "")))
    log.info("Blotter sync: copied %s (modified %s) -> %s; overwritten=%s; backup=%s",
             src, result["source_mtime"], dest, exists, result["backup"])
    return result
