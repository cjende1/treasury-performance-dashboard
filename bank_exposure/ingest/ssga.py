"""State Street USD Liquidity LVNAV Fund - 'Fund Sector Allocation' table on the public fund page."""

from __future__ import annotations

import html
import re
from typing import Dict, Optional, Tuple

from .common import num, parse_date_any

FUND_ID = "state_street_usd_lvnav"
URL = (
    "https://www.ssga.com/fi/en_gb/institutional/cash/"
    "state-street-usd-liquidity-lvnav-fund-premier-shares-ie00bbt33n09"
)


def _strip_tags(s: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", " ", s)).strip()


def parse_sector_page(text: str) -> Tuple[Optional[str], Dict[str, float]]:
    i = text.find("Fund Sector Allocation")
    if i < 0:
        raise ValueError("State Street page: 'Fund Sector Allocation' section not found")
    seg = text[i:i + 20000]
    m = re.search(r'class="date">\s*as of\s*([^<]+)<', seg)
    as_of = parse_date_any(m.group(1)) if m else None
    sectors: Dict[str, float] = {}
    body = re.search(r"<tbody>(.*?)</tbody>", seg, flags=re.S)
    if body:
        for tr in re.findall(r"<tr>(.*?)</tr>", body.group(1), flags=re.S):
            cells = [_strip_tags(c) for c in re.findall(r"<td[^>]*>(.*?)</td>", tr, flags=re.S)]
            if len(cells) >= 2 and cells[1].endswith("%"):
                sectors[cells[0]] = num(cells[1])
    if not sectors:
        raise ValueError("State Street page: sector table not parsed")
    return as_of, sectors
