"""Direct-holding classification (bank / non-bank / fund / abcp) and industry display buckets.

Order of precedence for a direct CP holding:
1. ``cp_issuer_map.csv`` row with ``is_override = Y`` matching Ticker, or FullPCname / parent name
   -> source ``override``
2. Bloomberg ``Industry Subgroup`` rule, then ``Industry Group`` rule (``bbg_industry_rules.csv``)
   -> source ``BBG``
3. ``cp_issuer_map.csv`` fallback row (is_override = N) -> source ``override`` (map fallback)
4. otherwise -> ``unmapped`` (listed in the payload; not counted as bank)

Industry groups with no explicit rule but a non-blank Bloomberg value are treated as corporates
(classification non_bank, bucket = the Bloomberg Industry Group name) with source ``BBG``.
"""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Any, Dict, List, Optional

from ..ingest.common import clean_str, norm_key

HERE = Path(__file__).resolve().parent
FUND_OVERRIDES_PATH = HERE / "issuer_overrides.csv"
CP_ISSUER_MAP_PATH = HERE / "cp_issuer_map.csv"
BBG_RULES_PATH = HERE / "bbg_industry_rules.csv"

BUCKET_BANKS = "Banks"
BUCKET_DIVFIN = "Diversified Financials"
BUCKET_SAS = "Sovereign / Agency / Supranational"
BUCKET_MMF = "Money Market Funds"
BUCKET_ABCP = "Asset-Backed CP"
BUCKET_CORP = "Corporates"
BUCKET_UNMAPPED = "Unmapped"


def _read_csv(path: Path) -> List[Dict[str, str]]:
    if not path or not Path(path).exists():
        return []
    with Path(path).open(encoding="utf-8-sig", newline="") as fh:
        return [{k: (v or "").strip() for k, v in row.items() if k} for row in csv.DictReader(fh)]


def load_fund_issuer_overrides(path: Path = FUND_OVERRIDES_PATH) -> List[Dict[str, str]]:
    """Fund look-through overrides: issuer-name fragments -> non_bank (agencies, supras, ...)."""
    return [r for r in _read_csv(path) if r.get("match")]


def _truthy(v: str) -> bool:
    return clean_str(v).upper() in ("Y", "YES", "TRUE", "1", "OVERRIDE")


class Classifier:
    def __init__(self, cp_issuer_map: Any = None, bbg_rules: Any = None):
        """cp_issuer_map / bbg_rules: path, or list of dict rows, or None for the bundled CSVs."""
        self.map_rows = self._rows(cp_issuer_map, CP_ISSUER_MAP_PATH)
        self.rules = self._rows(bbg_rules, BBG_RULES_PATH)
        self.by_ticker: Dict[str, Dict[str, str]] = {}
        self.by_parent: Dict[str, Dict[str, str]] = {}
        for r in self.map_rows:
            if r.get("ticker"):
                self.by_ticker[norm_key(r["ticker"])] = r
            for k in ("parent_name", "issuer_name"):
                if r.get(k):
                    self.by_parent.setdefault(norm_key(r[k]), r)

    @staticmethod
    def _rows(src: Any, default: Path) -> List[Dict[str, str]]:
        if src is None:
            return _read_csv(default)
        if isinstance(src, (str, Path)):
            return _read_csv(Path(src))
        if hasattr(src, "to_dict"):
            return [{k: clean_str(v) for k, v in r.items()} for r in src.to_dict(orient="records")]
        return [{k: clean_str(v) for k, v in r.items()} for r in src]

    # ------------------------------------------------------------------ lookups
    def map_lookup(self, ticker: str, parent: str, issuer: str = "") -> Optional[Dict[str, str]]:
        for key, table in ((norm_key(ticker), self.by_ticker), (norm_key(parent), self.by_parent),
                           (norm_key(issuer), self.by_parent)):
            if key and key in table:
                return table[key]
        # parent substring match (e.g. 'Synthetic Bank A' vs 'SYNTHETIC BANK A NA')
        pk = norm_key(parent)
        if pk:
            for k, r in self.by_parent.items():
                if k and (k in pk or pk in k):
                    return r
        return None

    def rule_lookup(self, field: str, value: str) -> Optional[Dict[str, str]]:
        vk = norm_key(value)
        if not vk:
            return None
        for r in self.rules:
            if r.get("field") == field and norm_key(r.get("pattern")) and norm_key(r.get("pattern")) in vk:
                return r
        return None

    @staticmethod
    def _bucket_from_map(r: Dict[str, str]) -> str:
        if r.get("industry_bucket"):
            return r["industry_bucket"]
        return BUCKET_BANKS if r.get("classification") == "bank" else BUCKET_CORP

    def _corporate_bucket(self, group: str) -> str:
        return group.strip() if group.strip() else BUCKET_CORP

    # ------------------------------------------------------------------ main
    def classify(self, ticker: str = "", parent: str = "", issuer: str = "",
                 industry_group: str = "", industry_subgroup: str = "") -> Dict[str, str]:
        m = self.map_lookup(ticker, parent, issuer)
        if m and _truthy(m.get("is_override", "")):
            return {"classification": m.get("classification") or "non_bank", "industry_bucket": self._bucket_from_map(m),
                    "source": "override", "detail": "cp_issuer_map override"}
        for field, value in (("industry_subgroup", industry_subgroup), ("industry_group", industry_group)):
            rule = self.rule_lookup(field, value)
            if rule:
                cls = rule.get("classification") or "non_bank"
                bucket = rule.get("industry_bucket") or (BUCKET_BANKS if cls == "bank" else self._corporate_bucket(industry_group))
                return {"classification": cls, "industry_bucket": bucket, "source": "BBG",
                        "detail": f"{field}={value}"}
        if clean_str(industry_group):
            return {"classification": "non_bank", "industry_bucket": self._corporate_bucket(industry_group),
                    "source": "BBG", "detail": f"industry_group={industry_group} (no rule: treated as corporate)"}
        if m:
            return {"classification": m.get("classification") or "non_bank", "industry_bucket": self._bucket_from_map(m),
                    "source": "override", "detail": "cp_issuer_map fallback (Industry Group blank)"}
        return {"classification": "unmapped", "industry_bucket": BUCKET_UNMAPPED, "source": "unmapped",
                "detail": "no Bloomberg industry and no cp_issuer_map row"}
