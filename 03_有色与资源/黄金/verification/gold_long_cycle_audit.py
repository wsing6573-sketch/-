#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
2027 A+H 黄金股深度研究 — 10–15 年长周期统计置信度升级脚本（gold_long_cycle_audit.py）。

三大核心长周期模块（消除单周期偏差，不做过度拟合）：
  1. 15年（2011–2026）宪法左侧四锚（严格 AND 布尔式）分阶段回测（2011–2015熊市 / 2018–2020主升 / 2022–2023加息镜像 / 2024–2026超级周期）
     + 5只A股黄金龙头15年 MA20 偏离区纪律回测（超万级样本）；
  2. 10–15年历史分位带：GDX/GLD 15年分位、CBOE黄金波动率指数(GVZ) 15年分位、紫金(10Y+)/山东(2018–2026) A/H溢价历史分位、
     以及 MarketDataVault Wind 5年 PB/PE 分位带；
  3. 15年真实“衰退级金涨铜跌（COMEX铜 60日跌 >15% 且 COMEX金 60日 >0%）”窗口实盘交叉检验纯金股 vs 铜金双主业。

输出：
  - verification/gold_long_cycle_results.json
"""

from __future__ import annotations

import io
import json
import sys
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd

SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPT_DIR.parent
VAULT_DIR = Path("/Users/xing/Projects/MarketDataVault")

if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import data_utils as du  # noqa: E402

OUT_JSON = SCRIPT_DIR / "gold_long_cycle_results.json"

YF_A_STOCKS = [
    ("601899.SH", "601899.SS", "紫金矿业", "铜金双主业"),
    ("600489.SH", "600489.SS", "中金黄金", "金铜混合"),
    ("600547.SH", "600547.SS", "山东黄金", "纯金高弹性"),
    ("600988.SH", "600988.SS", "赤峰黄金", "纯金高弹性"),
    ("000975.SZ", "000975.SZ", "山金国际", "纯金低成本"),
]

YF_H_STOCKS = [
    ("02899.HK", "2899.HK", "紫金矿业(H)"),
    ("01787.HK", "1787.HK", "山东黄金(H)"),
    ("01818.HK", "1818.HK", "招金矿业(H)"),
]


def fetch_fred_dfii10() -> Optional[pd.Series]:
    """从 FRED 官方 CSV 端点拉取 2010–2026 美国 10 年期 TIPS 实际收益率（DFII10）。"""
    url = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=DFII10"
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=20) as resp:
            text = resp.read().decode("utf-8")
        df = pd.read_csv(io.StringIO(text))
        dcol, vcol = df.columns[0], df.columns[1]
        df[dcol] = pd.to_datetime(df[dcol], errors="coerce")
        df[vcol] = pd.to_numeric(df[vcol], errors="coerce")
        df = df.dropna()
        s = df.set_index(dcol)[vcol].sort_index()
        s = s[s.index >= "2010-06-01"]
        return s
    except Exception as exc:
        print(f"  [WARN] FRED DFII10 fetch failed: {exc}")
        return None


def load_vault_tips_fallback() -> Optional[pd.Series]:
    p = VAULT_DIR / "wind_vault" / "commodity_edb.json"
    if not p.exists():
        return None
    edb = json.loads(p.read_text(encoding="utf-8")).get("items", {})
    metrics = ((edb.get("gold_real_yield") or {}).get("data") or {}).get("metrics") or []
    for m in metrics:
        if "实际收益率" in str((m.get("meta") or {}).get("name", "")):
            rows = []
            for d, v in zip(m.get("date") or [], m.get("value") or []):
                fv = du._to_float(v)
                if fv is not None:
                    rows.append((pd.to_datetime(str(d)), fv))
            if rows:
                return pd.Series(dict(rows)).sort_index()
    return None


def fetch_yf_15y() -> Dict[str, pd.Series]:
    import yfinance as yf  # type: ignore

    tickers = {
        "GLD": "GLD",
        "GDX": "GDX",
        "DXY": "DX-Y.NYB",
        "GOLD": "GC=F",
        "COPPER": "HG=F",
        "GVZ": "^GVZ",
        "HKDCNY": "HKDCNY=X",
        "USDCNY": "CNY=X",
    }
    for code, ysym, _, _ in YF_A_STOCKS:
        tickers[code] = ysym
    for code, ysym, _ in YF_H_STOCKS:
        tickers[code] = ysym

    out: Dict[str, pd.Series] = {}
    for key, sym in tickers.items():
        df, err = du.safe_call(f"yf15_{key}", yf.download, sym, start="2010-06-01", end="2026-12-21", progress=False, auto_adjust=False)
        if df is not None and not df.empty:
            if isinstance(df.columns, pd.MultiIndex):
                df.columns = [c[0] for c in df.columns]
            # Use Adj Close for return/MA20 backtests? Wait: for A/H premium we need unadjusted Close!
            # Store Close here; for A-share return backtests we'll prefer Adj Close when available via separate dict.
            s = df["Close"].dropna().astype(float)
            s.index = pd.to_datetime(s.index).tz_localize(None)
            out[key] = s.sort_index()
            if "Adj Close" in df.columns:
                sa = df["Adj Close"].dropna().astype(float)
                sa.index = pd.to_datetime(sa.index).tz_localize(None)
                out[f"{key}__ADJ"] = sa.sort_index()
        else:
            print(f"  [WARN] yf15 {key} ({sym}) failed: {err}")
    return out


def percentile_rank(series: pd.Series, val: float) -> float:
    arr = series.dropna().values
    if len(arr) == 0:
        return float("nan")
    return round(float((arr <= val).mean() * 100.0), 1)


def run_module1_15y_backtests(series: Dict[str, pd.Series], tips: Optional[pd.Series], tips_src: str) -> Dict[str, Any]:
    """模块1：15年四锚分阶段回测（严格 AND 布尔式）+ 5只A股15年 MA20 偏离区纪律回测。"""
    out: Dict[str, Any] = {"tips_source": tips_src, "four_anchors_15y": None, "ma20_15y_ashare": None}

    # 1A. Four Anchors 15Y across 4 macro regimes
    if tips is not None and all(k in series for k in ["DXY", "GLD", "GDX"]):
        panel = pd.DataFrame({
            "TIPS": tips,
            "DXY": series["DXY"],
            "GLD": series["GLD"],
            "GDX": series["GDX"],
        }).ffill().dropna()
        panel = panel[panel.index >= "2011-01-01"].copy()
        panel["RATIO"] = panel["GDX"] / panel["GLD"]
        # 严格 AND 布尔式（与 v2.2 verify_claims.py 100% 对齐）
        b_tips = (panel["TIPS"].diff(20) < 0) & (panel["TIPS"] < panel["TIPS"].rolling(20).mean())
        b_dxy = (panel["DXY"].pct_change(20) < 0) & (panel["DXY"] < panel["DXY"].rolling(20).mean())
        b_gld = (panel["GLD"].pct_change(20) > 0) & (panel["GLD"] > panel["GLD"].rolling(20).mean())
        b_rat = (panel["RATIO"].pct_change(20) > 0) & (panel["RATIO"] > panel["RATIO"].rolling(20).mean())
        panel["score"] = b_tips.astype(int) + b_dxy.astype(int) + b_gld.astype(int) + b_rat.astype(int)
        panel["gdx_fwd20"] = (panel["GDX"].shift(-20) / panel["GDX"] - 1.0) * 100.0
        panel["gdx_fwd60"] = (panel["GDX"].shift(-60) / panel["GDX"] - 1.0) * 100.0
        panel["gld_fwd20"] = (panel["GLD"].shift(-20) / panel["GLD"] - 1.0) * 100.0
        panel["gld_fwd60"] = (panel["GLD"].shift(-60) / panel["GLD"] - 1.0) * 100.0

        windows = [
            ("全周期 (2011–2026)", "2011-01-01", "2026-12-31"),
            ("熊市杀估值 (2011–2015)", "2011-01-01", "2015-12-31"),
            ("滞胀/降息主升 (2018–2020)", "2018-01-01", "2020-12-31"),
            ("暴力加息镜像 (2022–2023)", "2022-01-01", "2023-12-31"),
            ("超级周期 (2024–2026)", "2024-01-01", "2026-12-31"),
        ]
        by_window = {}
        for label, s_dt, e_dt in windows:
            wdf = panel[(panel.index >= s_dt) & (panel.index <= e_dt)]
            if len(wdf) < 40:
                continue
            reg = {}
            for rname, mask in [("共振(≥3/4)", wdf["score"] >= 3), ("未共振(<3/4)", wdf["score"] < 3)]:
                sub = wdf.loc[mask]
                g20, g60 = sub["gdx_fwd20"].dropna(), sub["gdx_fwd60"].dropna()
                l20, l60 = sub["gld_fwd20"].dropna(), sub["gld_fwd60"].dropna()
                reg[rname] = {
                    "days": int(len(sub)),
                    "gdx_win20_pct": round(float((g20 > 0).mean() * 100.0), 1) if len(g20) else None,
                    "gdx_avg20_pct": round(float(g20.mean()), 2) if len(g20) else None,
                    "gdx_win60_pct": round(float((g60 > 0).mean() * 100.0), 1) if len(g60) else None,
                    "gdx_avg60_pct": round(float(g60.mean()), 2) if len(g60) else None,
                    "gld_avg20_pct": round(float(l20.mean()), 2) if len(l20) else None,
                    "gld_avg60_pct": round(float(l60.mean()), 2) if len(l60) else None,
                }
            by_window[label] = reg
        out["four_anchors_15y"] = {
            "date_range": f"{panel.index[0].date()} 至 {panel.index[-1].date()}",
            "total_days": int(len(panel)),
            "by_window": by_window,
        }

    # 1B. 15Y MA20 zone backtest across 5 A-share gold stocks (using Adj Close)
    buckets = {
        "站稳MA20甜蜜带 (0%~+12%)": {"r20": [], "r60": []},
        "防抖缓冲带 (-1.5%~0%)": {"r20": [], "r60": []},
        "弱势破位接飞刀 (<-1.5%)": {"r20": [], "r60": []},
        "过热追高区 (>+12%)": {"r20": [], "r60": []},
    }
    for code, _, name, _ in YF_A_STOCKS:
        s = series.get(f"{code}__ADJ")
        if s is None or len(s) < 250:
            s = series.get(code)
        if s is None or len(s) < 250:
            continue
        s = s[s.index >= "2011-01-01"]
        ma20 = s.rolling(20).mean()
        dev = (s / ma20 - 1.0) * 100.0
        f20 = (s.shift(-20) / s - 1.0) * 100.0
        f60 = (s.shift(-60) / s - 1.0) * 100.0
        for label, mask in [
            ("站稳MA20甜蜜带 (0%~+12%)", (dev >= 0.0) & (dev <= 12.0)),
            ("防抖缓冲带 (-1.5%~0%)", (dev >= -1.5) & (dev < 0.0)),
            ("弱势破位接飞刀 (<-1.5%)", dev < -1.5),
            ("过热追高区 (>+12%)", dev > 12.0),
        ]:
            buckets[label]["r20"].extend(f20.loc[mask].dropna().tolist())
            buckets[label]["r60"].extend(f60.loc[mask].dropna().tolist())

    agg_ma = {}
    for label, vals in buckets.items():
        r20, r60 = np.array(vals["r20"], dtype=float), np.array(vals["r60"], dtype=float)
        agg_ma[label] = {
            "samples_20d": int(len(r20)),
            "win_rate_20d_pct": round(float((r20 > 0).mean() * 100.0), 1) if len(r20) else None,
            "avg_ret_20d_pct": round(float(r20.mean()), 2) if len(r20) else None,
            "samples_60d": int(len(r60)),
            "win_rate_60d_pct": round(float((r60 > 0).mean() * 100.0), 1) if len(r60) else None,
            "avg_ret_60d_pct": round(float(r60.mean()), 2) if len(r60) else None,
        }
    out["ma20_15y_ashare"] = agg_ma
    return out


def run_module2_percentiles(series: Dict[str, pd.Series]) -> Dict[str, Any]:
    """模块2：10–15年 GDX/GLD 分位、GVZ 分位、紫金/山东 A/H 溢价历史分位、Wind 5Y PB/PE 分位带。"""
    out: Dict[str, Any] = {}

    # 2A. GDX/GLD 15Y percentile
    if "GDX" in series and "GLD" in series:
        df = pd.DataFrame({"GDX": series["GDX"], "GLD": series["GLD"]}).dropna()
        df = df[df.index >= "2011-01-01"]
        ratio = df["GDX"] / df["GLD"]
        cur = float(ratio.iloc[-1])
        out["gdx_gld_15y"] = {
            "date_range": f"{ratio.index[0].date()} 至 {ratio.index[-1].date()}",
            "latest_val": round(cur, 4),
            "percentile_15y_pct": percentile_rank(ratio, cur),
            "min_15y": round(float(ratio.min()), 4),
            "p25_15y": round(float(ratio.quantile(0.25)), 4),
            "median_15y": round(float(ratio.median()), 4),
            "p75_15y": round(float(ratio.quantile(0.75)), 4),
            "max_15y": round(float(ratio.max()), 4),
        }

    # 2B. GVZ (Gold Volatility Index) 15Y percentile
    if "GVZ" in series:
        gvz = series["GVZ"][series["GVZ"].index >= "2011-01-01"].dropna()
        if len(gvz) > 100:
            cur = float(gvz.iloc[-1])
            out["gvz_15y"] = {
                "date_range": f"{gvz.index[0].date()} 至 {gvz.index[-1].date()}",
                "latest_val": round(cur, 2),
                "percentile_15y_pct": percentile_rank(gvz, cur),
                "median_15y": round(float(gvz.median()), 2),
                "p75_15y": round(float(gvz.quantile(0.75)), 2),
                "p90_15y": round(float(gvz.quantile(0.90)), 2),
                "max_15y": round(float(gvz.max()), 2),
            }

    # 2C. Historical A/H Premium Percentiles (Zijin 10Y+, Shandong 2018-2026)
    fx_hkd = series.get("HKDCNY")
    if fx_hkd is None and "USDCNY" in series:
        fx_hkd = series["USDCNY"] / 7.78
    ah_hist: Dict[str, Any] = {}
    if fx_hkd is not None:
        for nm, ac, hc, start_dt in [("紫金矿业", "601899.SH", "02899.HK", "2016-01-01"), ("山东黄金", "600547.SH", "01787.HK", "2018-10-01")]:
            if ac in series and hc in series:
                df = pd.DataFrame({"A": series[ac], "H": series[hc], "FX": fx_hkd}).ffill().dropna()
                df = df[(df.index >= start_dt) & (df["A"] > 0) & (df["H"] > 0) & (df["FX"] > 0.7) & (df["FX"] < 1.1)]
                if len(df) >= 200:
                    prem = (df["A"] / (df["H"] * df["FX"]) - 1.0) * 100.0
                    cur = float(prem.iloc[-1])
                    ah_hist[nm] = {
                        "date_range": f"{prem.index[0].date()} 至 {prem.index[-1].date()}",
                        "days": int(len(prem)),
                        "latest_prem_pct": round(cur, 2),
                        "hist_percentile_pct": percentile_rank(prem, cur),
                        "p10_pct": round(float(prem.quantile(0.10)), 2),
                        "p25_pct": round(float(prem.quantile(0.25)), 2),
                        "median_pct": round(float(prem.median()), 2),
                        "p75_pct": round(float(prem.quantile(0.75)), 2),
                        "p90_pct": round(float(prem.quantile(0.90)), 2),
                    }
    out["ah_premium_hist"] = ah_hist

    # 2D. Wind 5Y PB/PE Percentile Bands from MarketDataVault
    vb_path = VAULT_DIR / "wind_vault" / "valuation_band_220.json"
    vb_out: Dict[str, Any] = {}
    if vb_path.exists():
        vb_items = json.loads(vb_path.read_text(encoding="utf-8")).get("items", {})
        for code, _, name, _ in YF_A_STOCKS:
            x = vb_items.get(code)
            if x:
                vb_out[name] = {
                    "code": code,
                    "pb_lf": round(float(x["pb_lf"]), 2),
                    "pb_pct_5y": round(float(x["pb_pct_5y"]), 1),
                    "pb_median_5y": round(float(x["pb_median_5y"]), 2),
                    "pe_pct_5y": round(float(x["pe_pct_5y"]), 1),
                    "source": "MarketDataVault Wind (valuation_band_220)",
                }
    out["wind_5y_valuation_bands"] = vb_out
    return out


def run_module3_true_recession_stagflation(series: Dict[str, pd.Series]) -> Dict[str, Any]:
    """模块3：15年真实衰退级“金涨铜跌（COMEX铜 60日跌 >15% 且 COMEX金 60日 >0%）”窗口实证。"""
    if "GOLD" not in series or "COPPER" not in series:
        return {"status": "UNVERIFIABLE"}

    gc = pd.DataFrame({"GOLD": series["GOLD"], "COPPER": series["COPPER"]}).ffill().dropna()
    gc = gc[gc.index >= "2011-01-01"].copy()
    gc["g60"] = gc["GOLD"].pct_change(60) * 100.0
    gc["c60"] = gc["COPPER"].pct_change(60) * 100.0

    results = {}
    for label, c_thresh in [("衰退级深跌 (60D铜<-15% & 金>0%)", -15.0), ("中度滞胀回调 (60D铜<-10% & 金>0%)", -10.0)]:
        mask = (gc["c60"] < c_thresh) & (gc["g60"] > 0.0)
        dates = gc.index[mask]
        years_hit = sorted(list({int(d.year) for d in dates}))
        by_stock = {}
        for code, _, name, cat in YF_A_STOCKS:
            s = series.get(f"{code}__ADJ")
            if s is None:
                s = series.get(code)
            if s is None:
                continue
            r60 = s.pct_change(60) * 100.0
            common = r60.index.intersection(dates)
            vals = r60.loc[common].dropna()
            if len(vals) >= 5:
                by_stock[name] = {
                    "category": cat,
                    "samples": int(len(vals)),
                    "avg_60d_ret_pct": round(float(vals.mean()), 2),
                    "median_60d_ret_pct": round(float(vals.median()), 2),
                    "win_60d_pct": round(float((vals > 0).mean() * 100.0), 1),
                }
        pure_vals = [v["avg_60d_ret_pct"] for k, v in by_stock.items() if k in {"山东黄金", "赤峰黄金", "山金国际"}]
        mix_vals = [v["avg_60d_ret_pct"] for k, v in by_stock.items() if k in {"紫金矿业", "中金黄金"}]
        pure_avg = round(float(np.mean(pure_vals)), 2) if pure_vals else None
        mix_avg = round(float(np.mean(mix_vals)), 2) if mix_vals else None
        results[label] = {
            "matched_days": int(len(dates)),
            "years_hit": years_hit,
            "by_stock": by_stock,
            "pure_gold_avg_60d_pct": pure_avg,
            "copper_gold_avg_60d_pct": mix_avg,
            "pure_minus_mix_excess_pct": round(pure_avg - mix_avg, 2) if (pure_avg is not None and mix_avg is not None) else None,
        }
    return results


def main() -> None:
    run_ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    print(f"[{run_ts}] Starting 15-Year Long-Cycle Audit (2011-2026)...")

    print("[1/4] Fetching FRED DFII10 (10Y TIPS) & 15Y Yahoo Finance series...")
    tips = fetch_fred_dfii10()
    if tips is not None and len(tips) >= 2000:
        tips_src = f"FRED DFII10 ({tips.index[0].date()} 至 {tips.index[-1].date()}, n={len(tips)})"
    else:
        tips = load_vault_tips_fallback()
        tips_src = f"MarketDataVault Wind EDB fallback (n={len(tips) if tips is not None else 0})"
    print(f"  -> TIPS source: {tips_src}")

    series = fetch_yf_15y()
    print(f"  -> Fetched {len([k for k in series if not k.endswith('__ADJ')])} tickers from Yahoo Finance.")

    print("[2/4] Running Module 1: 15Y Four Anchors (4 regimes) & MA20 Discipline Backtest...")
    m1 = run_module1_15y_backtests(series, tips, tips_src)

    print("[3/4] Running Module 2: 10-15Y Historical Percentile Bands (GDX/GLD, GVZ, A/H, PB)...")
    m2 = run_module2_percentiles(series)

    print("[4/4] Running Module 3: 15Y True Recession Gold-Up/Copper-Down Empirical Test...")
    m3 = run_module3_true_recession_stagflation(series)

    payload = {
        "run_timestamp": run_ts,
        "module1_15y_backtests": m1,
        "module2_percentile_bands": m2,
        "module3_true_recession_stagflation": m3,
    }
    OUT_JSON.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n[DONE] Saved -> {OUT_JSON}")
    print("\n=== SUMMARY ===")
    if m1.get("four_anchors_15y"):
        print("Four Anchors 15Y:", json.dumps(m1["four_anchors_15y"]["by_window"], ensure_ascii=False, indent=2))
    print("\nMA20 15Y A-share:", json.dumps(m1["ma20_15y_ashare"], ensure_ascii=False, indent=2))
    print("\nPercentiles:", json.dumps(m2, ensure_ascii=False, indent=2))
    print("\nTrue Recession Stagflation:", json.dumps(m3, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
