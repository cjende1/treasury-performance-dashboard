"""Generate the SYNTHETIC sample inputs for the cash flow table.

    python -m cashflow_table.make_sample

All names, amounts and dates are made up. No Merck data is used.
Primary sample: forecast_snapshot_synthetic.csv (brief section 3 columns).
Secondary samples: Daily Master transaction list, wide and long exports.
"""
from __future__ import annotations

import csv
import datetime as dt
import json
import random
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "sample_inputs"
AS_OF = dt.date(2026, 12, 18)
CURRENT_VERSION = "Synthetic Cycle Dec 2026"
PRIOR_VERSION = "Synthetic Cycle Nov 2026"

# (Unique_ID, Cash_Item, Section, top_category, typical size, sign)
SNAP_LINES = [
    ("T2_collections", "Sample Customer Collections", "Operating Receipts", "Receipts", 180, +1),
    ("TI_collections", "Sample Customer Collections", "Operating Receipts", "Receipts", 120, +1),
    ("T2_vendor", "Sample Vendor Payments", "Operating Payments", "Vendor", 140, -1),
    ("TI_vendor", "Sample Vendor Payments", "Operating Payments", "Vendor", 70, -1),
    ("T2_payroll", "Sample Payroll & Benefits", "Operating Payments", "Payroll", 95, -1),
    ("T2_tax", "Sample Tax Payment", "Taxes", "Taxes", 60, -1),
    ("TI_tax_refund", "Sample Tax Refund", "Taxes", "Taxes", 45, +1),
    ("T2_dividend", "Sample Dividend", "Financing", "Dividends", 210, -1),
    ("T2_intercompany", "Sample Intercompany Transfer", "Intercompany", "Intercompany", 80, -1),
    ("TI_intercompany", "Sample Intercompany Transfer", "Intercompany", "Intercompany", 80, +1),
    ("TI_licensing", "Sample Licensing Receipt", "Investing", "Licensing", 55, +1),
    ("T2_capex", "Sample CapEx Payment", "Investing", "CapEx", 35, -1),
]
SNAP_COLS = ["Unique_ID", "Cash_Item", "Section", "Type_of_Account", "amount", "date", "year_month",
             "is_actual", "forecast_cutoff_date", "version_name", "is_subtotal", "top_category"]


def business_days(start: dt.date, end: dt.date):
    d = start
    while d <= end:
        if d.weekday() < 5:
            yield d
        d += dt.timedelta(days=1)


def gen_snapshot():
    rng = random.Random(20261218)
    days = list(business_days(dt.date(2026, 12, 1), dt.date(2027, 1, 15)))
    rows = []
    for version, cutoff, scale in ((PRIOR_VERSION, "2026-10-31", 0.9), (CURRENT_VERSION, "2026-11-30", 1.0)):
        for d in days:
            day_flows = []
            for uid, item, section, top, size, sign in SNAP_LINES:
                if "intercompany" not in uid and rng.random() < 0.45:
                    continue
                if uid == "TI_intercompany":
                    rng.random()
                    pair = [x for x in rows if x["Unique_ID"] == "T2_intercompany" and x["date"] == d.isoformat() and x["version_name"] == version]
                    if not pair:
                        continue
                elif uid == "T2_intercompany" and rng.random() < 0.45:
                    continue
                amt = round(sign * rng.uniform(0.15, 1.0) * size * scale, 1)
                if "intercompany" in uid:
                    # paired: Onshore outflow = Offshore inflow, so Consolidated intercompany = 0
                    amt = round((-1 if uid.startswith("T2_") else 1) * rng.uniform(0.15, 1.0) * 80 * scale, 1)
                    if uid.startswith("TI_"):
                        pair = [x for x in rows if x["Unique_ID"] == "T2_intercompany" and x["date"] == d.isoformat() and x["version_name"] == version]
                        if not pair:
                            continue
                        amt = -pair[0]["amount"]
                # actuals: days before the as-of date in the current version
                is_actual = d < AS_OF
                rows.append({"Unique_ID": uid, "Cash_Item": item, "Section": section, "Type_of_Account": "Flow",
                             "amount": amt, "date": d.isoformat(), "year_month": d.strftime("%Y-%m"),
                             "is_actual": is_actual, "forecast_cutoff_date": cutoff, "version_name": version,
                             "is_subtotal": False, "top_category": top})
                day_flows.append((uid, amt))
            # Summary rows (subtotals) - must never be added
            for acct in ("T2", "TI"):
                tot = round(sum(a for u, a in day_flows if u.startswith(acct + "_")), 1)
                rows.append({"Unique_ID": f"{acct}_net_cash_flow", "Cash_Item": "Sample Net Cash Flow", "Section": "Summary",
                             "Type_of_Account": "Summary", "amount": tot, "date": d.isoformat(),
                             "year_month": d.strftime("%Y-%m"), "is_actual": d < AS_OF, "forecast_cutoff_date": cutoff,
                             "version_name": version, "is_subtotal": True, "top_category": "Summary"})
                rows.append({"Unique_ID": f"{acct}_ending_cash", "Cash_Item": "Sample Ending Cash", "Section": "Summary",
                             "Type_of_Account": "Summary", "amount": 1000.0, "date": d.isoformat(),
                             "year_month": d.strftime("%Y-%m"), "is_actual": d < AS_OF, "forecast_cutoff_date": cutoff,
                             "version_name": version, "is_subtotal": True, "top_category": "Summary"})
            # Investment-like rows typed as Flow: must be caught by exclude_patterns
            for acct in ("T2", "TI"):
                base = round(rng.uniform(150, 600), 1)
                for item, section, amt in (("Sample CP Purchase", "Operating Payments", -base),
                                           ("Sample CP Maturity", "Operating Receipts", base),
                                           ("Sample MMF Subscription", "Operating Payments", -round(base / 2, 1)),
                                           ("Sample Sweep to Money Market Fund", "Operating Payments", -round(base / 4, 1)),
                                           ("Sample LVNAV Redemption", "Operating Receipts", round(base / 3, 1))):
                    rows.append({"Unique_ID": f"{acct}_flow_invest", "Cash_Item": item, "Section": section, "Type_of_Account": "Flow",
                                 "amount": amt, "date": d.isoformat(), "year_month": d.strftime("%Y-%m"),
                                 "is_actual": d < AS_OF, "forecast_cutoff_date": cutoff, "version_name": version,
                                 "is_subtotal": False, "top_category": section})
            # Investment rows (CP / fund rolls) - always excluded
            for acct in ("T2", "TI"):
                roll = round(rng.uniform(300, 900), 1)
                for item, amt in (("Sample CP Maturity Roll", roll), ("Sample CP Purchase", -roll),
                                  ("Sample Fund Subscription", -round(roll / 3, 1))):
                    rows.append({"Unique_ID": f"{acct}_investment", "Cash_Item": item, "Section": "Investments",
                                 "Type_of_Account": "Investment", "amount": amt, "date": d.isoformat(),
                                 "year_month": d.strftime("%Y-%m"), "is_actual": d < AS_OF, "forecast_cutoff_date": cutoff,
                                 "version_name": version, "is_subtotal": False, "top_category": "Investments"})
    with (OUT / "forecast_snapshot_synthetic.csv").open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=SNAP_COLS)
        w.writeheader()
        w.writerows(rows)
    return rows


def gen_transactions():
    """Secondary adapter sample: Daily Master 'Main' transaction list from row 19.
    B = Value_Date, I = Amount, K = Process_Status, L = Cash_Flow_Type, O = Desc.
    Column P holds a synthetic account code for the configurable account column demo."""
    rng = random.Random(7)
    grid = [["" for _ in range(16)] for _ in range(17)]
    grid[0][0] = "Date"
    header = ["" for _ in range(16)]
    header[1], header[8], header[10], header[11], header[14], header[15] = (
        "Value_Date", "Amount", "Process_Status", "Cash_Flow_Type", "Desc", "Account")
    grid.append(header)  # row 18
    for d in business_days(dt.date(2026, 12, 1), dt.date(2026, 12, 31)):
        for uid, item, section, top, size, sign in SNAP_LINES:
            if rng.random() < 0.5:
                continue
            row = ["" for _ in range(16)]
            row[1] = d.isoformat()
            row[8] = round(sign * rng.uniform(0.15, 1.0) * size, 1)
            row[10] = "Posted" if d < AS_OF else "Planned"
            row[11] = "Intercompany" if "intercompany" in uid else ("Inflow" if sign > 0 else "Outflow")
            row[14] = item
            row[15] = "4ZT2" if uid.startswith("T2_") else "4ZT1"
            grid.append(row)
    with (OUT / "daily_master_transactions_synthetic.csv").open("w", newline="", encoding="utf-8") as fh:
        csv.writer(fh).writerows(grid)


def monthly_forecast_payload():
    return {
        "meta": {"title": "Monthly Cash Flow Forecast (synthetic)", "current_cycle": "Dec 2026 Cycle (synthetic)",
                 "entities": ["Consolidated", "Onshore", "Offshore"], "synthetic": True,
                 "entity_labels": {"Consolidated": "Consolidated", "Onshore": "Onshore (SYN-A)", "Offshore": "Offshore (SYN-B)"}},
        "lines": [], "flow_keys": ["collections", "vendor"], "groups": {}, "current": {},
    }


def main():
    OUT.mkdir(exist_ok=True)
    gen_snapshot()
    gen_transactions()
    (OUT / "forecast_payload_monthly_only_synthetic.json").write_text(
        json.dumps(monthly_forecast_payload(), indent=1) + "\n", encoding="utf-8")
    print("wrote synthetic inputs to", OUT)


if __name__ == "__main__":
    main()
