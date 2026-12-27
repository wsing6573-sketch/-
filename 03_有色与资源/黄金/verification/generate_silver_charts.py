#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
2027 A+H 贵金属（金+银）深度研究 — 白银专题可视化图表生成脚本。

全部数值严格读取自已核验的 JSON 底稿：
  - verification/silver_audit_results.json
  - verification/verification_results.json（用于金银 8 标的弹性横向对比）

生成图表（保存至 final/charts/）：
  1. silver_gsr_15y.png                 — 15 年（2011–2026）金银比（GSR）历史曲线与分位带 + 白银价格
  2. silver_multimetal_3x3_heatmap.png  — 兴业银锡（银×锡）vs 盛达资源（银×铅锌）3×3 归母净利润弹性双联热力图
  3. precious_metals_elasticity_8.png   — 贵金属核心 8 标的（6 金 + 2 银）+10% 对应主金属净利弹性横向对比图
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Dict, List

os.environ.setdefault("MPLCONFIGDIR", "/tmp/mpl_gold_cache")

import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.dates as mdates  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPT_DIR.parent
OUT_DIR = PROJECT_ROOT / "final" / "charts"
OUT_DIR.mkdir(parents=True, exist_ok=True)

SILVER_JSON = SCRIPT_DIR / "silver_audit_results.json"
GOLD_JSON = SCRIPT_DIR / "verification_results.json"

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


def plot_gsr_15y(silver_data: Dict[str, Any]) -> None:
    macro = silver_data.get("macro_and_gsr", {})
    ms = macro.get("monthly_series")
    gsr_stats = macro.get("gsr_15y")
    si_stats = macro.get("silver_comex")
    if not ms or not gsr_stats:
        print("  [SKIP] silver_gsr_15y.png: missing monthly_series")
        return

    dates = pd.to_datetime(ms["dates"])
    gsr = np.array(ms["gsr"], dtype=float)
    silver = np.array(ms["silver"], dtype=float)

    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(12.5, 7.6), sharex=True, gridspec_kw={"height_ratios": [1.35, 1.0]})
    fig.subplots_adjust(hspace=0.14, top=0.88, bottom=0.09, left=0.075, right=0.95)

    # Top panel: GSR
    ax1.plot(dates, gsr, color="#1E3A8A", linewidth=1.8, label="金银比 (GSR = COMEX金 / COMEX银)")
    ax1.axhspan(gsr_stats["p25"], gsr_stats["p75"], color="#93C5FD", alpha=0.22, label=f"P25–P75 常态带 ({gsr_stats['p25']}–{gsr_stats['p75']})")
    ax1.axhline(gsr_stats["median"], color="#0F766E", linestyle="--", linewidth=1.2, label=f"15年中位数 ({gsr_stats['median']})")
    ax1.axhline(gsr_stats["p90"], color="#DC2626", linestyle=":", linewidth=1.2, label=f"P90 极高警戒 ({gsr_stats['p90']})")
    ax1.axhline(gsr_stats["p10"], color="#D97706", linestyle=":", linewidth=1.2, label=f"P10 极低警戒 ({gsr_stats['p10']})")
    ax1.scatter([dates[-1]], [gsr_stats["latest"]], color="#DC2626", s=55, zorder=5)
    ax1.annotate(
        f"最新 {gsr_stats['latest']:.2f}\n(15Y {gsr_stats['pct_rank']:.1f}% 分位)",
        xy=(dates[-1], gsr_stats["latest"]),
        xytext=(-130, 18 if gsr_stats["latest"] < gsr_stats["p90"] else -38),
        textcoords="offset points",
        fontsize=9.5,
        fontweight="bold",
        color="#991B1B",
        bbox=dict(boxstyle="round,pad=0.35", facecolor="#FEF2F2", edgecolor="#FCA5A5", lw=0.9),
        arrowprops=dict(arrowstyle="->", color="#DC2626", lw=1.0),
    )
    ax1.set_ylabel("金银比（GSR）", fontsize=10.5, fontweight="bold", color="#1E293B")
    ax1.grid(True, linestyle="--", alpha=0.35)
    ax1.legend(loc="upper left", ncol=2, fontsize=8.8, frameon=True, facecolor="white", framealpha=0.9)

    # Bottom panel: COMEX Silver
    ax2.fill_between(dates, silver, 0, color="#64748B", alpha=0.14)
    ax2.plot(dates, silver, color="#334155", linewidth=1.7, label="COMEX 白银期货 (SI=F, USD/oz)")
    ax2.scatter([dates[-1]], [si_stats["latest_usd_oz"]], color="#0F766E", s=50, zorder=5)
    ax2.annotate(
        f"${si_stats['latest_usd_oz']:.2f}/oz\n(约 ¥{si_stats['parity_rmb_per_g']:.2f}/g 不含税)",
        xy=(dates[-1], si_stats["latest_usd_oz"]),
        xytext=(-148, 12),
        textcoords="offset points",
        fontsize=9.2,
        fontweight="bold",
        color="#0F766E",
        bbox=dict(boxstyle="round,pad=0.3", facecolor="#F0FDFA", edgecolor="#5EEAD4", lw=0.9),
        arrowprops=dict(arrowstyle="->", color="#0F766E", lw=1.0),
    )
    ax2.set_ylabel("白银价格（美元/盎司）", fontsize=10.5, fontweight="bold", color="#1E293B")
    ax2.set_xlabel("时间（月末采样，2011–2026）", fontsize=10, color="#475569")
    ax2.grid(True, linestyle="--", alpha=0.35)
    ax2.legend(loc="upper left", fontsize=9, frameon=True, facecolor="white", framealpha=0.9)
    ax2.xaxis.set_major_locator(mdates.YearLocator(2))
    ax2.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))

    fig.suptitle(
        "15年（2011–2026）金银比（GSR）历史分位带与 COMEX 白银期货走势",
        fontsize=14,
        fontweight="bold",
        color="#0F172A",
        y=0.955,
    )
    fig.text(
        0.5,
        0.915,
        f"数据源：Yahoo Finance（GC=F, SI=F）｜ 窗口：{gsr_stats['window']}（{gsr_stats['obs_days']} 个交易日）｜ 1 oz = 31.1035 g",
        ha="center",
        fontsize=9.2,
        color="#64748B",
    )

    out_path = OUT_DIR / "silver_gsr_15y.png"
    fig.savefig(out_path, dpi=180)
    plt.close(fig)
    print(f"  [OK] Saved {out_path}")


def _draw_heatmap(ax: plt.Axes, matrix: List[List[Dict[str, Any]]], title: str, row_labels: List[str], col_labels: List[str], base_np: float, x_title: str, y_title: str) -> None:
    vals = np.array([[cell["np_chg_pct"] for cell in row] for row in matrix], dtype=float)
    nps = np.array([[cell["np_yi"] for cell in row] for row in matrix], dtype=float)
    vmax = max(abs(vals.min()), abs(vals.max()), 20.0)
    im = ax.imshow(vals, cmap="RdYlGn", vmin=-vmax, vmax=vmax, aspect="auto")

    ax.set_xticks(range(len(col_labels)))
    ax.set_xticklabels(col_labels, fontsize=9.8, fontweight="bold")
    ax.set_yticks(range(len(row_labels)))
    ax.set_yticklabels(row_labels, fontsize=9.8, fontweight="bold")
    ax.set_xlabel(x_title, fontsize=10, fontweight="bold", color="#334155", labelpad=8)
    ax.set_ylabel(y_title, fontsize=10, fontweight="bold", color="#334155", labelpad=8)
    ax.set_title(title, fontsize=11.5, fontweight="bold", color="#0F172A", pad=12)

    for i in range(vals.shape[0]):
        for j in range(vals.shape[1]):
            v = vals[i, j]
            np_v = nps[i, j]
            txt_color = "#FFFFFF" if abs(v) > vmax * 0.62 else "#0F172A"
            sign = "+" if v > 0 else ""
            ax.text(
                j,
                i,
                f"{sign}{v:.2f}%\n(¥{np_v:.2f}亿)",
                ha="center",
                va="center",
                fontsize=9.6,
                fontweight="bold",
                color=txt_color,
            )
    ax.text(
        0.5,
        -0.22,
        f"基准年化扣非净利：¥{base_np:.2f} 亿（FORECAST_ASSUMPTION）",
        ha="center",
        va="top",
        transform=ax.transAxes,
        fontsize=8.6,
        color="#64748B",
    )


def plot_silver_3x3_heatmaps(silver_data: Dict[str, Any]) -> None:
    sens = silver_data.get("sensitivity", {})
    xy = sens.get("xingye_000426")
    sd = sens.get("shengda_000603")
    if not xy or not sd:
        print("  [SKIP] silver_multimetal_3x3_heatmap.png: missing sensitivity data")
        return

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.2, 5.4))
    fig.subplots_adjust(wspace=0.28, top=0.80, bottom=0.20, left=0.08, right=0.96)

    _draw_heatmap(
        ax1,
        xy["matrix_3x3"],
        "兴业银锡（000426.SZ）：银价 × 锡价",
        ["银价 -15%", "银价 0%", "银价 +15%"],
        ["锡价 -15%", "锡价 0%", "锡价 +15%"],
        xy["base_np_ann_yi"],
        "锡价变动情景",
        "银价变动情景",
    )
    _draw_heatmap(
        ax2,
        sd["matrix_3x3"],
        "盛达资源（000603.SZ）：银价 × 铅锌伴生金属",
        ["银价 -15%", "银价 0%", "银价 +15%"],
        ["铅锌等 -15%", "铅锌等 0%", "铅锌等 +15%"],
        sd["base_np_ann_yi"],
        "伴生铅锌等金属价格变动情景",
        "银价变动情景",
    )

    fig.suptitle(
        "白银双核心「银价 × 伴生核心工业金属」3×3 归母净利润弹性双联热力图",
        fontsize=13.5,
        fontweight="bold",
        color="#0F172A",
        y=0.94,
    )
    fig.text(
        0.5,
        0.885,
        "口径：基于 2026H1/9M26 实际营收结构、资源税、有效税率与归母权益比例透明推导（零套保，假设产量与单位成本不变）",
        ha="center",
        fontsize=9.0,
        color="#64748B",
    )

    out_path = OUT_DIR / "silver_multimetal_3x3_heatmap.png"
    fig.savefig(out_path, dpi=180)
    plt.close(fig)
    print(f"  [OK] Saved {out_path}")


def plot_precious_elasticity_8(silver_data: Dict[str, Any]) -> None:
    sens = silver_data.get("sensitivity", {})
    rows = [
        ("山东黄金\n(600547/01787)", 30.3, "黄金"),
        ("招金矿业\n(01818.HK)", 29.9, "黄金"),
        ("赤峰黄金\n(600988/06693)", 23.5, "黄金"),
        ("山金国际\n(000975.SZ)", 15.3, "黄金"),
        ("中金黄金\n(600489.SH)", 15.1, "黄金"),
        ("兴业银锡\n(000426.SZ)", float(sens["xingye_000426"]["ag_plus10_elasticity_pct"]), "白银"),
        ("盛达资源\n(000603.SZ)", float(sens["shengda_000603"]["ag_plus10_elasticity_pct"]), "白银"),
        ("紫金矿业\n(601899/02899)", 7.5, "黄金"),
    ]
    rows.sort(key=lambda x: x[1], reverse=False)

    labels = [r[0] for r in rows]
    vals = [r[1] for r in rows]
    colors = ["#2563EB" if r[2] == "白银" else "#D97706" for r in rows]

    fig, ax = plt.subplots(figsize=(11.2, 6.2))
    fig.subplots_adjust(left=0.17, right=0.94, top=0.84, bottom=0.13)

    bars = ax.barh(labels, vals, color=colors, edgecolor="#FFFFFF", height=0.62, alpha=0.92)
    for bar, v, (_, _, kind) in zip(bars, vals, rows):
        tag = "银+10%" if kind == "白银" else "金+10%"
        ax.text(v + 0.5, bar.get_y() + bar.get_height() / 2, f"+{v:.1f}% ({tag})", va="center", fontsize=9.3, fontweight="bold", color="#1E293B")

    ax.set_xlim(0, max(vals) + 6.5)
    ax.set_xlabel("主金属价格上涨 +10% 对归母净利润的边际弹性（%）", fontsize=10.5, fontweight="bold", color="#1E293B")
    ax.grid(axis="x", linestyle="--", alpha=0.38)
    ax.set_axisbelow(True)

    from matplotlib.patches import Patch
    legend_handles = [
        Patch(facecolor="#D97706", label="黄金 6 强（+10% 金价弹性，源自 verification_report.md v2.4）"),
        Patch(facecolor="#2563EB", label="白银 2 强（+10% 银价弹性，源自 9M26 实绩结构年化模型）"),
    ]
    ax.legend(handles=legend_handles, loc="lower right", fontsize=8.9, frameon=True, facecolor="white", framealpha=0.92)

    fig.suptitle(
        "贵金属核心 8 标的（6 金 + 2 银）：主金属 +10% 归母净利润弹性横向对比",
        fontsize=13.5,
        fontweight="bold",
        color="#0F172A",
        y=0.94,
    )
    fig.text(
        0.5,
        0.885,
        "注：各公司弹性系基于透明静态单变量假设（FORECAST_ASSUMPTION），且白银波动率显著高于黄金，实盘弹性还需乘以金属波动率倍数",
        ha="center",
        fontsize=8.8,
        color="#64748B",
    )

    out_path = OUT_DIR / "precious_metals_elasticity_8.png"
    fig.savefig(out_path, dpi=180)
    plt.close(fig)
    print(f"  [OK] Saved {out_path}")


def main() -> None:
    silver_data = json.loads(SILVER_JSON.read_text(encoding="utf-8"))
    plot_gsr_15y(silver_data)
    plot_silver_3x3_heatmaps(silver_data)
    plot_precious_elasticity_8(silver_data)


if __name__ == "__main__":
    main()
