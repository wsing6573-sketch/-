#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
A+H 9 大黄金矿企 — 储量/资源量/储资比/每盎司市值 双联机构级图表
数据严格读取自 verification/verification_results.json -> v31_hk_pdf_and_reserves
"""
from __future__ import annotations

import json
import os
from pathlib import Path

os.environ.setdefault("MPLCONFIGDIR", "/tmp/mpl_gold_cache")

import matplotlib  # noqa: E402
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import matplotlib.patches as mpatches  # noqa: E402
import numpy as np  # noqa: E402

SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPT_DIR.parent
RES_JSON = SCRIPT_DIR / "verification_results.json"
OUT_PNG = PROJECT_ROOT / "final" / "charts" / "gold_reserves_valuation_matrix.png"
OUT_PNG.parent.mkdir(parents=True, exist_ok=True)

plt.rcParams["font.sans-serif"] = [
    "PingFang SC",
    "Hiragino Sans GB",
    "STHeiti",
    "Arial Unicode MS",
    "DejaVu Sans",
]
plt.rcParams["axes.unicode_minus"] = False
plt.rcParams["figure.facecolor"] = "#FFFFFF"
plt.rcParams["axes.facecolor"] = "#FAFBFC"
plt.rcParams["axes.edgecolor"] = "#CBD5E1"
plt.rcParams["axes.linewidth"] = 0.9


def main() -> None:
    vr = json.loads(RES_JSON.read_text(encoding="utf-8"))
    block = vr["v31_hk_pdf_and_reserves"]["reserve_and_grade_matrix_9co"]
    spot = float(block["spot_usd_oz"])
    companies = block["companies"]

    fig, (ax1, ax2) = plt.subplots(
        1, 2, figsize=(16.8, 8.0), gridspec_kw={"width_ratios": [1.15, 1.0]}
    )
    fig.subplots_adjust(wspace=0.28, top=0.83, bottom=0.19, left=0.06, right=0.97)

    # Color scheme
    def pick_color(c: dict) -> str:
        if c["multi_metal"]:
            return "#2563EB"  # blue: multi-metal
        if c["name"] in ("山东黄金(H)", "招金矿业", "灵宝黄金"):
            return "#059669"  # green: cheap optionality
        if c["name"] in ("万国黄金集团", "紫金黄金国际"):
            return "#0D9488"  # teal: quality HK growth
        if c["name"] in ("赤峰黄金(A)", "赤峰黄金(H)"):
            return "#DC2626"  # red: thin reserve life / expensive reserve
        return "#D97706"      # amber: high grade / priced-in

    # ============================================================
    # Panel A: 储资比 (%) vs 每盎司资源市值 ($/Res oz), bubble = total resource (t)
    # ============================================================
    plotted = [c for c in companies if c["rsv_res_pct"] is not None]
    # Keep distinct representative listings (show both A/H for Shandong/Chifeng/Zijin where useful)
    # Offsets (dx, dy) in data coordinates to prevent overlap
    offsets = {
        "紫金矿业(A)": (-8.5, 145),
        "紫金矿业(H)": (-12.5, -142),
        "紫金黄金国际": (5.5, -52),
        "山东黄金(A)": (2.8, 22),
        "山东黄金(H)": (2.8, -42),
        "招金矿业": (-11.8, -32),
        "赤峰黄金(A)": (1.8, 48),
        "赤峰黄金(H)": (1.8, -46),
        "万国黄金集团": (-12.2, 105),
        "山金国际(A)": (2.2, -32),
    }

    # Quadrant background lines (pure gold median guides)
    ax1.axvline(43.0, color="#94A3B8", linestyle="--", linewidth=1.0, alpha=0.8)
    ax1.axhline(600.0, color="#94A3B8", linestyle="--", linewidth=1.0, alpha=0.8)

    # Subtle highlight box for bottom-right quadrant (High Rsv/Res, Low $/Res oz)
    ax1.add_patch(
        mpatches.Rectangle(
            (43.0, 0), 32.0, 600.0, facecolor="#ECFDF5", alpha=0.55, zorder=0
        )
    )
    ax1.text(
        73.5, 45, "高储资比 × 低资源市值\n（扎实性价比甜点区）",
        ha="right", va="bottom", fontsize=8.8, color="#047857", fontweight="bold"
    )
    ax1.text(
        15.5, 1345, "低储资比 × 高资源市值\n（储量偏薄/高预期警戒区）",
        ha="left", va="top", fontsize=8.8, color="#B91C1C", fontweight="bold"
    )

    for c in plotted:
        x = c["rsv_res_pct"]
        y = c["mv_res_usd_oz"]
        size = max(140, c["res_t"] * 0.42)
        color = pick_color(c)
        edge = "#0F172A" if not c["multi_metal"] else "#1E3A8A"
        ls = "--" if c["multi_metal"] else "-"
        ax1.scatter(
            x, y, s=size, c=color, alpha=0.72,
            edgecolors=edge, linewidths=1.3, linestyle=ls, zorder=3
        )
        dx, dy = offsets.get(c["name"], (1.2, 30))
        label = f"{c['name']}\n${y:.0f}/oz | {c['res_t']:.0f}t"
        ax1.annotate(
            label,
            xy=(x, y),
            xytext=(x + dx, y + dy),
            fontsize=8.0,
            color="#0F172A",
            fontweight="bold" if c["name"] in ("赤峰黄金(A)", "山金国际(A)", "万国黄金集团", "山东黄金(H)", "招金矿业") else "normal",
            arrowprops=dict(arrowstyle="-", color="#64748B", lw=0.7, alpha=0.7) if abs(dx) > 4 or abs(dy) > 45 else None,
            zorder=4,
        )

    ax1.set_xlim(14, 75)
    ax1.set_ylim(0, 1400)
    ax1.set_xlabel("储资比 = 可采储量 ÷ 总资源量（%）", fontsize=10.5, fontweight="bold", color="#1E293B")
    ax1.set_ylabel("总市值 ÷ 总资源量（美元/盎司，$/Res oz）", fontsize=10.5, fontweight="bold", color="#1E293B")
    ax1.set_title("A. 储资比 × 每盎司资源市值（气泡面积 = 总资源量吨数）", fontsize=11.8, fontweight="bold", color="#0F172A", pad=10)
    ax1.grid(True, linestyle=":", color="#CBD5E1", alpha=0.7, zorder=0)
    ax1.spines["top"].set_visible(False)
    ax1.spines["right"].set_visible(False)

    # Shared clean horizontal legend below both panels
    legend_handles = [
        mpatches.Patch(color="#059669", alpha=0.78, label="低估值地下黄金期权（山东H / 招金 / 灵宝）"),
        mpatches.Patch(color="#0D9488", alpha=0.78, label="港股高质量成长（紫金黄金国际 / 万国）"),
        mpatches.Patch(color="#D97706", alpha=0.78, label="高品位已充分定价（山金国际）"),
        mpatches.Patch(color="#DC2626", alpha=0.78, label="低储资比高预期（赤峰A/H）"),
        mpatches.Patch(facecolor="#2563EB", edgecolor="#1E3A8A", linestyle="--", alpha=0.72, label="多金属综合市值（虚线/斜纹，不可与纯金硬比）"),
    ]
    fig.legend(
        handles=legend_handles, loc="lower center", ncol=3,
        bbox_to_anchor=(0.5, 0.06), fontsize=8.4,
        frameon=True, facecolor="#F8FAFC", edgecolor="#CBD5E1", columnspacing=1.8
    )

    # ============================================================
    # Panel B: 每盎司可采储量市值 ($/Rsv oz) vs 伦敦现货金价 ($3,628/oz)
    # ============================================================
    rsv_list = [c for c in companies if c["mv_rsv_usd_oz"] is not None]
    rsv_list.sort(key=lambda c: c["mv_rsv_usd_oz"])

    names = [f"{c['name']}\n(LOM {c['lom_rsv_yr']:.1f}年)" for c in rsv_list]
    vals = [c["mv_rsv_usd_oz"] for c in rsv_list]
    colors = [pick_color(c) for c in rsv_list]
    hatches = ["//" if c["multi_metal"] else "" for c in rsv_list]

    y_pos = np.arange(len(names))
    bars = ax2.barh(y_pos, vals, color=colors, alpha=0.82, height=0.66, edgecolor="#0F172A", linewidth=0.7, zorder=3)
    for b, h in zip(bars, hatches):
        if h:
            b.set_hatch(h)

    ax2.axvline(spot, color="#B91C1C", linestyle="--", linewidth=1.6, zorder=4)
    ax2.text(
        spot, len(names) - 0.12, f"伦敦现货金价 ${spot:,.0f}/oz",
        ha="center", va="bottom", fontsize=8.4, color="#B91C1C", fontweight="bold",
        bbox=dict(boxstyle="round,pad=0.25", facecolor="#FEF2F2", edgecolor="#FECACA", lw=0.8),
        zorder=6
    )

    for idx, (val, c) in enumerate(zip(vals, rsv_list)):
        pct_spot = val / spot * 100
        if val > spot - 600:
            ax2.text(
                val - 75, idx, f"${val:,.0f} ({pct_spot:.0f}%)",
                va="center", ha="right", fontsize=8.5, color="#FFFFFF", fontweight="bold", zorder=5
            )
        else:
            ax2.text(
                val + 45, idx, f"${val:,.0f} ({pct_spot:.0f}%)",
                va="center", ha="left", fontsize=8.3, color="#0F172A", fontweight="bold" if pct_spot >= 60 or val <= 500 else "normal"
            )

    ax2.set_yticks(y_pos)
    ax2.set_yticklabels(names, fontsize=8.6, color="#1E293B")
    ax2.set_ylim(-0.65, len(names) + 0.35)
    ax2.set_xlim(0, 4250)
    ax2.set_xlabel("总市值 ÷ 可采储量（美元/盎司，$/Rsv oz）", fontsize=10.5, fontweight="bold", color="#1E293B")
    ax2.set_title("B. 每盎司可采储量市值 vs 现货金价（附静态可采年限 LOM）", fontsize=11.8, fontweight="bold", color="#0F172A", pad=10)
    ax2.grid(True, axis="x", linestyle=":", color="#CBD5E1", alpha=0.7, zorder=0)
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_visible(False)

    # Super title & footer
    fig.suptitle(
        "A+H 核心黄金矿企：储量家底、储资比与每盎司隐含市值全景图（v3.1）",
        fontsize=15.0, fontweight="bold", color="#0F172A", y=0.955
    )
    fig.text(
        0.5, 0.895,
        f"汇率基准：USD/CNY = 6.7030 | HKD/CNY = 0.8556 | 伦敦现货金价 = ${spot:,.2f}/oz | 灵宝黄金（$215/Res oz）与中金黄金（$477/Res oz）因可采储量 UNVERIFIABLE 未列入图 B",
        ha="center", fontsize=9.2, color="#475569"
    )
    fig.text(
        0.06, 0.018,
        "数据来源：16 份 2026H1/Q3 官方定期报告 PDF 原文提取 + 2025 年报公开披露资源储量 + verification_results.json（2026-12-18/21 基准）。紫金矿业（斜纹柱）为多金属综合市值，不可与纯金股直接横向排名。",
        fontsize=8.2, color="#64748B"
    )

    fig.savefig(OUT_PNG, dpi=180)
    plt.close(fig)
    print(f"Generated chart: {OUT_PNG} ({OUT_PNG.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
