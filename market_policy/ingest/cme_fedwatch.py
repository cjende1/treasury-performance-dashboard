"""Optional CME FedWatch End-of-Day API adapter (~$25/mo, OAuth2). Disabled by default."""

from __future__ import annotations

import json
import os
import urllib.parse
import urllib.request
from datetime import date
from pathlib import Path
from typing import Any, Dict, List, Optional

CONFIG_PATH = Path(__file__).resolve().parent.parent / "config" / "cme_fedwatch_config.json"


def load_cme_config(config_path: Optional[Path] = None) -> Dict[str, Any]:
    path = Path(config_path) if config_path else CONFIG_PATH
    return json.loads(path.read_text(encoding="utf-8"))


def parse_cme_fedwatch_response(raw: Dict[str, Any], as_of: Optional[str] = None) -> Dict[str, Any]:
    """Normalize a CME FedWatch EOD JSON payload into the standard market_policy policy shape."""
    as_of_str = as_of or raw.get("asOfDate") or raw.get("as_of") or date.today().isoformat()
    as_of_dt = date.fromisoformat(as_of_str)
    current_rate = float(raw.get("currentTargetMidPct") or raw.get("current_rate_pct") or 4.33)
    meetings: List[Dict[str, Any]] = []

    for item in raw.get("meetings", []):
        mdate = str(item.get("meetingDate") or item.get("meeting_date"))
        probs = item.get("probabilities") or {}
        p_cut = float(probs.get("cut", item.get("prob_cut_pct", 0.0)))
        p_hold = float(probs.get("hold", item.get("prob_hold_pct", 0.0)))
        p_hike = float(probs.get("hike", item.get("prob_hike_pct", 0.0)))
        if 0 < (p_cut + p_hold + p_hike) <= 1.05:
            p_cut, p_hold, p_hike = p_cut * 100.0, p_hold * 100.0, p_hike * 100.0
        imp_rate = float(item.get("impliedRatePct", item.get("implied_rate_pct", current_rate)))
        imp_chg = round((imp_rate - current_rate) * 100.0, 2)
        days_away = (date.fromisoformat(mdate) - as_of_dt).days
        meetings.append({
            "meeting_date": mdate,
            "days_away": days_away,
            "implied_rate_pct": round(imp_rate, 4),
            "prob_cut_pct": round(p_cut, 2),
            "prob_hold_pct": round(p_hold, 2),
            "prob_hike_pct": round(p_hike, 2),
            "implied_change_bps": imp_chg,
            "num_hikes_cuts": round(imp_chg / 25.0, 2),
        })

    meetings.sort(key=lambda m: m["meeting_date"])
    upcoming = [m for m in meetings if m["days_away"] >= 0]
    next_meeting = upcoming[0] if upcoming else (meetings[0] if meetings else None)

    return {
        "source": "cme_fedwatch_api",
        "as_of": as_of_str,
        "current_rate_pct": round(current_rate, 4),
        "next_meeting": next_meeting,
        "meetings": meetings,
        "warnings": [],
    }


def fetch_cme_fedwatch_eod(config_path: Optional[Path] = None) -> Dict[str, Any]:
    """Fetch end-of-day FOMC probabilities from CME FedWatch REST API (OAuth2).

    Disabled by default in cme_fedwatch_config.json. Set enabled=true and export
    CME_FEDWATCH_CLIENT_ID / CME_FEDWATCH_CLIENT_SECRET to activate.
    """
    cfg = load_cme_config(config_path)
    if not cfg.get("enabled", False):
        raise RuntimeError(
            "CME FedWatch API adapter is disabled by default. "
            "Set enabled=true in market_policy/config/cme_fedwatch_config.json and provide OAuth credentials."
        )
    client_id = os.environ.get(cfg.get("client_id_env", "CME_FEDWATCH_CLIENT_ID"), "").strip()
    client_secret = os.environ.get(cfg.get("client_secret_env", "CME_FEDWATCH_CLIENT_SECRET"), "").strip()
    if not client_id or not client_secret:
        raise RuntimeError(
            f"Missing CME FedWatch OAuth credentials in env vars "
            f"{cfg.get('client_id_env')} / {cfg.get('client_secret_env')}."
        )

    timeout = int(cfg.get("timeout_seconds", 15))
    token_data = urllib.parse.urlencode({
        "grant_type": "client_credentials",
        "client_id": client_id,
        "client_secret": client_secret,
    }).encode("utf-8")
    token_req = urllib.request.Request(
        cfg["token_url"],
        data=token_data,
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )
    with urllib.request.urlopen(token_req, timeout=timeout) as resp:
        token_json = json.loads(resp.read().decode("utf-8"))
    access_token = token_json["access_token"]

    url = cfg["api_base_url"].rstrip("/") + "/meetings/eod"
    api_req = urllib.request.Request(
        url,
        headers={"Authorization": f"Bearer {access_token}", "Accept": "application/json"},
        method="GET",
    )
    with urllib.request.urlopen(api_req, timeout=timeout) as resp:
        raw = json.loads(resp.read().decode("utf-8"))
    return parse_cme_fedwatch_response(raw)
