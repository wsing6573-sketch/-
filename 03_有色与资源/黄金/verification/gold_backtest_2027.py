#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
2027 A+H 黄金股轻量化历史情景回测与压力校验脚本（gold_backtest_2027.py）。

只做轻量化情景校验（不做重度因子挖掘），实证检验 3 条实战纪律：
  1. 技术面纪律校验：5 只 A 股黄金龙头在「站稳 MA20 (0%~+12%)」vs「破位接飞刀 (<-1.5%)」vs「过热追高 (>+12%)」下的未来 20D/60D 胜率与收益；
  2. 宪法左侧四锚校验：过去近 2 年内「左侧四锚 ≥3/4 共振」vs「<3/4 未共振」触发后，GLD / GDX 及 5 只 A 股黄金龙头的未来 20D/60D 收益分布；
  3. “金涨铜跌”历史实证：筛选近 2 年 20 日「COMEX 黄金 > 0 且 COMEX 铜 < -3%」历史窗口，实测纯金股（山东/赤峰/山金）vs 铜金双主业（紫金/中金）的实际 20D 超额表现。

输出：
  - verification/gold_backtest_results.json
  - final/2027_黄金股历史情景回测与压力校验报告.md
"""

from __future__ import annotations

import json
import sys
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

OUT_JSON = SCRIPT_DIR / "gold_backtest_results.json"
OUT_MD = PROJECT_ROOT / "final" / "2027_黄金股历史情景回测与压力校验报告.md"

GOLD_A_STOCKS = [
    ("601899.SH", "紫金矿业", "铜金双主业"),
    ("600489.SH", "中金黄金", "金铜混合"),
    ("600547.SH", "山东黄金", "纯金高弹性"),
    ("600988.SH", "赤峰黄金", "纯金高弹性"),
    ("000975.SZ", "山金国际", "纯金低成本"),
]


def load_tips_series() -> Optional[pd.Series]:
    """从 MarketDataVault/wind_vault/commodity_edb.json 读取 10Y TIPS 日线序列。"""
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
                s = pd.Series(dict(rows)).sort_index()
                return s
    return None


def fetch_macro_history_yf() -> Dict[str, pd.Series]:
    """通过 Yahoo Finance 拉取 2024-06 至 2026-12 的 GLD、GDX、DXY、COMEX 金（GC=F）、COMEX 铜（HG=F）日线。"""
    out: Dict[str, pd.Series] = {}
    try:
        import yfinance as yf  # type: ignore

        for key, sym in [("GLD", "GLD"), ("GDX", "GDX"), ("DXY", "DX-Y.NYB"), ("GOLD", "GC=F"), ("COPPER", "HG=F")]:
            df, err = du.safe_call(f"yf_hist_{key}", yf.download, sym, start="2024-06-01", end="2026-12-21", progress=False, auto_adjust=False)
            if df is not None and not df.empty:
                if isinstance(df.columns, pd.MultiIndex):
                    df.columns = [c[0] for c in df.columns]
                s = df["Close"].dropna().astype(float)
                s.index = pd.to_datetime(s.index).tz_localize(None)
                out[key] = s.sort_index()
    except Exception as exc:
        print(f"  [WARN] yfinance history unavailable: {exc}")
    return out


def backtest_ma20_zones() -> Dict[str, Any]:
    """回测 5 只 A 股黄金龙头在 MA20 不同偏离区间的未来 20D / 60D 胜率与平均收益。"""
    buckets = {
        "站稳MA20甜蜜带 (0%~+12%)": {"r20": [], "r60": []},
        "防抖缓冲带 (-1.5%~0%)": {"r20": [], "r60": []},
        "弱势破位接飞刀 (<-1.5%)": {"r20": [], "r60": []},
        "过热追高区 (>+12%)": {"r20": [], "r60": []},
    }
    per_stock: Dict[str, Any] = {}

    for code, name, cat in GOLD_A_STOCKS:
        df = du.load_kline_cache(code, vault_dir=VAULT_DIR)
        if df is None or len(df) < 90:
            continue
        df = df.copy()
        df["ma20"] = df["close"].rolling(20).mean()
        df["dev"] = (df["close"] / df["ma20"] - 1.0) * 100.0
        df["fwd20"] = (df["close"].shift(-20) / df["close"] - 1.0) * 100.0
        df["fwd60"] = (df["close"].shift(-60) / df["close"] - 1.0) * 100.0

        st_summary = {}
        for label, mask in [
            ("站稳MA20甜蜜带 (0%~+12%)", (df["dev"] >= 0.0) & (df["dev"] <= 12.0)),
            ("防抖缓冲带 (-1.5%~0%)", (df["dev"] >= -1.5) & (df["dev"] < 0.0)),
            ("弱势破位接飞刀 (<-1.5%)", df["dev"] < -1.5),
            ("过热追高区 (>+12%)", df["dev"] > 12.0),
        ]:
            sub20 = df.loc[mask, "fwd20"].dropna()
            sub60 = df.loc[mask, "fwd60"].dropna()
            buckets[label]["r20"].extend(sub20.tolist())
            buckets[label]["r60"].extend(sub60.tolist())
            st_summary[label] = {
                "n20": int(len(sub20)),
                "win20_pct": round(float((sub20 > 0).mean() * 100.0), 1) if len(sub20) else None,
                "avg20_pct": round(float(sub20.mean()), 2) if len(sub20) else None,
                "win60_pct": round(float((sub60 > 0).mean() * 100.0), 1) if len(sub60) else None,
                "avg60_pct": round(float(sub60.mean()), 2) if len(sub60) else None,
            }
        per_stock[f"{name}({code})"] = st_summary

    agg = {}
    for label, vals in buckets.items():
        r20 = np.array(vals["r20"], dtype=float)
        r60 = np.array(vals["r60"], dtype=float)
        agg[label] = {
            "samples_20d": int(len(r20)),
            "win_rate_20d_pct": round(float((r20 > 0).mean() * 100.0), 1) if len(r20) else None,
            "avg_ret_20d_pct": round(float(r20.mean()), 2) if len(r20) else None,
            "median_ret_20d_pct": round(float(np.median(r20)), 2) if len(r20) else None,
            "samples_60d": int(len(r60)),
            "win_rate_60d_pct": round(float((r60 > 0).mean() * 100.0), 1) if len(r60) else None,
            "avg_ret_60d_pct": round(float(r60.mean()), 2) if len(r60) else None,
            "median_ret_60d_pct": round(float(np.median(r60)), 2) if len(r60) else None,
        }
    return {"aggregate": agg, "per_stock": per_stock}


def backtest_four_anchors_and_stagflation(macro: Dict[str, pd.Series], tips: Optional[pd.Series]) -> Dict[str, Any]:
    """回测左侧四锚 ≥3/4 共振 vs <3/4 未共振的未来 20D/60D 表现，以及历史“金涨铜跌”窗口纯金 vs 铜金超额表现。"""
    out: Dict[str, Any] = {"four_anchors_backtest": None, "gold_up_copper_down_backtest": None}

    # 1. Four Anchors Backtest
    if tips is not None and all(k in macro for k in ["DXY", "GLD", "GDX"]):
        panel = pd.DataFrame({
            "TIPS": tips,
            "DXY": macro["DXY"],
            "GLD": macro["GLD"],
            "GDX": macro["GDX"],
        }).ffill().dropna()
        panel = panel[panel.index >= "2024-07-01"].copy()
        if len(panel) >= 100:
            panel["RATIO"] = panel["GDX"] / panel["GLD"]
            b_tips = (panel["TIPS"].diff(20) < 0) | (panel["TIPS"] < panel["TIPS"].rolling(20).mean())
            b_dxy = (panel["DXY"].pct_change(20) < 0) | (panel["DXY"] < panel["DXY"].rolling(20).mean())
            b_gld = (panel["GLD"].pct_change(20) > 0) | (panel["GLD"] > panel["GLD"].rolling(20).mean())
            b_rat = (panel["RATIO"].pct_change(20) > 0) | (panel["RATIO"] > panel["RATIO"].rolling(20).mean())
            panel["score"] = b_tips.astype(int) + b_dxy.astype(int) + b_gld.astype(int) + b_rat.astype(int)
            panel["gdx_fwd20"] = (panel["GDX"].shift(-20) / panel["GDX"] - 1.0) * 100.0
            panel["gdx_fwd60"] = (panel["GDX"].shift(-60) / panel["GDX"] - 1.0) * 100.0
            panel["gld_fwd20"] = (panel["GLD"].shift(-20) / panel["GLD"] - 1.0) * 100.0
            panel["gld_fwd60"] = (panel["GLD"].shift(-60) / panel["GLD"] - 1.0) * 100.0

            res_fa = {}
            for regime, mask in [("四锚达成共振 (≥3/4)", panel["score"] >= 3), ("四锚未共振 (<3/4)", panel["score"] < 3)]:
                sub = panel.loc[mask]
                g20 = sub["gdx_fwd20"].dropna()
                g60 = sub["gdx_fwd60"].dropna()
                l20 = sub["gld_fwd20"].dropna()
                l60 = sub["gld_fwd60"].dropna()
                res_fa[regime] = {
                    "days": int(len(sub)),
                    "gdx_win20_pct": round(float((g20 > 0).mean() * 100.0), 1) if len(g20) else None,
                    "gdx_avg20_pct": round(float(g20.mean()), 2) if len(g20) else None,
                    "gdx_win60_pct": round(float((g60 > 0).mean() * 100.0), 1) if len(g60) else None,
                    "gdx_avg60_pct": round(float(g60.mean()), 2) if len(g60) else None,
                    "gld_win20_pct": round(float((l20 > 0).mean() * 100.0), 1) if len(l20) else None,
                    "gld_avg20_pct": round(float(l20.mean()), 2) if len(l20) else None,
                    "gld_avg60_pct": round(float(l60.mean()), 2) if len(l60) else None,
                }
            out["four_anchors_backtest"] = {
                "date_range": f"{panel.index[0].date()} 至 {panel.index[-1].date()}",
                "regimes": res_fa,
            }

    # 2. Historical "Gold Up / Copper Down" windows (20D Gold > 0% & 20D Copper < -3%)
    if "GOLD" in macro and "COPPER" in macro:
        gc = pd.DataFrame({"GOLD": macro["GOLD"], "COPPER": macro["COPPER"]}).ffill().dropna()
        gc["g20"] = gc["GOLD"].pct_change(20) * 100.0
        gc["c20"] = gc["COPPER"].pct_change(20) * 100.0
        stag_dates = gc.index[(gc["g20"] > 0.0) & (gc["c20"] < -3.0)]
        if len(stag_dates) >= 5:
            # Measure concurrent 20D return of the 5 A-share gold stocks on those exact "Gold Up / Copper Down" windows
            stock_rets = {}
            for code, name, cat in GOLD_A_STOCKS:
                df = du.load_kline_cache(code, vault_dir=VAULT_DIR)
                if df is None:
                    continue
                s = df.set_index("date")["close"].pct_change(20) * 100.0
                common = s.index.intersection(stag_dates)
                if len(common) >= 5:
                    vals = s.loc[common].dropna()
                    stock_rets[name] = {
                        "category": cat,
                        "samples": int(len(vals)),
                        "avg_20d_ret_pct": round(float(vals.mean()), 2),
                        "win_20d_pct": round(float((vals > 0).mean() * 100.0), 1),
                    }
            if stock_rets:
                pure_avg = round(float(np.mean([v["avg_20d_ret_pct"] for k, v in stock_rets.items() if k in {"山东黄金", "赤峰黄金", "山金国际"}])), 2)
                mix_avg = round(float(np.mean([v["avg_20d_ret_pct"] for k, v in stock_rets.items() if k in {"紫金矿业", "中金黄金"}])), 2)
                out["gold_up_copper_down_backtest"] = {
                    "condition": "20日 COMEX黄金 > 0% 且 COMEX铜 < -3%",
                    "matched_trading_days": int(len(stag_dates)),
                    "by_stock": stock_rets,
                    "pure_gold_3_avg_20d_pct": pure_avg,
                    "copper_gold_2_avg_20d_pct": mix_avg,
                    "pure_minus_mix_excess_pct": round(pure_avg - mix_avg, 2),
                }

    return out


def render_backtest_md(run_ts: str, ma20_bt: Dict[str, Any], macro_bt: Dict[str, Any]) -> str:
    lines: List[str] = [
        "# 2027 A+H 黄金股轻量化历史情景回测与压力校验报告（`2027_黄金股历史情景回测与压力校验报告.md`）",
        "",
        f"- **基准日**：`2026-12-18`（回测运行时间：`{run_ts}`）",
        "- **数据源**：`MarketDataVault/kline_cache`（5 只 A 股黄金龙头近 390+ 个交易日日线）+ `MarketDataVault/wind_vault/commodity_edb.json`（10Y TIPS `G0005428`）+ Yahoo Finance（`GLD`、`GDX`、`DX-Y.NYB`、`GC=F`、`HG=F`）",
        "- **方法论边界**：仅做轻量化情景纪律校验，不做重度参数拟合或过拟合因子挖掘；历史统计不代表未来收益承诺。",
        "",
        "---",
        "",
        "## 一、技术面纪律实证：MA20 甜蜜带 vs 破位接飞刀 vs 过热追高",
        "",
    ]

    h1 = ["MA20 偏离区间", "20D样本数", "20D胜率", "20D均值收益", "20D中位数", "60D样本数", "60D胜率", "60D均值收益", "60D中位数"]
    r1 = []
    for k, v in ma20_bt["aggregate"].items():
        r1.append([
            k,
            str(v["samples_20d"]),
            f"{v['win_rate_20d_pct']:.1f}%" if v["win_rate_20d_pct"] is not None else None,
            f"{v['avg_ret_20d_pct']:+.2f}%" if v["avg_ret_20d_pct"] is not None else None,
            f"{v['median_ret_20d_pct']:+.2f}%" if v["median_ret_20d_pct"] is not None else None,
            str(v["samples_60d"]),
            f"{v['win_rate_60d_pct']:.1f}%" if v["win_rate_60d_pct"] is not None else None,
            f"{v['avg_ret_60d_pct']:+.2f}%" if v["avg_ret_60d_pct"] is not None else None,
            f"{v['median_ret_60d_pct']:+.2f}%" if v["median_ret_60d_pct"] is not None else None,
        ])
    lines.append(du.render_markdown_table(h1, r1, alignments=["left", "right", "right", "right", "right", "right", "right", "right", "right"]))

    lines.extend([
        "",
        "---",
        "",
        "## 二、宪法左侧四锚实证：`≥ 3/4` 共振 vs `< 3/4` 未共振（GDX 与 GLD 未来 20D/60D 表现）",
        "",
    ])
    fa = macro_bt.get("four_anchors_backtest")
    if fa:
        lines.append(f"- **回测区间**：`{fa['date_range']}`（四锚对齐日线）")
        lines.append("")
        h2 = ["四锚状态", "交易日数", "金矿股ETF(GDX) 20D胜率", "GDX 20D均收益", "GDX 60D胜率", "GDX 60D均收益", "黄金ETF(GLD) 20D均收益", "GLD 60D均收益"]
        r2 = []
        for reg, v in fa["regimes"].items():
            r2.append([
                reg,
                str(v["days"]),
                f"{v['gdx_win20_pct']:.1f}%",
                f"{v['gdx_avg20_pct']:+.2f}%",
                f"{v['gdx_win60_pct']:.1f}%",
                f"{v['gdx_avg60_pct']:+.2f}%",
                f"{v['gld_avg20_pct']:+.2f}%",
                f"{v['gld_avg60_pct']:+.2f}%",
            ])
        lines.append(du.render_markdown_table(h2, r2, alignments=["left", "right", "right", "right", "right", "right", "right", "right"]))
    else:
        lines.append("> `UNVERIFIABLE`（宏观日线序列缺失，未能完成四锚历史回测）。")

    lines.extend([
        "",
        "---",
        "",
        "## 三、历史“金涨铜跌”窗口实证：纯金股 vs 铜金双主业（验证 3×3 矩阵）",
        "",
    ])
    st = macro_bt.get("gold_up_copper_down_backtest")
    if st:
        lines.append(f"- **筛选条件**：`{st['condition']}`（命中 `{st['matched_trading_days']}` 个历史交易日）")
        lines.append(f"- **组间对比**：纯金 3 股（山东/赤峰/山金）同期 20D 平均收益 **`{st['pure_gold_3_avg_20d_pct']:+.2f}%`** vs 铜金 2 股（紫金/中金）**`{st['copper_gold_2_avg_20d_pct']:+.2f}%`**，纯金组超额 **`{st['pure_minus_mix_excess_pct']:+.2f}pct`**。")
        lines.append("")
        h3 = ["标的", "属性分类", "重合样本数", "“金涨铜跌”窗口 20D 均收益", "20D 胜率"]
        r3 = [[nm, v["category"], str(v["samples"]), f"{v['avg_20d_ret_pct']:+.2f}%", f"{v['win_20d_pct']:.1f}%"] for nm, v in st["by_stock"].items()]
        lines.append(du.render_markdown_table(h3, r3, alignments=["left", "center", "right", "right", "right"]))
    else:
        lines.append("> `UNVERIFIABLE`（COMEX 金/铜日线序列缺失，未能完成“金涨铜跌”历史回测）。")

    return "\n".join(lines) + "\n"


def main() -> None:
    run_ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    print(f"[{run_ts}] Running gold_backtest_2027.py...")
    ma20_bt = backtest_ma20_zones()
    tips = load_tips_series()
    macro = fetch_macro_history_yf()
    macro_bt = backtest_four_anchors_and_stagflation(macro, tips)

    payload = {
        "run_timestamp": run_ts,
        "ma20_zone_backtest": ma20_bt,
        "macro_and_stagflation_backtest": macro_bt,
    }
    OUT_JSON.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    OUT_MD.write_text(render_backtest_md(run_ts, ma20_bt, macro_bt), encoding="utf-8")

    print(f"[DONE] Saved JSON -> {OUT_JSON}")
    print(f"[DONE] Saved MD   -> {OUT_MD}")
    print("\n=== MA20 Backtest Aggregate ===")
    for k, v in ma20_bt["aggregate"].items():
        print(f"  {k}: n20={v['samples_20d']} win20={v['win_rate_20d_pct']}% avg20={v['avg_ret_20d_pct']}% | win60={v['win_rate_60d_pct']}% avg60={v['avg_ret_60d_pct']}%")
    if macro_bt.get("four_anchors_backtest"):
        print("\n=== Four Anchors Backtest ===")
        print(json.dumps(macro_bt["four_anchors_backtest"], ensure_ascii=False, indent=2))
    if macro_bt.get("gold_up_copper_down_backtest"):
        print("\n=== Gold Up / Copper Down Backtest ===")
        print(json.dumps(macro_bt["gold_up_copper_down_backtest"], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
