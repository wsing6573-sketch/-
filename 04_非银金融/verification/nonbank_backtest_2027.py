#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
2027 Non-Bank Financial (Brokers + Insurers) Lightweight Backtest & 5x5 Stress Test Engine.
Modules:
  1. 5Y/10Y PB Valuation Anchor Backtest + Liquidity-Compression Bottom Rebound (2018 / 2022 / 2024)
  2. 5x5 Forward Sensitivity Stress Tests (Brokers: ADT x Prop Yield; Insurers: 10Y CGB x Equity)
  3. 5Y Macro Correlation & Timing Win-Rate Validation (10Y Yield, ADT Surge, Low-PB + MA20 Guardrail)
"""

import json
import math
from datetime import datetime
from pathlib import Path

import akshare as ak
import numpy as np
import pandas as pd

SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPT_DIR.parent
VAULT_DIR = PROJECT_ROOT.parent / "MarketDataVault"
OUT_JSON = SCRIPT_DIR / "nonbank_backtest_results.json"

PIT_AUDIT_DATES = ["2024-02-29", "2025-03-31", "2026-02-27"]

BROKERS = [
    ("600030.SH", "sh600030", "中信证券"),
    ("601211.SH", "sh601211", "国泰海通"),
    ("000776.SZ", "sz000776", "广发证券"),
    ("601688.SH", "sh601688", "华泰证券"),
]

INSURERS = [
    ("601318.SH", "sh601318", "中国平安"),
    ("601601.SH", "sh601601", "中国太保"),
    ("601319.SH", "sh601319", "中国人保"),
    ("601628.SH", "sh601628", "中国人寿"),
    ("601336.SH", "sh601336", "新华保险"),
]

ALL_STOCKS = BROKERS + INSURERS

EPISODES = [
    ("2018年底流动性底", "2018-10-01", "2018-12-31"),
    ("2022年10月极值底", "2022-10-01", "2022-11-15"),
    ("2024年初流动性底", "2024-01-01", "2024-02-29"),
]


def statutory_avail_date(rpt_date):
    """PIT availability: use statutory disclosure deadlines when actual dates are missing."""
    rpt = pd.to_datetime(rpt_date)
    year, month, day = int(rpt.year), int(rpt.month), int(rpt.day)
    if month == 12 and day == 31:
        return pd.Timestamp(year=year + 1, month=4, day=30)
    if month == 6 and day == 30:
        return pd.Timestamp(year=year, month=8, day=31)
    if month == 3 and day == 31:
        return pd.Timestamp(year=year, month=4, day=30)
    if month == 9 and day == 30:
        return pd.Timestamp(year=year, month=10, day=31)
    return rpt + pd.Timedelta(days=120)


def safe_call(name, fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs), None
    except Exception as e:
        return None, f"{name}: {type(e).__name__}: {e}"


def load_local_vault():
    vb = json.loads((VAULT_DIR / "wind_vault" / "valuation_band_220.json").read_text(encoding="utf-8"))
    fu = json.loads((VAULT_DIR / "wind_vault" / "fundamentals_220.json").read_text(encoding="utf-8"))
    dp = json.loads((VAULT_DIR / "wind_vault" / "daily_prices.json").read_text(encoding="utf-8"))
    val10y = {}
    for code in ["601318", "601319", "601336", "601601", "601628"]:
        p = VAULT_DIR / "cache" / "deep_audit" / f"val_10y_{code}.json"
        if p.exists():
            val10y[code] = json.loads(p.read_text(encoding="utf-8"))
    return {
        "val_band": vb.get("items", vb),
        "fundamentals": fu.get("items", fu),
        "daily_prices": dp.get("items", dp),
        "val_10y": val10y,
    }


def fetch_stock_history_and_bps(code_dot, sina_sym):
    """Fetch 10Y unadjusted & qfq daily prices (Sina) + quarterly BPS (Sina financial abstract)."""
    df_raw, err1 = safe_call(f"raw_{sina_sym}", ak.stock_zh_a_daily, symbol=sina_sym, start_date="20161201", end_date="20261220", adjust="")
    df_qfq, err2 = safe_call(f"qfq_{sina_sym}", ak.stock_zh_a_daily, symbol=sina_sym, start_date="20161201", end_date="20261220", adjust="qfq")
    if df_raw is None or df_qfq is None or df_raw.empty or df_qfq.empty:
        return None, f"{err1}; {err2}"

    df_raw = df_raw[["date", "close", "volume", "amount"]].copy()
    df_raw["date"] = pd.to_datetime(df_raw["date"])
    df_qfq = df_qfq[["date", "close"]].rename(columns={"close": "close_qfq"}).copy()
    df_qfq["date"] = pd.to_datetime(df_qfq["date"])
    df = pd.merge(df_raw, df_qfq, on="date", how="inner").sort_values("date").reset_index(drop=True)

    # Fetch quarterly BPS via stock_financial_abstract (Sina)
    code6 = code_dot[:6]
    abs_df, err3 = safe_call(f"abs_{code6}", ak.stock_financial_abstract, symbol=code6)
    bps_series = []
    if abs_df is not None and not abs_df.empty:
        # Locate '每股净资产' row
        mask = abs_df["指标"].astype(str).str.contains("每股净资产", na=False)
        if mask.any():
            row = abs_df[mask].iloc[0]
            for col in abs_df.columns:
                if col.isdigit() and len(col) == 8:
                    val = pd.to_numeric(row[col], errors="coerce")
                    if pd.notna(val) and val > 0:
                        bps_series.append((pd.to_datetime(col), float(val)))
    if bps_series:
        bps_df = pd.DataFrame(bps_series, columns=["rpt_date", "bps"]).sort_values("rpt_date")
        # PIT: annual reports available from next Apr 30, interims from Aug 31,
        # Q1 from Apr 30, Q3 from Oct 31, unless an actual disclosure date is supplied.
        bps_df["avail_date"] = bps_df["rpt_date"].map(statutory_avail_date)
        df = pd.merge_asof(
            df.sort_values("date"),
            bps_df[["avail_date", "rpt_date", "bps"]].sort_values("avail_date"),
            left_on="date",
            right_on="avail_date",
            direction="backward",
        )
        df["pb"] = df["close"] / df["bps"]
    else:
        df["bps"] = np.nan
        df["pb"] = np.nan

    return df, None


def compute_module1(stock_dfs, vault):
    results = {}
    for code_dot, sina_sym, name in ALL_STOCKS:
        df = stock_dfs.get(code_dot)
        vb = vault["val_band"].get(code_dot, {})
        v10 = vault["val_10y"].get(code_dot[:6], {})
        if df is None or df.empty:
            results[code_dot] = {"name": name, "error": "missing price/bps history"}
            continue

        valid_pb = df.dropna(subset=["pb"]).copy()
        latest_row = df.iloc[-1]
        latest_date = str(latest_row["date"].date())
        latest_pb_calc = float(valid_pb.iloc[-1]["pb"]) if not valid_pb.empty else None
        latest_pb_wind = vb.get("pb_lf")
        # Primary percentile uses one PIT series only: A-share close / statutory-lag BPS.
        # Wind pb_lf is retained as a对照 field and is never mixed into the rank.
        primary_pb = latest_pb_calc

        # 5Y and 10Y quantiles from daily PB sequence
        cutoff_5y = pd.to_datetime("2021-12-20")
        cutoff_10y = pd.to_datetime("2016-12-20")
        pb_5y_s = valid_pb[valid_pb["date"] >= cutoff_5y]["pb"]
        pb_10y_s = valid_pb[valid_pb["date"] >= cutoff_10y]["pb"]

        def stats(s, cur):
            if s.empty or cur is None:
                return None
            return {
                "pct": round(float((s <= cur).mean() * 100), 1),
                "p10": round(float(s.quantile(0.10)), 2),
                "median": round(float(s.median()), 2),
                "min": round(float(s.min()), 2),
                "max": round(float(s.max()), 2),
                "n_days": int(len(s)),
            }

        s5 = stats(pb_5y_s, primary_pb)
        s10 = stats(pb_10y_s, primary_pb)

        # Episodes: lowest PB in window & max rebound in next 6M (126 trading days) / 12M (252 trading days) using qfq
        ep_out = {}
        for ep_name, d0, d1 in EPISODES:
            sub = valid_pb[(valid_pb["date"] >= pd.to_datetime(d0)) & (valid_pb["date"] <= pd.to_datetime(d1))]
            if sub.empty:
                ep_out[ep_name] = {"status": "未上市或无数据"}
                continue
            idx_min = sub["pb"].idxmin()
            min_row = df.loc[idx_min]
            t0_pos = df.index.get_loc(idx_min)
            p0 = float(min_row["close_qfq"])
            f6 = df.iloc[t0_pos + 1 : min(len(df), t0_pos + 127)]
            f12 = df.iloc[t0_pos + 1 : min(len(df), t0_pos + 253)]
            reb6 = round((float(f6["close_qfq"].max()) / p0 - 1) * 100, 1) if not f6.empty else None
            reb12 = round((float(f12["close_qfq"].max()) / p0 - 1) * 100, 1) if not f12.empty else None
            ep_out[ep_name] = {
                "bottom_date": str(min_row["date"].date()),
                "bottom_pb": round(float(min_row["pb"]), 2),
                "max_rebound_6m_pct": reb6,
                "max_rebound_12m_pct": reb12,
            }

        results[code_dot] = {
            "name": name,
            "group": "券商" if any(code_dot == b[0] for b in BROKERS) else "保险",
            "latest_date": latest_date,
            "latest_close": round(float(latest_row["close"]), 2),
            "pb_primary": round(primary_pb, 4) if primary_pb is not None else None,
            "pb_primary_source": "PIT A-share unadjusted close / Sina quarterly BPS; annual avail=next Apr 30, interim avail=Aug 31",
            "pb_wind_lf": latest_pb_wind,
            "pb_wind_lf_role": "对照，不参与主分位排序",
            "pb_calc": round(latest_pb_calc, 2) if latest_pb_calc else None,
            "wind_5y_pct": round(vb["pb_pct_5y"], 1) if "pb_pct_5y" in vb else None,
            "wind_5y_median": round(vb["pb_median_5y"], 2) if "pb_median_5y" in vb else None,
            "wind_5y_min": round(vb["pb_min_5y"], 2) if "pb_min_5y" in vb else None,
            "vault_10y_insurer": v10.get("pb_10y") if v10 else None,
            "vault_10y_role": "对照：MarketDataVault 周频引擎，年报 BPS，次年4月底切换，快照日 2026-12-15",
            "calc_5y": s5,
            "calc_10y": s10,
            "episodes": ep_out,
        }
    return results


def audit_pit_bps_windows(stock_dfs):
    """Spot-check which report BPS is in force on annual-report windows."""
    out = {}
    for code_dot, _, name in ALL_STOCKS:
        df = stock_dfs.get(code_dot)
        rows = []
        if df is None or df.empty or "rpt_date" not in df.columns:
            out[code_dot] = {"name": name, "status": "UNVERIFIABLE", "windows": []}
            continue
        d = df.sort_values("date")
        for dt_s in PIT_AUDIT_DATES:
            sub = d[d["date"] <= pd.to_datetime(dt_s)]
            if sub.empty:
                rows.append({"as_of": dt_s, "status": "UNVERIFIABLE"})
                continue
            row = sub.iloc[-1]
            rpt = row.get("rpt_date")
            avail = row.get("avail_date")
            rows.append({
                "as_of": dt_s,
                "trade_date": str(row["date"].date()),
                "rpt_date": str(pd.to_datetime(rpt).date()) if pd.notna(rpt) else None,
                "avail_date": str(pd.to_datetime(avail).date()) if pd.notna(avail) else None,
                "bps": round(float(row["bps"]), 4) if pd.notna(row.get("bps")) else None,
                "lookahead_blocked": bool(
                    pd.notna(rpt)
                    and pd.to_datetime(rpt).month == 12
                    and pd.to_datetime(rpt).year == pd.to_datetime(dt_s).year - 1
                    and pd.to_datetime(dt_s) < pd.Timestamp(year=pd.to_datetime(dt_s).year, month=4, day=30)
                ),
            })
        out[code_dot] = {"name": name, "windows": rows}
    return out


def compute_module2(vault):
    """
    5x5 Stress Tests grounded on 9M26 actuals & 2026-12-15/16 vault parameters.
    Explicitly records all baseline inputs & scenario assumptions.
    """
    fu = vault["fundamentals"]

    # --- 2A. Brokers 5x5: ADT change vs Prop yield change ---
    # Anchor: 10Y CGB = 1.50%, ADT = 1.35T
    # Parameters derived from 9M26 actuals (annualized = 9M26 * 4/3):
    #   Equity_implied = np_9m26 / (roe_9m26 / 100)
    #   ADT-sensitive rev share (brokerage + margin): GTHT 38%, GF 35%, CITIC 32%
    #   Operating leverage pass-through on ADT delta to pretax profit: 0.70 (variable cost ~30%)
    #   Prop financial investment assets / Equity (ex-client cash): CITIC 2.9x, GTHT 2.6x, GF 2.4x
    broker_specs = [
        ("601211.SH", "国泰海通", 589.76, 248.85, 7.47, 0.38, 2.6, 0.422, 4.23),
        ("000776.SZ", "广发证券", 370.56, 160.27, 10.95, 0.35, 2.4, 0.433, 3.93),
        ("600030.SH", "中信证券", 665.90, 310.22, 10.21, 0.32, 2.9, 0.466, 3.31),
    ]
    adt_shocks = [-0.30, -0.15, 0.0, 0.15, 0.30]
    prop_shocks_bps = [-100, -50, 0, 50, 100]

    broker_matrices = {}
    for code, name, rev9, np9, roe9, adt_share, prop_lev, net_margin, div_y in broker_specs:
        # Annualized baseline (scaled to 1.35T ADT anchor: note 9M26 avg ADT was higher ~2.1T,
        # so base 2027E NP at 1.35T is modeled at 0.85 * annualized 9M26 as neutral anchor, or we measure pure elasticity around 2027E base)
        ann_rev = rev9 * 4.0 / 3.0
        ann_np = np9 * 4.0 / 3.0
        equity = np9 / (roe9 / 100.0)
        base_np_27e = ann_np * 0.85  # Neutral 2027E base (-15% vs 26 high base)
        base_rev_27e = ann_rev * 0.85
        base_roe_27e = base_np_27e / equity * 100.0
        prop_assets = equity * prop_lev

        rows = []
        for d_adt in adt_shocks:
            row_cells = []
            for d_bps in prop_shocks_bps:
                # Pretax impact from ADT: base_rev_27e * adt_share * d_adt * 0.70 (marginal pretax margin ~70% on brokerage/margin)
                # After-tax (75%):
                d_np_adt = base_rev_27e * adt_share * d_adt * 0.70 * 0.75
                # After-tax impact from prop yield shock: prop_assets * (d_bps/10000) * 0.75
                d_np_prop = prop_assets * (d_bps / 10000.0) * 0.75
                d_np_total = d_np_adt + d_np_prop
                np_pct = d_np_total / base_np_27e * 100.0
                roe_delta = d_np_total / equity * 100.0
                row_cells.append({
                    "adt_shock_pct": int(d_adt * 100),
                    "prop_bps": d_bps,
                    "np_delta_pct": round(np_pct, 1),
                    "roe_delta_pct": round(roe_delta, 2),
                    "new_roe_pct": round(base_roe_27e + roe_delta, 2),
                })
            rows.append(row_cells)

        broker_matrices[code] = {
            "name": name,
            "assumptions": {
                "equity_yi": round(equity, 1),
                "base_2027e_np_yi": round(base_np_27e, 1),
                "base_2027e_roe_pct": round(base_roe_27e, 2),
                "adt_rev_share": adt_share,
                "prop_assets_to_equity": prop_lev,
                "prop_assets_yi": round(prop_assets, 1),
                "div_yield_ttm_pct": div_y,
            },
            "matrix": rows,
        }

    # --- 2B. Insurers 5x5: 10Y CGB yield change vs Equity market change ---
    # Reusing 2026-12-15 local Wind insurer audit packet:
    #   Ping An: Equity 10443.66亿, Life EV 9708.39亿, FVTPL 25706亿 (17.78% TA), FVOCI eq 7968亿 (5.51% TA), stock+fund ~19.4% of inv (~10500亿 est eq exposure -> 1.00x Equity)
    #   PICC: Equity 3359.73亿, FVTPL 4697亿 (21.61% TA), FVOCI eq 1733亿 (7.98% TA), est equity exposure ~2800亿 (~0.83x Equity), P&C dominated -> low rate sensitivity
    #   NCI: Equity 1388.69亿, EV 3103.84亿, 26H1 stock+fund 25.6% of inv (~4500亿 -> 3.24x Equity / 1.45x EV), core solvency 126.17%
    # Rate sensitivity:
    #   Ping An / PICC: scenario assumption, 26H1 official numeric table UNVERIFIABLE in local extracts
    #   NCI: verified 26H1 interim EV sensitivity, -50bps ΔEV ≈ -13.12% → -6.56% per -25bps
    rate_shocks_bps = [-50, -25, 0, 25, 50]
    eq_shocks = [-0.20, -0.10, 0.0, 0.10, 0.20]

    insurer_specs = [
        {
            "code": "601318.SH",
            "name": "中国平安",
            "anchor_metric": "寿险EV(9,708亿) / 归母净资产(10,444亿)",
            "base_val_yi": 10443.66,  # group equity anchor for unified stress
            "ev_yi": 9708.39,
            "equity_exposure_yi": 10500.0,  # ~19.4% stock+fund on ~5.4T inv assets (scenario grounded on 26H1 19.4% ratio)
            "rate_sens_per_25bp_pct": 2.2,  # scenario assumption
            "rate_sens_status": "SCENARIO_ASSUMPTION",
            "official_minus_50bps_ev_pct": "UNVERIFIABLE",
            "official_sens_note": "26H1中报仅有敏感性文字说明，数值表未核验；情景假设 -2.2%/25bps 与官方值并列",
            "div_yield_ttm": 4.97,
            "core_solvency": "165.6% (26H1集团)",
        },
        {
            "code": "601319.SH",
            "name": "中国人保",
            "anchor_metric": "归母净资产(3,360亿，财险主锚)",
            "base_val_yi": 3359.73,
            "ev_yi": None,
            "equity_exposure_yi": 2600.0,  # FVOCI eq 1,733亿 + FVTPL eq portion ~867亿
            "rate_sens_per_25bp_pct": 0.6,  # P&C short duration, scenario assumption
            "rate_sens_status": "SCENARIO_ASSUMPTION",
            "official_minus_50bps_ev_pct": "UNVERIFIABLE",
            "official_sens_note": "财险主锚为净资产，寿险EV敏感性不适用；情景假设 -0.6%/25bps",
            "div_yield_ttm": 3.53,
            "core_solvency": "197.7% (财险213.8%)",
        },
        {
            "code": "601336.SH",
            "name": "新华保险",
            "anchor_metric": "集团EV(3,104亿) / 归母净资产(1,389亿)",
            "base_val_yi": 3103.84,  # EV anchor (also compute equity shock)
            "equity_yi": 1388.69,
            "ev_yi": 3103.84,
            "equity_exposure_yi": 4500.0,  # 26H1 stock+fund 25.6% on ~1.76T inv assets
            "rate_sens_per_25bp_pct": 6.56,  # 26H1 official: -13.12% EV per -50bps
            "rate_sens_status": "VERIFIED_26H1",
            "official_minus_50bps_ev_pct": -13.12,
            "official_sens_note": "新华保险2026中报：投资回报率-50bps，ΔEV约-407.30亿 / -13.12%",
            "div_yield_ttm": 5.40,
            "core_solvency": "126.17% (26Q3，五大最薄)",
        },
    ]

    insurer_matrices = {}
    for sp in insurer_specs:
        rows = []
        for r_bps in rate_shocks_bps:
            row_cells = []
            for d_eq in eq_shocks:
                # Rate impact on anchor (EV or Equity)
                rate_imp_pct = (r_bps / 25.0) * sp["rate_sens_per_25bp_pct"]
                # Equity impact after-tax (75%) on anchor
                eq_imp_yi = sp["equity_exposure_yi"] * d_eq * 0.75
                eq_imp_pct = eq_imp_yi / sp["base_val_yi"] * 100.0
                total_imp_pct = rate_imp_pct + eq_imp_pct
                # For NCI, also track net asset shock separately since Equity (1389) << EV (3104)
                extra_eq_pct = None
                if sp.get("equity_yi"):
                    extra_eq_pct = round(eq_imp_yi / sp["equity_yi"] * 100.0, 1)
                row_cells.append({
                    "rate_bps": r_bps,
                    "eq_shock_pct": int(d_eq * 100),
                    "impact_pct": round(total_imp_pct, 1),
                    "net_asset_eq_shock_pct": extra_eq_pct,
                })
            rows.append(row_cells)
        insurer_matrices[sp["code"]] = {
            "name": sp["name"],
            "spec": sp,
            "matrix": rows,
        }

    return {"brokers": broker_matrices, "insurers": insurer_matrices}


def compute_module3(stock_dfs):
    """
    5-year daily timing win-rate validation (2021-12-20 to 2026-12-18):
      1. 10Y CGB 20D change >= +15bps vs <= -15bps
      2. A-share ADT (SH+SZ index amount proxy) 20D MA > 60D MA * 1.15
      3. Low-PB (<30% rolling 5Y pct) + Above MA20 vs Below MA20 (effective break <-1.5%)
    """
    # Fetch HS300 & SH/SZ index daily via Sina
    hs300, err_hs = safe_call("hs300", ak.stock_zh_index_daily, symbol="sh000300")
    sh_idx, err_sh = safe_call("sh000001", ak.stock_zh_index_daily, symbol="sh000001")
    sz_idx, err_sz = safe_call("sz399001", ak.stock_zh_index_daily, symbol="sz399001")
    bonds, err_b = safe_call("bonds_5y", ak.bond_zh_us_rate, start_date="20210101")

    if hs300 is None or bonds is None:
        return {"error": f"{err_hs}; {err_b}"}

    hs300["date"] = pd.to_datetime(hs300["date"])
    hs300 = hs300[["date", "close"]].rename(columns={"close": "hs300"}).sort_values("date")

    # Build equal-weighted Broker & Insurer index (normalized qfq returns)
    def build_basket(group_list):
        rets = []
        for code_dot, _, _ in group_list:
            df = stock_dfs.get(code_dot)
            if df is not None and not df.empty:
                s = df.set_index("date")["close_qfq"].pct_change().rename(code_dot)
                rets.append(s)
        mat = pd.concat(rets, axis=1)
        avg_ret = mat.mean(axis=1)
        nav = (1.0 + avg_ret.fillna(0)).cumprod()
        return nav

    broker_nav = build_basket(BROKERS).rename("broker_nav").reset_index()
    insurer_nav = build_basket(INSURERS).rename("insurer_nav").reset_index()

    # 10Y CGB yield
    cn10_col = [c for c in bonds.columns if "中国国债收益率10年" in c][0]
    b_df = bonds[["日期", cn10_col]].rename(columns={"日期": "date", cn10_col: "cn10y"}).copy()
    b_df["date"] = pd.to_datetime(b_df["date"])
    b_df["cn10y"] = pd.to_numeric(b_df["cn10y"], errors="coerce")
    b_df = b_df.dropna().sort_values("date")

    # Merge master daily panel (2021-06-01 to 2026-12-18 so 60D MAs are warm by 2021-12-20)
    panel = hs300.merge(broker_nav, on="date", how="inner").merge(insurer_nav, on="date", how="inner")
    panel = pd.merge_asof(panel.sort_values("date"), b_df.sort_values("date"), on="date", direction="backward")

    # Market ADT proxy: Sina sh000001 + sz399001 volume (or close*volume proxy if amount absent)
    adt_source = "UNAVAILABLE"
    if sh_idx is not None and sz_idx is not None:
        sh_idx["date"] = pd.to_datetime(sh_idx["date"])
        sz_idx["date"] = pd.to_datetime(sz_idx["date"])
        # Check if 'amount' exists; Sina index daily usually has open/high/low/close/volume
        if "amount" in sh_idx.columns and "amount" in sz_idx.columns:
            sh_a = sh_idx[["date", "amount"]].rename(columns={"amount": "sh_a"})
            sz_a = sz_idx[["date", "amount"]].rename(columns={"amount": "sz_a"})
            adt_df = pd.merge(sh_a, sz_a, on="date", how="inner")
            adt_df["mkt_adt"] = adt_df["sh_a"].astype(float) + adt_df["sz_a"].astype(float)
            adt_source = "Sina sh000001+sz399001 amount"
        else:
            # Use close*volume turnover proxy for SH + SZ (since ratio MA20/MA60 is scale-invariant and closely tracks RMB turnover)
            sh_a = sh_idx[["date", "close", "volume"]].copy()
            sh_a["sh_pxv"] = sh_a["close"].astype(float) * sh_a["volume"].astype(float)
            sz_a = sz_idx[["date", "close", "volume"]].copy()
            sz_a["sz_pxv"] = sz_a["close"].astype(float) * sz_a["volume"].astype(float)
            adt_df = pd.merge(sh_a[["date", "sh_pxv"]], sz_a[["date", "sz_pxv"]], on="date", how="inner")
            adt_df["mkt_adt"] = adt_df["sh_pxv"] + adt_df["sz_pxv"]
            adt_source = "Sina sh000001+sz399001 close*volume proxy (scale-invariant MA20/MA60 ratio)"
        panel = panel.merge(adt_df[["date", "mkt_adt"]], on="date", how="left")
    else:
        panel["mkt_adt"] = np.nan

    # Compute forward 20D & 60D returns and max drawdowns
    for col in ["hs300", "broker_nav", "insurer_nav"]:
        panel[f"{col}_f20"] = panel[col].shift(-20) / panel[col] - 1.0
        panel[f"{col}_f60"] = panel[col].shift(-60) / panel[col] - 1.0
        # Forward 20D & 60D max drawdown from entry price
        arr = panel[col].values
        mdd20 = np.full(len(arr), np.nan)
        mdd60 = np.full(len(arr), np.nan)
        for i in range(len(arr)):
            if i + 20 < len(arr):
                mdd20[i] = np.min(arr[i + 1 : i + 21]) / arr[i] - 1.0
            if i + 60 < len(arr):
                mdd60[i] = np.min(arr[i + 1 : i + 61]) / arr[i] - 1.0
        panel[f"{col}_mdd20"] = mdd20
        panel[f"{col}_mdd60"] = mdd60

    # Signals
    panel["cn10y_chg20_bps"] = (panel["cn10y"] - panel["cn10y"].shift(20)) * 100.0
    panel["adt_ma20"] = panel["mkt_adt"].rolling(20).mean()
    panel["adt_ma60"] = panel["mkt_adt"].rolling(60).mean()
    panel["adt_ratio"] = panel["adt_ma20"] / panel["adt_ma60"]

    # Restrict evaluation window to 5 years: 2021-12-20 ~ 2026-12-18
    p5 = panel[panel["date"] >= pd.to_datetime("2021-12-20")].copy().reset_index(drop=True)

    def eval_signal(df_in, mask, target_col, label, cooldown=10):
        """Evaluate both all-days and de-clustered (cooldown=10 trading days) forward stats."""
        idxs = df_in.index[mask].tolist()
        # De-cluster to avoid overlapping consecutive day inflation
        picked = []
        last_i = -999
        for i in idxs:
            if i - last_i >= cooldown:
                picked.append(i)
                last_i = i
        sub = df_in.loc[picked].dropna(subset=[f"{target_col}_f20", "hs300_f20"])
        sub60 = df_in.loc[picked].dropna(subset=[f"{target_col}_f60", "hs300_f60"])
        if sub.empty:
            return {"label": label, "n_events": 0}
        ex20 = sub[f"{target_col}_f20"] - sub["hs300_f20"]
        ex60 = sub60[f"{target_col}_f60"] - sub60["hs300_f60"] if not sub60.empty else pd.Series(dtype=float)
        return {
            "label": label,
            "n_events": int(len(sub)),
            "abs_20d_win_pct": round(float((sub[f"{target_col}_f20"] > 0).mean() * 100), 1),
            "abs_20d_mean_pct": round(float(sub[f"{target_col}_f20"].mean() * 100), 2),
            "ex_20d_win_pct": round(float((ex20 > 0).mean() * 100), 1),
            "ex_20d_mean_pct": round(float(ex20.mean() * 100), 2),
            "mdd_20d_mean_pct": round(float(sub[f"{target_col}_mdd20"].mean() * 100), 2),
            "abs_60d_win_pct": round(float((sub60[f"{target_col}_f60"] > 0).mean() * 100), 1) if not sub60.empty else None,
            "abs_60d_mean_pct": round(float(sub60[f"{target_col}_f60"].mean() * 100), 2) if not sub60.empty else None,
            "ex_60d_win_pct": round(float((ex60 > 0).mean() * 100), 1) if not ex60.empty else None,
            "ex_60d_mean_pct": round(float(ex60.mean() * 100), 2) if not ex60.empty else None,
            "mdd_60d_mean_pct": round(float(sub60[f"{target_col}_mdd60"].mean() * 100), 2) if not sub60.empty else None,
        }

    rate_up = p5["cn10y_chg20_bps"] >= 15.0
    rate_dn = p5["cn10y_chg20_bps"] <= -15.0
    adt_surge = p5["adt_ratio"] >= 1.15

    macro_signals = {
        "rate_up_broker": eval_signal(p5, rate_up, "broker_nav", "10Y上行≥+15bps → 券商"),
        "rate_up_insurer": eval_signal(p5, rate_up, "insurer_nav", "10Y上行≥+15bps → 保险"),
        "rate_dn_broker": eval_signal(p5, rate_dn, "broker_nav", "10Y下行≤-15bps → 券商"),
        "rate_dn_insurer": eval_signal(p5, rate_dn, "insurer_nav", "10Y下行≤-15bps → 保险"),
        "adt_surge_broker": eval_signal(p5, adt_surge, "broker_nav", "ADT20/60≥1.15 → 券商"),
        "adt_surge_insurer": eval_signal(p5, adt_surge, "insurer_nav", "ADT20/60≥1.15 → 保险"),
    }

    # --- 3.3 Stock-level Low-PB (<30% 5Y rolling pct) + MA20 Guardrail ---
    # Compare: (A) PB_pct < 30% & Close >= MA20 (Above MA20) vs (B) PB_pct < 30% & Close < MA20 * 0.985 (Effective break)
    hs_map = hs300.set_index("date")["hs300"]
    hs_f20 = (hs_map.shift(-20) / hs_map - 1.0).rename("hs_f20")
    hs_f60 = (hs_map.shift(-60) / hs_map - 1.0).rename("hs_f60")

    ma20_records = {"above_ma20": [], "below_ma20": []}
    for code_dot, _, name in ALL_STOCKS:
        df = stock_dfs.get(code_dot)
        if df is None or df.empty:
            continue
        d = df.copy().sort_values("date").reset_index(drop=True)
        d["ma20"] = d["close_qfq"].rolling(20).mean()
        d["ma20_dev"] = d["close_qfq"] / d["ma20"] - 1.0
        # Rolling 5Y (1200 trading days) PB percentile (min_periods=250)
        d["pb_pct"] = d["pb"].rolling(1200, min_periods=250).apply(lambda x: (x <= x.iloc[-1]).mean() * 100.0, raw=False)
        d["f20"] = d["close_qfq"].shift(-20) / d["close_qfq"] - 1.0
        d["f60"] = d["close_qfq"].shift(-60) / d["close_qfq"] - 1.0
        arr = d["close_qfq"].values
        mdd20 = np.full(len(arr), np.nan)
        mdd60 = np.full(len(arr), np.nan)
        for i in range(len(arr)):
            if i + 20 < len(arr):
                mdd20[i] = np.min(arr[i + 1 : i + 21]) / arr[i] - 1.0
            if i + 60 < len(arr):
                mdd60[i] = np.min(arr[i + 1 : i + 61]) / arr[i] - 1.0
        d["mdd20"] = mdd20
        d["mdd60"] = mdd60
        d = d.merge(hs_f20.reset_index(), on="date", how="left").merge(hs_f60.reset_index(), on="date", how="left")
        d5 = d[d["date"] >= pd.to_datetime("2021-12-20")].reset_index(drop=True)

        # De-cluster per stock with 15-day cooldown
        for key, cond in [
            ("above_ma20", (d5["pb_pct"] < 30.0) & (d5["ma20_dev"] >= 0.0) & (d5["ma20_dev"] <= 0.12)),
            ("below_ma20", (d5["pb_pct"] < 30.0) & (d5["ma20_dev"] < -0.015)),
        ]:
            idxs = d5.index[cond].tolist()
            last_i = -999
            for i in idxs:
                if i - last_i >= 15:
                    row = d5.loc[i]
                    if pd.notna(row["f20"]) and pd.notna(row["hs_f20"]):
                        ma20_records[key].append({
                            "code": code_dot,
                            "group": "券商" if any(code_dot == b[0] for b in BROKERS) else "保险",
                            "f20": float(row["f20"]),
                            "ex20": float(row["f20"] - row["hs_f20"]),
                            "mdd20": float(row["mdd20"]),
                            "f60": float(row["f60"]) if pd.notna(row["f60"]) else np.nan,
                            "ex60": float(row["f60"] - row["hs_f60"]) if (pd.notna(row["f60"]) and pd.notna(row["hs_f60"])) else np.nan,
                            "mdd60": float(row["mdd60"]) if pd.notna(row["mdd60"]) else np.nan,
                        })
                        last_i = i

    def agg_recs(recs):
        if not recs:
            return {"n": 0}
        rdf = pd.DataFrame(recs)
        r60 = rdf.dropna(subset=["f60", "ex60"])
        return {
            "n_events": int(len(rdf)),
            "abs_20d_win_pct": round(float((rdf["f20"] > 0).mean() * 100), 1),
            "abs_20d_mean_pct": round(float(rdf["f20"].mean() * 100), 2),
            "ex_20d_win_pct": round(float((rdf["ex20"] > 0).mean() * 100), 1),
            "ex_20d_mean_pct": round(float(rdf["ex20"].mean() * 100), 2),
            "mdd_20d_mean_pct": round(float(rdf["mdd20"].mean() * 100), 2),
            "abs_60d_win_pct": round(float((r60["f60"] > 0).mean() * 100), 1) if not r60.empty else None,
            "abs_60d_mean_pct": round(float(r60["f60"].mean() * 100), 2) if not r60.empty else None,
            "ex_60d_win_pct": round(float((r60["ex60"] > 0).mean() * 100), 1) if not r60.empty else None,
            "ex_60d_mean_pct": round(float(r60["ex60"].mean() * 100), 2) if not r60.empty else None,
            "mdd_60d_mean_pct": round(float(r60["mdd60"].mean() * 100), 2) if not r60.empty else None,
        }

    ma20_summary = {
        "all_lowpb_above_ma20": agg_recs(ma20_records["above_ma20"]),
        "all_lowpb_below_ma20": agg_recs(ma20_records["below_ma20"]),
        "broker_lowpb_above_ma20": agg_recs([r for r in ma20_records["above_ma20"] if r["group"] == "券商"]),
        "broker_lowpb_below_ma20": agg_recs([r for r in ma20_records["below_ma20"] if r["group"] == "券商"]),
        "insurer_lowpb_above_ma20": agg_recs([r for r in ma20_records["above_ma20"] if r["group"] == "保险"]),
        "insurer_lowpb_below_ma20": agg_recs([r for r in ma20_records["below_ma20"] if r["group"] == "保险"]),
    }

    return {
        "adt_source": adt_source,
        "macro_signals": macro_signals,
        "ma20_guardrail": ma20_summary,
    }


def main():
    print(f"[{datetime.now().isoformat()}] Running Non-Bank Backtest & 5x5 Stress Test...")
    vault = load_local_vault()

    stock_dfs = {}
    for code_dot, sina_sym, name in ALL_STOCKS:
        print(f"  -> Fetching 10Y daily + BPS for {code_dot} ({name})...")
        df, err = fetch_stock_history_and_bps(code_dot, sina_sym)
        if df is not None:
            stock_dfs[code_dot] = df
            print(f"     rows={len(df)}, pb_valid={df['pb'].notna().sum()}, latest_pb={df['pb'].dropna().iloc[-1]:.2f}")
        else:
            print(f"     ERROR: {err}")

    print("  -> Computing Module 1 (PB Valuation Anchor & Episodes)...")
    m1 = compute_module1(stock_dfs, vault)
    pit_audit = audit_pit_bps_windows(stock_dfs)

    print("  -> Computing Module 2 (5x5 Stress Tests)...")
    m2 = compute_module2(vault)

    print("  -> Computing Module 3 (5Y Macro Correlation & MA20 Guardrail)...")
    m3 = compute_module3(stock_dfs)

    out = {
        "generated_at": datetime.now().isoformat(),
        "pit_policy": {
            "annual_YYYY1231": "next Apr 30 if actual disclosure date missing",
            "interim_YYYY0630": "Aug 31 if actual disclosure date missing",
            "q1_YYYY0331": "Apr 30",
            "q3_YYYY0930": "Oct 31",
        },
        "pit_bps_audit": pit_audit,
        "module1_valuation_anchor": m1,
        "module2_stress_5x5": m2,
        "module3_macro_timing": m3,
    }
    OUT_JSON.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nSaved full results to {OUT_JSON}")

    print("\n=== Module 1 Quick Summary ===")
    for code, v in m1.items():
        c10 = v.get("calc_10y") or {}
        print(f"  {code} {v['name']:4s} | PIT_PB={v.get('pb_primary')} | WindPB对照={v.get('pb_wind_lf')} | PIT10Y%={c10.get('pct')}% (min={c10.get('min')}, p10={c10.get('p10')}, med={c10.get('median')})")

    print("\n=== Module 3 Macro Signals ===")
    for k, v in (m3.get("macro_signals") or {}).items():
        print(f"  {v['label']:26s} | n={v.get('n_events')} | 20D abs={v.get('abs_20d_mean_pct')}% (win {v.get('abs_20d_win_pct')}%) ex={v.get('ex_20d_mean_pct')}% (win {v.get('ex_20d_win_pct')}%) | 60D ex={v.get('ex_60d_mean_pct')}% (win {v.get('ex_60d_win_pct')}%)")

    print("\n=== Module 3 MA20 Guardrail ===")
    for k, v in (m3.get("ma20_guardrail") or {}).items():
        print(f"  {k:26s} | n={v.get('n_events')} | 20D abs={v.get('abs_20d_mean_pct')}% (win {v.get('abs_20d_win_pct')}%) ex={v.get('ex_20d_mean_pct')}% (win {v.get('ex_20d_win_pct')}%) mdd={v.get('mdd_20d_mean_pct')}% | 60D ex={v.get('ex_60d_mean_pct')}% (win {v.get('ex_60d_win_pct')}%)")


if __name__ == "__main__":
    main()
