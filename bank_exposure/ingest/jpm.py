"""JPMorgan Liquidity Funds - USD Liquidity LVNAV Fund - sector breakdown on the public '.md' fund page."""

from __future__ import annotations

import re
from typing import Dict, Optional, Tuple

from .common import parse_date_any

FUND_ID = "jpm_usd_lvnav"
URL = (
    "https://am.jpmorgan.com/ch/en/asset-management/adv/products/"
    "jpm-usd-liquidity-lvnav-w-acc-lu1873131988.md"
)


def parse_sector_page(text: str) -> Tuple[Optional[str], Dict[str, float]]:
    m = re.search(r"Sector breakdown\s*_?As of\s*([\d.]+)[^\n]*\n(.*?)(?:\n\s*\n|###|\Z)", text, flags=re.S | re.I)
    if not m:
        raise ValueError("JPM page: sector breakdown table not found (expected the .md page format)")
    as_of = parse_date_any(m.group(1))
    sectors: Dict[str, float] = {}
    for line in m.group(2).splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) >= 2 and cells[0].lower() not in ("sector", "total") and not set(cells[0]) <= set("-: "):
            val = cells[1].replace("%", "").strip().replace(",", ".")
            try:
                sectors[cells[0]] = float(val)
            except ValueError:
                continue
    if not sectors:
        raise ValueError("JPM page: sector table empty")
    return as_of, sectors
