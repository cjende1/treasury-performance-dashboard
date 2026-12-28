#!/usr/bin/env python3
"""Regenerate bank_exposure/sample_bank_exposure.json from the SYNTHETIC sample inputs and the
public fund look-through percentages in data/fund_bank_pct.json.

    python -m bank_exposure.make_sample
"""

from __future__ import annotations

import csv
import json
from pathlib import Path

from .build_payload import SAMPLE_PATH, build_bank_exposure_payload, validate_payload

HERE = Path(__file__).resolve().parent
INPUTS = HERE / "sample_inputs"


def read_csv(name):
    with (INPUTS / name).open(encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh))


def sample_limits():
    """limits.json with the SYNTHETIC Bank Allocation sample (CSV, same grid layout as the workbook)."""
    import json
    cfg = json.loads((HERE / "config" / "limits.json").read_text(encoding="utf-8"))
    cfg["direct_bank_limits_source"] = str(INPUTS / "bank_allocation_synthetic.csv")
    return cfg


def build_sample():
    return build_bank_exposure_payload(
        portfolio_manager=read_csv("portfolio_manager_synthetic.csv"),
        fund_balances=read_csv("blotter_fund_balances_synthetic.csv"),
        as_of="2026-12-18",
        synthetic=True,
        limits=sample_limits(),
    )


def main() -> int:
    payload = build_sample()
    SAMPLE_PATH.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Wrote {SAMPLE_PATH}; validate_payload -> {validate_payload(payload)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
