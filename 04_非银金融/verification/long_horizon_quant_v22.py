#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Non-Bank Research 2027 — v2.2 Long-Horizon Quantitative Evidence Engine (2016–2026)

Data Source: Local MarketDataVault/backtest_panel (daily OHLCV & pctChg, 2016-01-01 to 2026-12-09)
Modules:
  1. 10Y Regime & Downside Tail Correlation Matrix (Normal vs HS300 <= -1.5% vs >= +1.5%)
  2. 10Y Broker + Insurer Internal Hedge Ratio Optimization (CAGR, Vol, Sharpe, MaxDD)
  3. 10Y Out-of-Sample (OOS) Validation: 2016–2020 vs 2021–2026 (MA20 Sweet Spot & ADT Surge Trap)
  4. Life Insurers Historical EV Investment Return Assumption Cut Event Study
     (2017-03: 5.5%->5.0%, 2024-03: 5.0%->4.5%, 2025-03: 4.5%->4.0%)
"""

import json
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

BP_DIR = Path("/Users/xing/Projects/MarketDataVault/backtest_panel")
OUT_JSON = Path("/Users/xing/Projects/04_非银金融/verification/long_horizon_quant_v22_results.json")

STOCKS = {
    "000776.SZ": ("sz.000776.csv", "广发证券", "broker"),
    "601211.SH": ("sh.601211.csv", "国泰海通", "broker"),
    "601688.SH": ("sh.601688.csv", "华泰证券", "broker"),
    "600030.SH": ("sh.600030.csv", "中信证券", "broker"),
    "601318.SH": ("sh.601318.csv", "中国平安", "insurer"),
    "601319.SH": ("sh.601319.csv", "中国人保", "insurer"),
    "601601.SH": ("sh.601601.csv", "中国太保", "insurer"),
    "601628.SH": ("sh.601628.csv", "中国人寿", "insurer"),
    "601336.SH": ("sh.601336.csv", "新华保险", "insurer"),
}


def load_series(path: Path) -> pd.DataFrame:
    df = pd.read_csv(path)
    df["date"] = pd.to_datetime(df["date"])
    df = df.sort_values("date").drop_duplicates("date").set_index("date")
    for col in ["open", "high", "low", "close", "amount", "pctChg"]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")
    df["ret"] = df["pctChg"] / 100.0
    # Reconstruct total-return-consistent price index from pctChg to avoid unadjusted split/dividend artifacts
    df["tr_idx"] = (1.0 + df["ret"].fillna(0.0)).cumprod()
    return df.loc["2016-01-01":]


def calc_perf_stats(ret_s: pd.Series) -> dict:
    ret_s = ret_s.dropna()
    if len(ret_s) < 60:
        return {}
    n_years = len(ret_s) / 243.0
    cum = (1.0 + ret_s).cumprod()
    cagr = (cum.iloc[-1] ** (1.0 / n_years) - 1.0) * 100.0
    vol = ret_s.std() * np.sqrt(243.0) * 100.0
    sharpe = (ret_s.mean() * 243.0) / (ret_s.std() * np.sqrt(243.0)) if ret_s.std() > 0 else 0.0
    peak = cum.cummax()
    mdd = ((cum / peak) - 1.0).min() * 100.0
    return {
        "days": int(len(ret_s)),
        "start": str(ret_s.index[0].date()),
        "end": str(ret_s.index[-1].date()),
        "cagr_pct": round(float(cagr), 2),
        "ann_vol_pct": round(float(vol), 2),
        "sharpe_0rf": round(float(sharpe), 2),
        "max_dd_pct": round(float(mdd), 2),
    }


def main():
    hs300 = load_series(BP_DIR / "indices" / "sh.000300.csv")
    sh_idx = load_series(BP_DIR / "indices" / "sh.000001.csv")
    data = {code: load_series(BP_DIR / "stocks" / fname) for code, (fname, _, _) in STOCKS.items()}

    res = {
        "generated_at": datetime.now().isoformat(),
        "data_source": "Local MarketDataVault/backtest_panel (2016-01-01 to 2026-12-09)",
    }

    # ============================================================
    # MODULE 1: 10Y Regime & Downside Tail Correlation Matrix
    # ============================================================
    pairs = [
        ("000776.SZ", "601319.SH", "广发证券 vs 中国人保"),
        ("000776.SZ", "601318.SH", "广发证券 vs 中国平安"),
        ("000776.SZ", "601211.SH", "广发证券 vs 国泰海通"),
        ("000776.SZ", "601336.SH", "广发证券 vs 新华保险"),
        ("601319.SH", "601318.SH", "中国人保 vs 中国平安"),
        ("601318.SH", "601336.SH", "中国平安 vs 新华保险"),
    ]
    corr_out = []
    for c1, c2, label in pairs:
        df_j = pd.concat([data[c1]["ret"], data[c2]["ret"], hs300["ret"]], axis=1, keys=["r1", "r2", "hs"]).dropna()
        full_corr = float(df_j["r1"].corr(df_j["r2"]))
        down_mask = df_j["hs"] <= -0.015
        up_mask = df_j["hs"] >= 0.015
        calm_mask = (df_j["hs"] > -0.015) & (df_j["hs"] < 0.015)
        down_corr = float(df_j.loc[down_mask, "r1"].corr(df_j.loc[down_mask, "r2"]))
        up_corr = float(df_j.loc[up_mask, "r1"].corr(df_j.loc[up_mask, "r2"]))
        calm_corr = float(df_j.loc[calm_mask, "r1"].corr(df_j.loc[calm_mask, "r2"]))
        corr_out.append({
            "pair": label,
            "start": str(df_j.index[0].date()),
            "end": str(df_j.index[-1].date()),
            "n_days": int(len(df_j)),
            "n_down_days": int(down_mask.sum()),
            "full_corr": round(full_corr, 3),
            "calm_corr": round(calm_corr, 3),
            "downside_tail_corr_hs_le_m15": round(down_corr, 3),
            "upside_tail_corr_hs_ge_p15": round(up_corr, 3),
            "tail_jump": round(down_corr - calm_corr, 3),
        })
    res["tail_correlation_10y"] = corr_out

    # ============================================================
    # MODULE 2: 10Y Broker + Insurer Internal Hedge Ratio Grid
    # ============================================================
    hedge_pairs = [
        ("000776.SZ", "601318.SH", "广发证券 + 中国平安 (2016–2026)"),
        ("000776.SZ", "601319.SH", "广发证券 + 中国人保 (2019–2026)"),
    ]
    hedge_out = {}
    for b_code, i_code, label in hedge_pairs:
        df_j = pd.concat([data[b_code]["ret"], data[i_code]["ret"]], axis=1, keys=["b", "i"]).dropna()
        # Skip first 30 trading days of IPO for PICC (2018-11-16 -> start 2019-01-01)
        if i_code == "601319.SH":
            df_j = df_j.loc["2019-01-01":]
        grid = []
        for wb in [1.0, 0.6, 0.5, 0.4, 0.0]:
            wi = round(1.0 - wb, 2)
            # Monthly rebalanced proxy via daily weighted return (clean academic benchmark)
            port_r = wb * df_j["b"] + wi * df_j["i"]
            st = calc_perf_stats(port_r)
            st["weight_broker"] = wb
            st["weight_insurer"] = wi
            grid.append(st)
        hedge_out[label] = grid
    res["hedge_ratio_grid"] = hedge_out

    # ============================================================
    # MODULE 3: 10Y Out-of-Sample (2016–2020 vs 2021–2026) Validation
    #   A. MA20 Zone Strategy (Sweet Spot 0~+12% vs Below <-1.5% vs Overheated >+15%)
    #   B. ADT Surge Trap (HS300 20D/60D amount >= 1.15 vs <= 0.85) for Brokers
    # ============================================================
    hs_fwd60 = hs300["tr_idx"].shift(-60) / hs300["tr_idx"] - 1.0
    hs_amt_ratio = hs300["amount"].rolling(20).mean() / hs300["amount"].rolling(60).mean()

    oos_ma20 = {}
    for period_name, p_start, p_end in [
        ("2016-2020 (前5年样本外)", "2016-01-01", "2020-12-31"),
        ("2021-2026 (后5年样本内)", "2021-01-01", "2026-09-01"),
        ("2016-2026 (全10年合并)", "2016-01-01", "2026-09-01"),
    ]:
        buckets = {"sweet_0_12": [], "below_m15": [], "over_p15": []}
        for code, (_, _, sec) in STOCKS.items():
            df = data[code].copy()
            # Use total-return price index for MA20 so dividends don't create false breaks
            ma20 = df["tr_idx"].rolling(20).mean()
            dev = (df["tr_idx"] / ma20 - 1.0) * 100.0
            fwd60 = df["tr_idx"].shift(-60) / df["tr_idx"] - 1.0
            exc60 = (fwd60 - hs_fwd60.reindex(df.index)) * 100.0
            # Sample every 5 trading days (weekly non-overlapping proxy) to reduce autocorrelation
            sub = pd.DataFrame({"dev": dev, "exc60": exc60}).loc[p_start:p_end].iloc[::5].dropna()
            buckets["sweet_0_12"].extend(sub.loc[(sub["dev"] >= 0.0) & (sub["dev"] <= 12.0), "exc60"].tolist())
            buckets["below_m15"].extend(sub.loc[sub["dev"] < -1.5, "exc60"].tolist())
            buckets["over_p15"].extend(sub.loc[sub["dev"] > 15.0, "exc60"].tolist())
        oos_ma20[period_name] = {}
        for bk, vals in buckets.items():
            arr = np.array(vals)
            if len(arr) > 0:
                oos_ma20[period_name][bk] = {
                    "n": int(len(arr)),
                    "win_rate_pct": round(float((arr > 0).mean() * 100.0), 1),
                    "mean_exc60_pct": round(float(arr.mean()), 2),
                    "median_exc60_pct": round(float(np.median(arr)), 2),
                }
    res["oos_ma20_validation"] = oos_ma20

    oos_adt = {}
    for period_name, p_start, p_end in [
        ("2016-2020 (前5年样本外)", "2016-01-01", "2020-12-31"),
        ("2021-2026 (后5年样本内)", "2021-01-01", "2026-09-01"),
        ("2016-2026 (全10年合并)", "2016-01-01", "2026-09-01"),
    ]:
        surge_vals, comp_vals = [], []
        for code, (_, _, sec) in STOCKS.items():
            if sec != "broker":
                continue
            df = data[code].copy()
            fwd60 = df["tr_idx"].shift(-60) / df["tr_idx"] - 1.0
            exc60 = (fwd60 - hs_fwd60.reindex(df.index)) * 100.0
            sub = pd.DataFrame({"amt_r": hs_amt_ratio.reindex(df.index), "exc60": exc60}).loc[p_start:p_end].iloc[::5].dropna()
            surge_vals.extend(sub.loc[sub["amt_r"] >= 1.15, "exc60"].tolist())
            comp_vals.extend(sub.loc[sub["amt_r"] <= 0.85, "exc60"].tolist())
        oos_adt[period_name] = {
            "adt_surge_ge_115": {
                "n": int(len(surge_vals)),
                "win_rate_pct": round(float((np.array(surge_vals) > 0).mean() * 100.0), 1) if surge_vals else None,
                "mean_exc60_pct": round(float(np.mean(surge_vals)), 2) if surge_vals else None,
            },
            "adt_compress_le_085": {
                "n": int(len(comp_vals)),
                "win_rate_pct": round(float((np.array(comp_vals) > 0).mean() * 100.0), 1) if comp_vals else None,
                "mean_exc60_pct": round(float(np.mean(comp_vals)), 2) if comp_vals else None,
            },
        }
    res["oos_adt_broker_validation"] = oos_adt

    # ============================================================
    # MODULE 4: Life Insurers Historical EV Assumption Cut Event Study
    #   Major industry-wide EV investment return cuts in annual reports:
    #   - 2016 FY Annual Report (March 2017): 5.5% -> 5.0%
    #   - 2023 FY Annual Report (March 2024): 5.0% -> 4.5%
    #   - 2024 FY Annual Report (March 2025): 4.5% -> 4.0%
    # ============================================================
    ev_events = [
        ("2017年3月 (2016年报: 5.5%→5.0%)", "2017-03-31"),
        ("2024年3月 (2023年报: 5.0%→4.5%)", "2024-03-29"),
        ("2025年3月 (2024年报: 4.5%→4.0%)", "2025-03-28"),
    ]
    life_codes = ["601318.SH", "601601.SH", "601628.SH", "601336.SH"]
    event_study = []
    for ev_label, ev_date_str in ev_events:
        ev_dt = pd.Timestamp(ev_date_str)
        # Find nearest trading date <= ev_dt in hs300
        idx_pos = hs300.index.searchsorted(ev_dt)
        if idx_pos >= len(hs300.index) or hs300.index[idx_pos] > ev_dt:
            idx_pos -= 1
        t0 = hs300.index[idx_pos]
        t_m20 = hs300.index[max(0, idx_pos - 20)]
        t_p20 = hs300.index[min(len(hs300.index) - 1, idx_pos + 20)]
        t_p60 = hs300.index[min(len(hs300.index) - 1, idx_pos + 60)]

        hs_pre = (hs300.loc[t0, "tr_idx"] / hs300.loc[t_m20, "tr_idx"] - 1.0) * 100.0
        hs_p20 = (hs300.loc[t_p20, "tr_idx"] / hs300.loc[t0, "tr_idx"] - 1.0) * 100.0
        hs_p60 = (hs300.loc[t_p60, "tr_idx"] / hs300.loc[t0, "tr_idx"] - 1.0) * 100.0

        per_stock = {}
        pre_list, p20_list, p60_list = [], [], []
        for lc in life_codes:
            df = data[lc]
            if t_m20 in df.index and t0 in df.index and t_p20 in df.index and t_p60 in df.index:
                r_pre = (df.loc[t0, "tr_idx"] / df.loc[t_m20, "tr_idx"] - 1.0) * 100.0 - hs_pre
                r_p20 = (df.loc[t_p20, "tr_idx"] / df.loc[t0, "tr_idx"] - 1.0) * 100.0 - hs_p20
                r_p60 = (df.loc[t_p60, "tr_idx"] / df.loc[t0, "tr_idx"] - 1.0) * 100.0 - hs_p60
                per_stock[STOCKS[lc][1]] = {
                    "pre20d_exc": round(float(r_pre), 2),
                    "post20d_exc": round(float(r_p20), 2),
                    "post60d_exc": round(float(r_p60), 2),
                }
                pre_list.append(r_pre)
                p20_list.append(r_p20)
                p60_list.append(r_p60)
        event_study.append({
            "event": ev_label,
            "anchor_date": str(t0.date()),
            "avg_pre20d_exc_pct": round(float(np.mean(pre_list)), 2),
            "avg_post20d_exc_pct": round(float(np.mean(p20_list)), 2),
            "avg_post60d_exc_pct": round(float(np.mean(p60_list)), 2),
            "per_stock": per_stock,
        })
    res["ev_cut_event_study"] = event_study

    OUT_JSON.write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Saved 10Y Quant Results to {OUT_JSON}\n")

    print("=== [1] 10Y Regime & Downside Tail Correlation ===")
    for row in corr_out:
        print(f"  {row['pair']} ({row['start']}~{row['end']}, n={row['n_days']}): Full={row['full_corr']} | Calm={row['calm_corr']} | DownTail(HS<=-1.5%,n={row['n_down_days']})={row['downside_tail_corr_hs_le_m15']} (Δ={row['tail_jump']:+.3f}) | UpTail={row['upside_tail_corr_hs_ge_p15']}")

    print("\n=== [2] 10Y Internal Hedge Ratio Grid ===")
    for lbl, grid in hedge_out.items():
        print(f"  -- {lbl} --")
        for g in grid:
            print(f"    Broker {int(g['weight_broker']*100)}% / Insurer {int(g['weight_insurer']*100)}%: CAGR={g['cagr_pct']}% | Vol={g['ann_vol_pct']}% | Sharpe={g['sharpe_0rf']} | MaxDD={g['max_dd_pct']}%")

    print("\n=== [3A] 10Y OOS MA20 Validation ===")
    for p, bk in oos_ma20.items():
        print(f"  -- {p} --")
        for k, v in bk.items():
            print(f"    {k}: n={v['n']}, WinRate={v['win_rate_pct']}%, MeanExc60={v['mean_exc60_pct']:+.2f}%, MedExc60={v['median_exc60_pct']:+.2f}%")

    print("\n=== [3B] 10Y OOS Broker ADT Validation ===")
    for p, bk in oos_adt.items():
        print(f"  -- {p} --")
        for k, v in bk.items():
            print(f"    {k}: n={v['n']}, WinRate={v['win_rate_pct']}%, MeanExc60={v['mean_exc60_pct']:+.2f}%")

    print("\n=== [4] Life Insurers EV Cut Event Study (vs HS300) ===")
    for ev in event_study:
        print(f"  {ev['event']} (t0={ev['anchor_date']}): Pre20D={ev['avg_pre20d_exc_pct']:+.2f}% | Post20D={ev['avg_post20d_exc_pct']:+.2f}% | Post60D={ev['avg_post60d_exc_pct']:+.2f}%")
        for sn, sv in ev["per_stock"].items():
            print(f"    {sn}: Pre20D={sv['pre20d_exc']:+.2f}%, Post20D={sv['post20d_exc']:+.2f}%, Post60D={sv['post60d_exc']:+.2f}%")


if __name__ == "__main__":
    main()
