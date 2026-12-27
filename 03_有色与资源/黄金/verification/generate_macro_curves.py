#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
2027 A+H 黄金股深度研究 — 15年（2011–2026）GDX/GLD 比值曲线与 CBOE 黄金波动率指数（GVZ）曲线绘图脚本。

数据源：Yahoo Finance（GDX, GLD, ^GVZ），保存至 final/charts/gold_gdx_gld_and_gvz_15y.png。
严格标注数据区间、15年历史分位、中位数/P25/P75/P90 分位带与关键宏观周期阴影。
"""

from __future__ import annotations

import os
from pathlib import Path

os.environ.setdefault("MPLCONFIGDIR", "/tmp/mpl_gold_cache")

import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.dates as mdates  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import yfinance as yf  # noqa: E402

SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPT_DIR.parent
OUT_DIR = PROJECT_ROOT / "final" / "charts"
OUT_DIR.mkdir(parents=True, exist_ok=True)

plt.rcParams["font.sans-serif"] = [
    "PingFang SC",
    "Hiragino Sans GB",
    "STHeiti",
    "Arial Unicode MS",
    "Heiti TC",
    "SimHei",
    "DejaVu Sans",
]
plt.rcParams["axes.unicode_minus"] = False
plt.rcParams["figure.facecolor"] = "#FFFFFF"
plt.rcParams["axes.facecolor"] = "#FAFBFC"
plt.rcParams["axes.edgecolor"] = "#CBD5E1"
plt.rcParams["axes.linewidth"] = 0.9


def fetch_series(sym: str, start: str = "2011-01-01", end: str = "2026-12-22") -> pd.Series:
    df = yf.download(sym, start=start, end=end, progress=False, auto_adjust=False)
    if df is None or df.empty:
        raise RuntimeError(f"Failed to download {sym}")
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = [c[0] for c in df.columns]
    s = df["Close"].dropna().astype(float)
    s.index = pd.to_datetime(s.index).tz_localize(None)
    return s.sort_index()


def pct_rank(s: pd.Series, val: float) -> float:
    return round(float((s.dropna().values <= val).mean() * 100.0), 1)


def main() -> None:
    gdx = fetch_series("GDX")
    gld = fetch_series("GLD")
    gvz = fetch_series("^GVZ")

    df_r = pd.DataFrame({"GDX": gdx, "GLD": gld}).dropna()
    ratio = (df_r["GDX"] / df_r["GLD"]).sort_index()
    ratio_ma20 = ratio.rolling(20).mean()
    gvz = gvz[gvz.index >= "2011-01-01"].dropna()
    gvz_ma20 = gvz.rolling(20).mean()

    r_cur, r_dt = float(ratio.iloc[-1]), ratio.index[-1].date()
    r_pct = pct_rank(ratio, r_cur)
    r_med, r_p25, r_p75 = float(ratio.median()), float(ratio.quantile(0.25)), float(ratio.quantile(0.75))

    g_cur, g_dt = float(gvz.iloc[-1]), gvz.index[-1].date()
    g_pct = pct_rank(gvz, g_cur)
    g_med, g_p75, g_p90 = float(gvz.median()), float(gvz.quantile(0.75)), float(gvz.quantile(0.90))

    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(13.5, 8.8), dpi=220, sharex=True)

    # 关键宏观周期阴影（对齐双面板，文字放在无遮挡空白区）
    regimes = [
        ("2011-09-01", "2015-12-31", "#FEE2E2", "2011–2015 熊市杀估值", 0.442),
        ("2018-09-01", "2020-08-31", "#DCFCE7", "2018–2020 滞胀/降息主升", 0.112),
        ("2022-03-01", "2023-10-31", "#FEF3C7", "2022–2023 暴力加息镜像", 0.112),
    ]
    for s_dt, e_dt, col, lbl, ly in regimes:
        sd, ed = pd.Timestamp(s_dt), pd.Timestamp(e_dt)
        ax1.axvspan(sd, ed, color=col, alpha=0.45, zorder=0)
        ax2.axvspan(sd, ed, color=col, alpha=0.45, zorder=0)
        mid = sd + (ed - sd) / 2
        ax1.text(mid, ly, lbl, ha="center", va="center", fontsize=8.3, color="#334155", fontweight="bold", alpha=0.92, zorder=6)

    # Panel 1: GDX/GLD Ratio
    ax1.plot(ratio.index, ratio.values, color="#1D4ED8", linewidth=1.15, alpha=0.9, label="GDX / GLD 比值（日度收盘）", zorder=3)
    ax1.plot(ratio_ma20.index, ratio_ma20.values, color="#F59E0B", linewidth=1.2, alpha=0.85, linestyle="-", label="20日均线（MA20）", zorder=4)
    ax1.axhspan(r_p25, r_p75, color="#DBEAFE", alpha=0.45, zorder=1, label=f"P25–P75 常态区间（{r_p25:.4f} ~ {r_p75:.4f}）")
    ax1.axhline(r_med, color="#0F172A", linestyle="--", linewidth=1.1, zorder=2, label=f"15年中位数：{r_med:.4f}")
    ax1.axhline(r_cur, color="#DC2626", linestyle=":", linewidth=1.1, zorder=2)

    # Highlight latest point
    ax1.scatter([ratio.index[-1]], [r_cur], color="#DC2626", s=65, edgecolor="#FFFFFF", linewidth=1.0, zorder=5)
    ax1.annotate(
        f"最新 ({r_dt})\n{r_cur:.4f}\n15年 {r_pct:.1f}% 分位",
        xy=(ratio.index[-1], r_cur),
        xytext=(pd.Timestamp("2025-02-01"), 0.34),
        fontsize=8.6,
        fontweight="bold",
        color="#991B1B",
        bbox=dict(boxstyle="round,pad=0.3", facecolor="#FFFFFF", edgecolor="#DC2626", lw=1.0),
        arrowprops=dict(arrowstyle="->", color="#DC2626", lw=1.0),
        zorder=6,
    )

    ax1.set_ylim(0.10, 0.46)
    ax1.set_ylabel("GDX / GLD 比值", fontsize=10.5, fontweight="bold", color="#0F172A")
    ax1.set_title("金矿股相对黄金 ETF 比值（GDX / GLD）15 年走势与历史分位带（2011–2026）", fontsize=12.5, fontweight="bold", color="#0F172A", pad=10)
    ax1.grid(True, linestyle="--", alpha=0.3, color="#94A3B8")
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)
    ax1.legend(loc="upper right", ncol=2, frameon=True, facecolor="#FFFFFF", edgecolor="#CBD5E1", fontsize=8.1)

    # Panel 2: CBOE Gold Volatility Index (GVZ)
    ax2.plot(gvz.index, gvz.values, color="#B91C1C", linewidth=1.1, alpha=0.88, label="CBOE 黄金波动率指数（GVZ）", zorder=3)
    ax2.plot(gvz_ma20.index, gvz_ma20.values, color="#0F766E", linewidth=1.15, alpha=0.85, label="20日均线（MA20）", zorder=4)
    ax2.axhline(g_med, color="#0F172A", linestyle="--", linewidth=1.1, zorder=2, label=f"15年中位数：{g_med:.2f}")
    ax2.axhline(g_p75, color="#D97706", linestyle="-.", linewidth=1.0, zorder=2, label=f"P75 警戒线：{g_p75:.2f}")
    ax2.axhline(g_p90, color="#7F1D1D", linestyle=":", linewidth=1.2, zorder=2, label=f"P90 极高波动线：{g_p90:.2f}")
    ax2.fill_between(gvz.index, g_p90, np.maximum(gvz.values, g_p90), color="#FCA5A5", alpha=0.35, zorder=1)

    ax2.scatter([gvz.index[-1]], [g_cur], color="#111827", s=65, edgecolor="#FFFFFF", linewidth=1.0, zorder=5)
    ax2.annotate(
        f"最新 ({g_dt})\n{g_cur:.2f}\n15年 {g_pct:.1f}% 分位",
        xy=(gvz.index[-1], g_cur),
        xytext=(pd.Timestamp("2023-11-01"), 38.5),
        fontsize=8.6,
        fontweight="bold",
        color="#111827",
        bbox=dict(boxstyle="round,pad=0.3", facecolor="#FEF08A", edgecolor="#CA8A04", lw=1.0),
        arrowprops=dict(arrowstyle="->", color="#111827", lw=1.0, connectionstyle="arc3,rad=-0.12"),
        zorder=6,
    )

    ax2.set_ylim(8, 52)
    ax2.set_ylabel("波动率指数（GVZ）", fontsize=10.5, fontweight="bold", color="#0F172A")
    ax2.set_xlabel("年份（2011–2026）", fontsize=10.5, fontweight="bold", color="#0F172A", labelpad=8)
    ax2.set_title("CBOE 黄金波动率指数（GVZ）15 年走势与极值分位线（2011–2026）", fontsize=12.5, fontweight="bold", color="#0F172A", pad=10)
    ax2.grid(True, linestyle="--", alpha=0.3, color="#94A3B8")
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_visible(False)
    ax2.legend(loc="upper right", ncol=2, frameon=True, facecolor="#FFFFFF", edgecolor="#CBD5E1", fontsize=8.1)

    ax2.xaxis.set_major_locator(mdates.YearLocator(2))
    ax2.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    ax2.set_xlim(pd.Timestamp("2011-01-01"), pd.Timestamp("2027-04-01"))

    fig.text(
        0.01,
        0.008,
        f"数据来源：Yahoo Finance（GDX / GLD / ^GVZ），区间 2011-01 至 {r_dt}；左侧四锚之一 GDX/GLD 当前处 15 年 {r_pct:.1f}% 偏高分位，GVZ 处 {g_pct:.1f}% 极高波动区。",
        fontsize=8.1,
        color="#64748B",
    )
    plt.tight_layout(rect=[0, 0.025, 1, 0.99])

    out_path = OUT_DIR / "gold_gdx_gld_and_gvz_15y.png"
    fig.savefig(out_path, dpi=220)
    plt.close(fig)

    print(f"SAVED: {out_path} ({out_path.stat().st_size} bytes)")
    print(f"GDX/GLD: date={r_dt} val={r_cur:.4f} pct_15y={r_pct}% med={r_med:.4f} p25={r_p25:.4f} p75={r_p75:.4f}")
    print(f"GVZ:     date={g_dt} val={g_cur:.2f} pct_15y={g_pct}% med={g_med:.2f} p75={g_p75:.2f} p90={g_p90:.2f}")


if __name__ == "__main__":
    main()
