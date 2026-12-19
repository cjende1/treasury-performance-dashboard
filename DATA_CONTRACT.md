# Data Contract — Treasury Performance Dashboard

`perf_dashboard_template.html` is a pure view. It does **no performance math**; it renders exactly
one JSON object (called `DATA` inside the template). Produce that object with **your own** Python
calculation engine, map it to the shape below, and inject it in place of the placeholder
`/*__PERF_DATA_JSON__*/null` (the Streamlit page `page_treasury_perf.py` does this for you).

The bundled `sample_data.json` is a complete, valid example of this contract (synthetic data).

---

## 1. Top-level keys

| Key | Type | Required | Purpose |
|---|---|---|---|
| `meta` | object | optional | Header text / labels (see §2). |
| `metadata` | object | optional | Source info shown in header pills and footer (see §3). |
| `dates` | list[str] | **required** | One `YYYY-MM-DD` per **calendar** day of the reporting period (weekends/holidays included). Length `N` (365 for FY 2026). |
| `sofr_daily_pct` | list[float] | **required** | Raw SOFR per day, **in percent** (e.g. `3.87`), carried forward on non-publication days. Length `N`. |
| `bench_daily_pct` | list[float] | **required** | Benchmark per day (SOFR − 5 bps), **in percent** (e.g. `3.82`). Length `N`. |
| `summary` | object | **required** | Full-period metrics per slice (see §5). |
| `daily` | object | **required** | Daily series per slice (see §6). |
| `monthly` | object | **required** | 12 monthly rows per slice (see §5). |
| `quarterly` | object | **required** | 4 quarterly rows per slice (see §5). |
| `cp_analytics` | object | **required** | CP execution by tenor / dealer / issuer (see §7). Called "cp_execution" conceptually. |
| `fund_summary` | list[object] | optional | Per-fund MMF/LVNAV summary. Not drawn by the current template; carried for downstream use. |

> Naming note: the template's actual key names are the ones in this table (`meta`, `metadata`,
> `cp_analytics`, …). There is no separate `views` or `heatmap` key: the portfolio "views" are the
> **slice keys** used inside `summary`/`daily`/`monthly`/`quarterly`, and the monthly spread
> **heatmap is computed by the template** from `monthly[slice][i].spread_bps`.

## 2. `meta` — configurable header

| Key | Type | Default if missing |
|---|---|---|
| `title` | str | `"Treasury — 2026 Performance Desk"` |
| `subtitle` | str | `"Clearwater Methodology · Straight-Line CP Amortization · 360-Day Equivalent MMF/LVNAV Rates · Daily TWR"` |
| `benchmark_label` | str | `"SOFR - 5 bps"` — used in chart titles, legends, tooltips, table header and footer |
| `badge` | str | `"CLEARWATER METHODOLOGY · " + benchmark_label.upper()` |
| `slice_labels` | object | optional overrides for display names, e.g. `{"onshore": "Onshore (Entity A)", "4zt2_mmf": "Onshore MMFs"}`. Accepted keys: the slice keys in §4. |

## 3. `metadata` — optional source info

```json
"metadata": {
  "generated_at": "2026-12-19T12:20:47",
  "period": "2026-01-01 to 2026-12-31",
  "sofr": {
    "first_published_date_in_window": "2025-09-02",
    "last_published_date": "2026-12-17",
    "last_published_sofr_pct": 4.17
  },
  "blotters": { "blotter_files": 16, "total_cp_trades_ingested": 4901 }
}
```
Missing fields degrade gracefully (pills show "—" or are hidden).

## 4. Slice keys (portfolio views)

| Slice key | Meaning | Where needed |
|---|---|---|
| `combined` | Onshore + offshore, all instruments | all blocks; default view |
| `onshore` | Onshore account (CP + MMFs) | all blocks |
| `offshore` | Offshore account (CP + LVNAVs) | all blocks |
| `all_cp` | CP in both accounts | all blocks |
| `4zt2_mmf` | Onshore money market funds | all blocks |
| `4zt1_lvnav` | Offshore LVNAVs | all blocks |
| `4zt2_cp` | Onshore CP | `daily` (allocation chart); `summary`/`monthly`/`quarterly` optional |
| `4zt1_cp` | Offshore CP | `daily` (allocation chart); `summary`/`monthly`/`quarterly` optional |
| `all_mmf_lvnav` | All MMFs & LVNAVs | optional |

The six view pills are `combined`, `onshore`, `offshore`, `all_cp`, `4zt2_mmf`, `4zt1_lvnav`.

## 5. Period metrics — `summary[slice]`, `monthly[slice][i]`, `quarterly[slice][i]`

`summary[slice]` is one object; `monthly[slice]` is a list of 12 objects (Jan…Dec);
`quarterly[slice]` is a list of 4 objects (Q1…Q4).

| Field | Type | Unit | Meaning |
|---|---|---|---|
| `days` | int | calendar days | Days in the period |
| `avg_book_value` | float | **dollars** | Average daily book value (amortized cost / fund balance) |
| `total_income` | float | **dollars** | Earned income over the period |
| `bench_income` | float | dollars | Income the same balances would earn at the benchmark |
| `dollar_alpha` | float | dollars | `total_income − bench_income` |
| `wtd_book_yield_360` | float | **decimal** | Book-value-weighted book yield, Act/360 (`0.044112` = 4.4112 %) |
| `sofr_minus_5` | float | **decimal** | Book-value-weighted benchmark over the period |
| `spread_bps` | float | **basis points** | `(wtd_book_yield_360 − sofr_minus_5) × 10,000` |
| `cum_twr` | float | decimal | Cumulative daily-linked TWR over the period |
| `ann_twr` | float | decimal | TWR annualized to 365 days: `(1 + cum_twr) ^ (365 / days) − 1` |
| `bench_cum_twr` | float | decimal | Benchmark cumulative TWR |
| `bench_ann_twr` | float | decimal | Benchmark annualized TWR |
| `twr_spread_bps` | float | bps | `(ann_twr − bench_ann_twr) × 10,000` |
| `wam_days` | float | days | Weighted average maturity |
| `month`, `label` | str | — | monthly rows only: `"2026-01"`, `"Jan"` |
| `quarter` | str | — | quarterly rows only: `"Q1 2026"` |

KPI cards read from `summary`; the attribution table reads `monthly`, `quarterly` and `summary`.

## 6. Daily series — `daily[slice]`

Each value is a list of length `N`, aligned with `dates`.

| Field | Unit | Meaning |
|---|---|---|
| `bv_m` | **millions of dollars** | Daily book value (`16693.77` = $16.69 B) |
| `book_yield_pct` | **percent** | Daily book yield, Act/360 |
| `spread_bps` | bps | Daily book yield − benchmark |
| `cum_twr_pct` | **percent** | Cumulative portfolio TWR since period start |
| `bench_cum_twr_pct` | percent | Cumulative benchmark TWR |
| `cum_alpha` | dollars | Cumulative dollar alpha |

The allocation chart stacks `daily["4zt2_cp"].bv_m`, `daily["4zt2_mmf"].bv_m`, `daily["4zt1_cp"].bv_m`, `daily["4zt1_lvnav"].bv_m`.

### Units cheat-sheet
- **decimal**: `summary`/`monthly`/`quarterly` yields & TWR (`0.0441`)
- **percent**: `sofr_daily_pct`, `bench_daily_pct`, `daily.*.book_yield_pct`, `daily.*.cum_twr_pct`, `cp_analytics.*_pct` (`4.41`)
- **dollars**: `avg_book_value`, income, alpha, `total_cost`
- **millions**: `daily.*.bv_m` · **billions**: `cp_analytics.total_cost_b`

## 7. `cp_analytics` — CP execution

Object with three lists: `by_tenor`, `by_dealer`, `by_issuer`. Each row:

| Field | Type | Unit |
|---|---|---|
| `key` | str | bucket / dealer / issuer label |
| `trade_count` | int | number of purchases |
| `total_cost` | float | dollars (purchase cost) |
| `total_cost_b` | float | **billions** of dollars (`total_cost / 1e9`) — bar length |
| `avg_book_yield_360` | float | decimal |
| `avg_book_yield_pct` | float | percent |
| `avg_bench_pct` | float | percent, trade-date benchmark |
| `avg_spread_bps` | float | bps — line series |
| `avg_tenor_days` | float | days |
| `income_2026` | float | dollars |

Tenor buckets used in the sample: `"O/N (1-3d)"`, `"1W (4-10d)"`, `"2W (11-20d)"`, `"1M (21-45d)"`, `"2-3M (>45d)"`.

## 8. Methodology the sample follows (Clearwater-style)

- CP: straight-line amortization of the discount from trade date to maturity; book value = amortized cost; active on `Trade_Date <= t < Maturity_Date`.
- CP book yield = money-market yield `discount_rate / (1 − discount_rate × days / 360)`.
- MMFs/LVNAVs: quoted Act/365 rates converted to Act/360 (`rate × 360 / 365`), weighted by balance.
- Every calendar day counts; Friday balances and holdings carry across weekends and holidays.
- Daily return `= income / book value`, geometrically linked for MTD/QTD/YTD.
- Benchmark = NY Fed SOFR − 5 bps, Act/360, carried forward on non-publication days.

If your engine uses different conventions, the dashboard still renders whatever numbers you supply.

---

## 9. Python adapter skeleton

Map your existing engine's outputs (Pandas / Parquet / Excel) into the contract. Fill in the
`TODO`s; keep your own loaders and calculations untouched.

```python
import json
import pandas as pd

SLICES = ["combined", "onshore", "offshore", "all_cp", "4zt2_mmf", "4zt1_lvnav", "4zt2_cp", "4zt1_cp"]


def period_metrics(row) -> dict:
    """row: one period (month/quarter/full year) for one slice from YOUR engine."""
    return {
        "days": int(row["days"]),
        "avg_book_value": float(row["avg_book_value"]),          # dollars
        "total_income": float(row["income"]),                     # dollars
        "bench_income": float(row["bench_income"]),
        "dollar_alpha": float(row["income"] - row["bench_income"]),
        "wtd_book_yield_360": float(row["book_yield"]),           # DECIMAL, e.g. 0.0441
        "sofr_minus_5": float(row["benchmark"]),                  # DECIMAL
        "spread_bps": float((row["book_yield"] - row["benchmark"]) * 1e4),
        "cum_twr": float(row["cum_twr"]),
        "ann_twr": float(row["ann_twr"]),
        "bench_cum_twr": float(row["bench_cum_twr"]),
        "bench_ann_twr": float(row["bench_ann_twr"]),
        "twr_spread_bps": float((row["ann_twr"] - row["bench_ann_twr"]) * 1e4),
        "wam_days": float(row["wam_days"]),
    }


def build_dashboard_payload(engine_results) -> dict:
    # TODO: call your existing engine; it should give you, per slice,
    #   daily_df[slice]   -> DataFrame indexed by calendar date
    #   monthly_df[slice] -> 12 rows, quarterly_df[slice] -> 4 rows, fy[slice] -> one row
    daily_df = engine_results["daily"]          # TODO
    dates = [d.strftime("%Y-%m-%d") for d in daily_df["combined"].index]

    payload = {
        "meta": {
            "title": "Treasury — 2026 Performance Desk",   # set locally to whatever you like
            "subtitle": "Clearwater Methodology · Straight-Line CP Amortization · 360-Day Equivalent MMF/LVNAV Rates · Daily TWR",
            "benchmark_label": "SOFR - 5 bps",
        },
        "metadata": {"generated_at": pd.Timestamp.now().isoformat(timespec="seconds")},
        "dates": dates,
        "sofr_daily_pct": [float(x) * 100 for x in daily_df["combined"]["sofr"]],        # -> PERCENT
        "bench_daily_pct": [float(x) * 100 for x in daily_df["combined"]["benchmark"]],  # -> PERCENT
        "summary": {}, "daily": {}, "monthly": {}, "quarterly": {},
    }

    for s in SLICES:
        df = daily_df[s]
        payload["daily"][s] = {
            "bv_m": [round(float(v) / 1e6, 2) for v in df["book_value"]],       # dollars -> MILLIONS
            "book_yield_pct": [round(float(v) * 100, 4) for v in df["book_yield"]],
            "spread_bps": [round(float(v), 2) for v in df["spread_bps"]],
            "cum_twr_pct": [round(float(v) * 100, 4) for v in df["cum_twr"]],
            "bench_cum_twr_pct": [round(float(v) * 100, 4) for v in df["bench_cum_twr"]],
            "cum_alpha": [round(float(v), 2) for v in df["cum_alpha"]],
        }
        if s in engine_results["fy"]:
            payload["summary"][s] = period_metrics(engine_results["fy"][s])
        if s in engine_results["monthly"]:
            payload["monthly"][s] = [
                {**period_metrics(r), "month": r["month"], "label": r["label"]}
                for _, r in engine_results["monthly"][s].iterrows()
            ]
        if s in engine_results["quarterly"]:
            payload["quarterly"][s] = [
                {**period_metrics(r), "quarter": r["quarter"]}
                for _, r in engine_results["quarterly"][s].iterrows()
            ]

    def cp_rows(df):  # df from YOUR engine: one row per tenor bucket / dealer / issuer
        return [{
            "key": str(r["key"]), "trade_count": int(r["trades"]),
            "total_cost": float(r["cost"]), "total_cost_b": round(float(r["cost"]) / 1e9, 3),
            "avg_book_yield_360": float(r["book_yield"]),
            "avg_book_yield_pct": round(float(r["book_yield"]) * 100, 3),
            "avg_bench_pct": round(float(r["benchmark"]) * 100, 3),
            "avg_spread_bps": round(float(r["spread_bps"]), 2),
            "avg_tenor_days": round(float(r["tenor_days"]), 1),
            "income_2026": float(r["income"]),
        } for _, r in df.iterrows()]

    payload["cp_analytics"] = {
        "by_tenor": cp_rows(engine_results["cp_by_tenor"]),     # TODO
        "by_dealer": cp_rows(engine_results["cp_by_dealer"]),   # TODO
        "by_issuer": cp_rows(engine_results["cp_by_issuer"]),   # TODO
    }
    return payload


# Validate against the contract, then hand it to the Streamlit page:
#   from page_treasury_perf import validate_payload, render_treasury_performance_page
#   payload = build_dashboard_payload(results)
#   assert not validate_payload(payload), validate_payload(payload)
#   render_treasury_performance_page(payload)
```

## 10. Injecting without Streamlit

```python
import json
tpl = open("perf_dashboard_template.html", encoding="utf-8").read()
data = json.dumps(payload).replace("</", "<\/")
open("dashboard.html", "w", encoding="utf-8").write(tpl.replace("/*__PERF_DATA_JSON__*/null", data))
```

