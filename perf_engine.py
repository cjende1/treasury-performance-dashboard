#!/usr/bin/env python3
"""
Treasury Performance Engine — OPTIONAL reference implementation (Clearwater Analytics Methodology)

NOTE: This engine is optional. If you already have your own Python calculation
engine (for example one that reads blotters from a shared drive), keep it and simply
map its output to the JSON contract in DATA_CONTRACT.md. Use this file only as a
reference for the Clearwater-style methodology and the payload shape.
-----------------------------------------------------------------------
- Straight-line CP discount amortization on every calendar day (Trade_Date <= t < Maturity_Date)
- MMFs (4ZT2, K11:N15) and LVNAVs (4ZT1, K16:N19) carried forward across weekends & holidays
  with 360-day equivalent rates (Rate_365 * 360 / 365)
- Benchmark: NY Fed SOFR minus 5 bps (Act/360), carried forward across weekends & holidays
- Daily Time-Weighted Return (TWR) geometrically linked across Monthly, Quarterly, and Full-Year periods
"""

from __future__ import annotations

import csv
import datetime as dt
import glob
import json
import os
import re
from collections import defaultdict
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

import openpyxl

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
BLOTTER_DIR_DEFAULT = os.environ.get("TREASURY_BLOTTER_DIR", os.path.join(BASE_DIR, "blotters"))
SOFR_CSV_DEFAULT = os.environ.get("TREASURY_SOFR_CSV", os.path.join(BASE_DIR, "sofr_rates.csv"))
OUTPUT_JSON_DEFAULT = os.environ.get("TREASURY_OUTPUT_JSON", os.path.join(BASE_DIR, "perf_data.json"))

DASHBOARD_META_DEFAULT = {
    "title": "Treasury — 2026 Performance Desk",
    "subtitle": "Clearwater Methodology · Straight-Line CP Amortization · 360-Day Equivalent MMF/LVNAV Rates · Daily TWR",
    "benchmark_label": "SOFR - 5 bps",
}

SLICES = [
    "combined",
    "onshore",
    "offshore",
    "4zt2_cp",
    "4zt2_mmf",
    "4zt1_cp",
    "4zt1_lvnav",
    "all_cp",
    "all_mmf_lvnav",
]

SLICE_LABELS = {
    "combined": "Combined Total",
    "onshore": "Onshore (4ZT2)",
    "offshore": "Offshore (4ZT1)",
    "4zt2_cp": "4ZT2 Commercial Paper",
    "4zt2_mmf": "4ZT2 MMFs",
    "4zt1_cp": "4ZT1 Commercial Paper",
    "4zt1_lvnav": "4ZT1 LVNAVs",
    "all_cp": "All Commercial Paper",
    "all_mmf_lvnav": "All MMFs & LVNAVs",
}


@dataclass
class CPTrade:
    trade_date: dt.date
    maturity_date: dt.date
    entity: str  # "4ZT2" or "4ZT1"
    ticker: str
    dealer: str
    cost: float
    discount_rate: float
    total_days: int
    face: float
    daily_accretion: float
    initial_book_yield_360: float


def _to_date(val: Any) -> Optional[dt.date]:
    if val is None:
        return None
    if isinstance(val, dt.datetime):
        return val.date()
    if isinstance(val, dt.date):
        return val
    if isinstance(val, str):
        s = val.strip()
        for fmt in ("%Y-%m-%d", "%m/%d/%Y", "%m/%d/%y"):
            try:
                return dt.datetime.strptime(s, fmt).date()
            except ValueError:
                continue
    return None


def load_sofr(sofr_csv: str = SOFR_CSV_DEFAULT) -> Tuple[Dict[dt.date, float], Dict[dt.date, float], Dict[str, Any]]:
    sofr_map: Dict[dt.date, float] = {}
    bench_map: Dict[dt.date, float] = {}
    first_pub: Optional[str] = None
    last_pub: Optional[str] = None
    last_pub_rate: Optional[float] = None
    pub_count = 0

    with open(sofr_csv, "r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            d = dt.date.fromisoformat(row["date"])
            s_pct = float(row["sofr_pct"])
            b_pct = float(row["sofr_minus_5_pct"])
            sofr_map[d] = s_pct / 100.0
            bench_map[d] = b_pct / 100.0
            if row.get("is_carried_forward", "").lower() == "false":
                pub_count += 1
                if first_pub is None:
                    first_pub = row["date"]
                last_pub = row["date"]
                last_pub_rate = s_pct

    meta = {
        "source": "Federal Reserve Bank of New York Markets Data API (SOFR)",
        "first_published_date_in_window": first_pub,
        "last_published_date": last_pub,
        "last_published_sofr_pct": last_pub_rate,
        "last_published_bench_pct": round(last_pub_rate - 0.05, 4) if last_pub_rate is not None else None,
        "published_observations_in_window": pub_count,
        "benchmark_definition": "SOFR - 5 bps (Act/360), carried forward over weekends, holidays, and post-last-published Dec 2026 days",
    }
    return sofr_map, bench_map, meta


def parse_blotter_year_month(filepath: str) -> Tuple[int, int]:
    base = os.path.basename(filepath)
    m = re.search(r"\((\d{2})\.(\d{4})", base)
    if not m:
        raise ValueError(f"Cannot parse MM.YYYY from filename: {base}")
    return int(m.group(2)), int(m.group(1))


def load_blotters(blotter_dir: str = BLOTTER_DIR_DEFAULT) -> Tuple[
    Dict[dt.date, Dict[str, List[Tuple[str, str, float, float]]]],
    List[CPTrade],
    Dict[str, Any],
]:
    files = glob.glob(os.path.join(blotter_dir, "Trading Blotter (*.xlsx"))
    files.sort(key=parse_blotter_year_month)
    if not files:
        raise FileNotFoundError(f"No trading blotter xlsx files found in {blotter_dir}")

    mmf_by_date: Dict[dt.date, Dict[str, List[Tuple[str, str, float, float]]]] = {}
    cp_trades: List[CPTrade] = []
    sheet_count = 0

    for fp in files:
        year, month = parse_blotter_year_month(fp)
        wb = openpyxl.load_workbook(fp, data_only=True, read_only=True)
        for sname in wb.sheetnames:
            if not re.fullmatch(r"\d{4}", sname):
                continue
            sm = int(sname[:2])
            sd = int(sname[2:])
            sdate = dt.date(year, sm, sd)
            ws = wb[sname]
            sheet_count += 1

            rows_mmf_4zt2: List[Tuple[str, str, float, float]] = []
            rows_lvnav_4zt1: List[Tuple[str, str, float, float]] = []

            for r_idx, row in enumerate(ws.iter_rows(min_row=11, max_row=66, min_col=4, max_col=14, values_only=True), start=11):
                if 11 <= r_idx <= 19:
                    fund_name = row[7]
                    cusip = row[8]
                    bal = row[9]
                    rate = row[10]
                    if fund_name is not None and bal is not None and rate is not None:
                        entry = (str(fund_name).strip(), str(cusip or "").strip(), float(bal), float(rate))
                        if r_idx <= 15:
                            rows_mmf_4zt2.append(entry)
                        else:
                            rows_lvnav_4zt1.append(entry)
                elif 27 <= r_idx <= 66:
                    tdate = _to_date(row[0])
                    ttype = row[1]
                    ticker = row[2]
                    mdate = _to_date(row[3])
                    amt_4zt2 = row[4]
                    amt_4zt1 = row[5]
                    dealer = row[6]
                    rate = row[7]
                    if tdate is None or mdate is None or ticker is None or rate is None:
                        continue
                    if ttype is not None and str(ttype).strip().upper() != "CP":
                        continue
                    total_days = (mdate - tdate).days
                    if total_days <= 0:
                        continue
                    disc_rate = float(rate)
                    for ent, amt in (("4ZT2", amt_4zt2), ("4ZT1", amt_4zt1)):
                        if amt is not None and abs(float(amt)) > 0:
                            cost = abs(float(amt))
                            face = cost / (1.0 - disc_rate * total_days / 360.0)
                            daily_acc = (face - cost) / total_days
                            init_by = (daily_acc / cost) * 360.0
                            cp_trades.append(
                                CPTrade(
                                    trade_date=tdate,
                                    maturity_date=mdate,
                                    entity=ent,
                                    ticker=str(ticker).strip(),
                                    dealer=str(dealer or "").strip(),
                                    cost=cost,
                                    discount_rate=disc_rate,
                                    total_days=total_days,
                                    face=face,
                                    daily_accretion=daily_acc,
                                    initial_book_yield_360=init_by,
                                )
                            )

            mmf_by_date[sdate] = {
                "4ZT2": rows_mmf_4zt2,
                "4ZT1": rows_lvnav_4zt1,
            }
        wb.close()

    meta = {
        "blotter_files": len(files),
        "blotter_sheets": sheet_count,
        "total_cp_trades_ingested": len(cp_trades),
        "cp_trades_2026": sum(1 for t in cp_trades if t.trade_date.year == 2026),
        "cp_trades_2025_carry_into_2026": sum(
            1 for t in cp_trades if t.trade_date.year == 2025 and t.maturity_date > dt.date(2026, 1, 1)
        ),
    }
    return mmf_by_date, cp_trades, meta


def aggregate_period(daily_rows: List[Dict[str, float]]) -> Dict[str, Any]:
    n = len(daily_rows)
    if n == 0:
        return {}
    sum_bv = sum(r["bv"] for r in daily_rows)
    sum_inc = sum(r["inc"] for r in daily_rows)
    sum_bench_inc = sum(r["bench_inc"] for r in daily_rows)
    sum_bv_wam = sum(r["bv_wam"] for r in daily_rows)

    avg_bv = sum_bv / n
    dollar_alpha = sum_inc - sum_bench_inc
    wtd_by = (sum_inc / sum_bv) * 360.0 if sum_bv > 0 else 0.0
    sofr_m5 = (sum_bench_inc / sum_bv) * 360.0 if sum_bv > 0 else 0.0
    spread_bps = (wtd_by - sofr_m5) * 10000.0
    wam = (sum_bv_wam / sum_bv) if sum_bv > 0 else 0.0

    port_factor = 1.0
    bench_factor = 1.0
    for r in daily_rows:
        port_factor *= 1.0 + r["ret"]
        bench_factor *= 1.0 + r["bench_ret"]

    cum_twr = port_factor - 1.0
    bench_cum_twr = bench_factor - 1.0
    ann_twr = (port_factor ** (365.0 / n)) - 1.0
    bench_ann_twr = (bench_factor ** (365.0 / n)) - 1.0
    twr_spread_bps = (ann_twr - bench_ann_twr) * 10000.0

    return {
        "days": n,
        "avg_book_value": round(avg_bv, 2),
        "total_income": round(sum_inc, 2),
        "bench_income": round(sum_bench_inc, 2),
        "dollar_alpha": round(dollar_alpha, 2),
        "wtd_book_yield_360": round(wtd_by, 6),
        "sofr_minus_5": round(sofr_m5, 6),
        "spread_bps": round(spread_bps, 2),
        "cum_twr": round(cum_twr, 6),
        "ann_twr": round(ann_twr, 6),
        "bench_cum_twr": round(bench_cum_twr, 6),
        "bench_ann_twr": round(bench_ann_twr, 6),
        "twr_spread_bps": round(twr_spread_bps, 2),
        "wam_days": round(wam, 2),
    }


def tenor_bucket(days: int) -> str:
    if days <= 3:
        return "O/N (1-3d)"
    if days <= 10:
        return "1W (4-10d)"
    if days <= 20:
        return "2W (11-20d)"
    if days <= 45:
        return "1M (21-45d)"
    return "2-3M (>45d)"


def compute_performance(
    blotter_dir: str = BLOTTER_DIR_DEFAULT,
    sofr_csv: str = SOFR_CSV_DEFAULT,
) -> Dict[str, Any]:
    sofr_map, bench_map, sofr_meta = load_sofr(sofr_csv)
    mmf_by_date, cp_trades, blotter_meta = load_blotters(blotter_dir)

    sorted_mmf_dates = sorted(mmf_by_date.keys())

    start_2026 = dt.date(2026, 1, 1)
    end_2026 = dt.date(2026, 12, 31)
    n_days_2026 = (end_2026 - start_2026).days + 1  # 365

    atomic_names = ("4zt2_cp", "4zt2_mmf", "4zt1_cp", "4zt1_lvnav")
    atomic_bv = {k: [0.0] * n_days_2026 for k in atomic_names}
    atomic_inc = {k: [0.0] * n_days_2026 for k in atomic_names}
    atomic_bv_wam = {k: [0.0] * n_days_2026 for k in atomic_names}

    # 1. Accumulate CP trades across 2026 calendar days
    for tr in cp_trades:
        if tr.maturity_date <= start_2026 or tr.trade_date > end_2026:
            continue
        sleeve = "4zt2_cp" if tr.entity == "4ZT2" else "4zt1_cp"
        d_start = max(tr.trade_date, start_2026)
        d_end = min(tr.maturity_date - dt.timedelta(days=1), end_2026)
        idx0 = (d_start - start_2026).days
        idx1 = (d_end - start_2026).days
        elapsed0 = (d_start - tr.trade_date).days
        rem0 = (tr.maturity_date - d_start).days
        acc = tr.daily_accretion
        bv_arr = atomic_bv[sleeve]
        inc_arr = atomic_inc[sleeve]
        wam_arr = atomic_bv_wam[sleeve]
        for offset in range(idx1 - idx0 + 1):
            idx = idx0 + offset
            bv = tr.cost + acc * (elapsed0 + offset)
            rem = rem0 - offset
            bv_arr[idx] += bv
            inc_arr[idx] += acc
            wam_arr[idx] += bv * rem

    # 2. Accumulate MMFs & LVNAVs with calendar-day carry forward
    mmf_ptr = 0
    latest_mmf: Optional[Dict[str, List[Tuple[str, str, float, float]]]] = None
    fund_totals_2026: Dict[str, Dict[str, float]] = defaultdict(lambda: {"bv_sum": 0.0, "inc_sum": 0.0, "days": 0.0})

    for i in range(n_days_2026):
        d = start_2026 + dt.timedelta(days=i)
        while mmf_ptr < len(sorted_mmf_dates) and sorted_mmf_dates[mmf_ptr] <= d:
            latest_mmf = mmf_by_date[sorted_mmf_dates[mmf_ptr]]
            mmf_ptr += 1
        assert latest_mmf is not None, f"No MMF data available on or before {d}"

        for fund_name, _cusip, bal, rate_365 in latest_mmf["4ZT2"]:
            inc = bal * rate_365 / 365.0
            atomic_bv["4zt2_mmf"][i] += bal
            atomic_inc["4zt2_mmf"][i] += inc
            atomic_bv_wam["4zt2_mmf"][i] += bal * 1.0
            ft = fund_totals_2026[f"4ZT2|{fund_name}"]
            ft["bv_sum"] += bal
            ft["inc_sum"] += inc
            ft["days"] += 1.0

        for fund_name, _cusip, bal, rate_365 in latest_mmf["4ZT1"]:
            inc = bal * rate_365 / 365.0
            atomic_bv["4zt1_lvnav"][i] += bal
            atomic_inc["4zt1_lvnav"][i] += inc
            atomic_bv_wam["4zt1_lvnav"][i] += bal * 1.0
            ft = fund_totals_2026[f"4ZT1|{fund_name}"]
            ft["bv_sum"] += bal
            ft["inc_sum"] += inc
            ft["days"] += 1.0

    # 3. Build daily rows for all 9 slices
    slice_components = {
        "combined": ("4zt2_cp", "4zt2_mmf", "4zt1_cp", "4zt1_lvnav"),
        "onshore": ("4zt2_cp", "4zt2_mmf"),
        "offshore": ("4zt1_cp", "4zt1_lvnav"),
        "4zt2_cp": ("4zt2_cp",),
        "4zt2_mmf": ("4zt2_mmf",),
        "4zt1_cp": ("4zt1_cp",),
        "4zt1_lvnav": ("4zt1_lvnav",),
        "all_cp": ("4zt2_cp", "4zt1_cp"),
        "all_mmf_lvnav": ("4zt2_mmf", "4zt1_lvnav"),
    }

    daily_by_slice: Dict[str, List[Dict[str, Any]]] = {s: [] for s in SLICES}
    dates_iso: List[str] = []
    sofr_daily_pct: List[float] = []
    bench_daily_pct: List[float] = []

    for i in range(n_days_2026):
        d = start_2026 + dt.timedelta(days=i)
        d_iso = d.isoformat()
        dates_iso.append(d_iso)
        sofr_r = sofr_map[d]
        bench_r = bench_map[d]
        sofr_daily_pct.append(round(sofr_r * 100.0, 4))
        bench_daily_pct.append(round(bench_r * 100.0, 4))
        bench_ret = bench_r / 360.0

        for s in SLICES:
            comps = slice_components[s]
            bv = sum(atomic_bv[c][i] for c in comps)
            inc = sum(atomic_inc[c][i] for c in comps)
            bv_wam = sum(atomic_bv_wam[c][i] for c in comps)
            bench_inc = bv * bench_r / 360.0
            ret = (inc / bv) if bv > 0 else 0.0
            daily_by_slice[s].append(
                {
                    "date": d_iso,
                    "month": d.month,
                    "quarter": (d.month - 1) // 3 + 1,
                    "bv": bv,
                    "inc": inc,
                    "bench_inc": bench_inc,
                    "bv_wam": bv_wam,
                    "ret": ret,
                    "bench_ret": bench_ret,
                }
            )

    # 4. Aggregate Full-Year, Quarterly, Monthly, and compact Daily series per slice
    summary_by_slice: Dict[str, Any] = {}
    monthly_by_slice: Dict[str, List[Dict[str, Any]]] = {}
    quarterly_by_slice: Dict[str, List[Dict[str, Any]]] = {}
    daily_series_by_slice: Dict[str, Dict[str, List[float]]] = {}

    month_labels = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]

    for s in SLICES:
        rows = daily_by_slice[s]
        summary_by_slice[s] = aggregate_period(rows)

        m_list = []
        for m in range(1, 13):
            m_rows = [r for r in rows if r["month"] == m]
            agg = aggregate_period(m_rows)
            agg["month"] = f"2026-{m:02d}"
            agg["label"] = month_labels[m - 1]
            m_list.append(agg)
        monthly_by_slice[s] = m_list

        q_list = []
        for q in range(1, 5):
            q_rows = [r for r in rows if r["quarter"] == q]
            agg = aggregate_period(q_rows)
            agg["quarter"] = f"Q{q} 2026"
            q_list.append(agg)
        quarterly_by_slice[s] = q_list

        cum_p = 1.0
        cum_b = 1.0
        arr_bv: List[float] = []
        arr_by_pct: List[float] = []
        arr_spread_bps: List[float] = []
        arr_cum_twr_pct: List[float] = []
        arr_bench_cum_pct: List[float] = []
        arr_alpha_cum: List[float] = []
        alpha_run = 0.0

        for r in rows:
            cum_p *= 1.0 + r["ret"]
            cum_b *= 1.0 + r["bench_ret"]
            by_360 = r["ret"] * 360.0
            bench_360 = r["bench_ret"] * 360.0
            alpha_run += r["inc"] - r["bench_inc"]
            arr_bv.append(round(r["bv"] / 1e6, 2))
            arr_by_pct.append(round(by_360 * 100.0, 4))
            arr_spread_bps.append(round((by_360 - bench_360) * 10000.0, 2))
            arr_cum_twr_pct.append(round((cum_p - 1.0) * 100.0, 4))
            arr_bench_cum_pct.append(round((cum_b - 1.0) * 100.0, 4))
            arr_alpha_cum.append(round(alpha_run, 2))

        daily_series_by_slice[s] = {
            "bv_m": arr_bv,
            "book_yield_pct": arr_by_pct,
            "spread_bps": arr_spread_bps,
            "cum_twr_pct": arr_cum_twr_pct,
            "bench_cum_twr_pct": arr_bench_cum_pct,
            "cum_alpha": arr_alpha_cum,
        }

    # 5. 2026 CP Execution Analytics (trades executed in 2026)
    cp_2026 = [t for t in cp_trades if t.trade_date.year == 2026]

    def agg_cp_group(trades_list: List[CPTrade], key_fn) -> List[Dict[str, Any]]:
        buckets: Dict[str, List[CPTrade]] = defaultdict(list)
        for t in trades_list:
            buckets[key_fn(t)].append(t)
        out = []
        for k, grp in buckets.items():
            total_cost = sum(t.cost for t in grp)
            w_by = sum(t.cost * t.initial_book_yield_360 for t in grp) / total_cost
            w_bench = sum(t.cost * bench_map[t.trade_date] for t in grp) / total_cost
            w_spread_bps = (w_by - w_bench) * 10000.0
            w_tenor = sum(t.cost * t.total_days for t in grp) / total_cost
            inc_2026 = 0.0
            for t in grp:
                d0 = max(t.trade_date, start_2026)
                d1 = min(t.maturity_date, dt.date(2027, 1, 1))
                if d1 > d0:
                    inc_2026 += t.daily_accretion * (d1 - d0).days
            out.append(
                {
                    "key": k,
                    "trade_count": len(grp),
                    "total_cost": round(total_cost, 2),
                    "total_cost_b": round(total_cost / 1e9, 3),
                    "avg_book_yield_360": round(w_by, 6),
                    "avg_book_yield_pct": round(w_by * 100.0, 3),
                    "avg_bench_pct": round(w_bench * 100.0, 3),
                    "avg_spread_bps": round(w_spread_bps, 2),
                    "avg_tenor_days": round(w_tenor, 1),
                    "income_2026": round(inc_2026, 2),
                }
            )
        return out

    tenor_order = ["O/N (1-3d)", "1W (4-10d)", "2W (11-20d)", "1M (21-45d)", "2-3M (>45d)"]
    by_tenor = agg_cp_group(cp_2026, lambda t: tenor_bucket(t.total_days))
    by_tenor.sort(key=lambda x: tenor_order.index(x["key"]) if x["key"] in tenor_order else 99)

    by_dealer = agg_cp_group(cp_2026, lambda t: t.dealer)
    by_dealer.sort(key=lambda x: x["total_cost"], reverse=True)

    by_issuer = agg_cp_group(cp_2026, lambda t: t.ticker)
    by_issuer.sort(key=lambda x: x["total_cost"], reverse=True)

    fund_summary = []
    for fk, vals in sorted(fund_totals_2026.items()):
        ent, fname = fk.split("|", 1)
        avg_b = vals["bv_sum"] / vals["days"]
        by_360 = (vals["inc_sum"] / vals["bv_sum"]) * 360.0 if vals["bv_sum"] > 0 else 0.0
        fund_summary.append(
            {
                "entity": ent,
                "fund": fname,
                "avg_balance": round(avg_b, 2),
                "total_income": round(vals["inc_sum"], 2),
                "wtd_yield_360_pct": round(by_360 * 100.0, 3),
            }
        )

    # 6. Sanity checks
    c_bv = summary_by_slice["combined"]["avg_book_value"]
    o_bv = summary_by_slice["onshore"]["avg_book_value"] + summary_by_slice["offshore"]["avg_book_value"]
    c_inc = summary_by_slice["combined"]["total_income"]
    o_inc = summary_by_slice["onshore"]["total_income"] + summary_by_slice["offshore"]["total_income"]
    c_alpha = summary_by_slice["combined"]["dollar_alpha"]
    o_alpha = summary_by_slice["onshore"]["dollar_alpha"] + summary_by_slice["offshore"]["dollar_alpha"]

    assert abs(c_bv - o_bv) < 1.0, f"BV tie-out failed: {c_bv} vs {o_bv}"
    assert abs(c_inc - o_inc) < 1.0, f"Income tie-out failed: {c_inc} vs {o_inc}"
    assert abs(c_alpha - o_alpha) < 1.0, f"Alpha tie-out failed: {c_alpha} vs {o_alpha}"

    result = {
        "meta": dict(DASHBOARD_META_DEFAULT),
        "metadata": {
            "generated_at": dt.datetime.now().isoformat(timespec="seconds"),
            "period": "2026-01-01 to 2026-12-31",
            "methodology": "Clearwater Analytics (Straight-line CP amortization, 360-day equivalent MMF/LVNAV rates, calendar-day carry, Daily TWR)",
            "sofr": sofr_meta,
            "blotters": blotter_meta,
            "slice_labels": SLICE_LABELS,
        },
        "dates": dates_iso,
        "sofr_daily_pct": sofr_daily_pct,
        "bench_daily_pct": bench_daily_pct,
        "summary": summary_by_slice,
        "monthly": monthly_by_slice,
        "quarterly": quarterly_by_slice,
        "daily": daily_series_by_slice,
        "cp_analytics": {
            "by_tenor": by_tenor,
            "by_dealer": by_dealer,
            "by_issuer": by_issuer[:14],
        },
        "fund_summary": fund_summary,
    }

    raw_json = json.dumps(result, allow_nan=False)
    assert "NaN" not in raw_json and "Infinity" not in raw_json
    return result


def main() -> None:
    import argparse

    ap = argparse.ArgumentParser(description="Optional reference Clearwater performance engine -> dashboard JSON")
    ap.add_argument("--blotters", default=BLOTTER_DIR_DEFAULT, help="folder of monthly 'Trading Blotter (MM.YYYY ...).xlsx' files")
    ap.add_argument("--sofr", default=SOFR_CSV_DEFAULT, help="CSV with columns date,sofr_pct,sofr_minus_5_pct,published_date,is_carried_forward")
    ap.add_argument("--out", default=OUTPUT_JSON_DEFAULT, help="output JSON path (dashboard contract)")
    ap.add_argument("--title", default=None, help="override meta.title shown in the dashboard header")
    args = ap.parse_args()
    out_path = args.out
    data = compute_performance(blotter_dir=args.blotters, sofr_csv=args.sofr)
    if args.title:
        data["meta"]["title"] = args.title
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, allow_nan=False)
    print(f"Wrote {out_path} ({os.path.getsize(out_path):,} bytes)")
    print("\n=== 2026 FULL-YEAR HEADLINE SUMMARY ===")
    for s in SLICES:
        m = data["summary"][s]
        bv_str = f"{m['avg_book_value']/1e9:6.3f}B"
        inc_str = f"{m['total_income']/1e6:7.2f}M"
        alp_str = f"{m['dollar_alpha']/1e6:+6.2f}M"
        print(
            f"{SLICE_LABELS[s]:24s} | Avg BV: $" + bv_str
            + f" | BY(360): {m['wtd_book_yield_360']*100:6.3f}% | Ann TWR: {m['ann_twr']*100:6.3f}%"
            + f" | Bench: {m['sofr_minus_5']*100:6.3f}% | Spread: {m['spread_bps']:+6.2f} bps"
            + f" | Inc: $" + inc_str + f" | Alpha: $" + alp_str + f" | WAM: {m['wam_days']:5.1f}d"
        )
    print("\n=== CP EXECUTION BY TENOR ===")
    for row in data["cp_analytics"]["by_tenor"]:
        vol_str = f"{row['total_cost']/1e9:6.2f}B"
        print(f"  {row['key']:12s} | Trades: {row['trade_count']:4d} | Vol: $" + vol_str + f" | BY: {row['avg_book_yield_pct']:5.3f}% | Spread: {row['avg_spread_bps']:+6.2f} bps")
    print("\n=== CP EXECUTION BY DEALER ===")
    for row in data["cp_analytics"]["by_dealer"]:
        vol_str = f"{row['total_cost']/1e9:6.2f}B"
        print(f"  {row['key']:12s} | Trades: {row['trade_count']:4d} | Vol: $" + vol_str + f" | BY: {row['avg_book_yield_pct']:5.3f}% | Spread: {row['avg_spread_bps']:+6.2f} bps")
    print("\n=== CP EXECUTION TOP ISSUERS ===")
    for row in data["cp_analytics"]["by_issuer"][:10]:
        vol_str = f"{row['total_cost']/1e9:6.2f}B"
        print(f"  {row['key']:12s} | Trades: {row['trade_count']:4d} | Vol: $" + vol_str + f" | BY: {row['avg_book_yield_pct']:5.3f}% | Spread: {row['avg_spread_bps']:+6.2f} bps")


if __name__ == "__main__":
    main()
