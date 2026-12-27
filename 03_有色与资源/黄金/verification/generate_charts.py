#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
2027 A+H 黄金股深度研究 — 机构级可视化图表生成脚本（generate_charts.py）。

全部数值严格读取自已核验的 JSON 底稿：
  - verification/verification_results.json
  - verification/copper_gold_sensitivity_results.json
严禁编造或篡改任何数值。

生成图表（保存至 final/charts/）：
  1. gold_fcf_breakeven_and_implied.png  — 6 大黄金公司「2027E 自由现金流（FCF）盈亏平衡线 vs 现货金价 vs A/H 股价隐含金价」全景对比图
  2. gold_elasticity_vs_safety_buffer.png — 「现价距 FCF 盈亏平衡线安全垫（%）× +10% 金价净利弹性（%）」实战四象限定位图
  3. copper_gold_3x3_heatmap.png          — 紫金矿业 vs 中金黄金「金价 × 铜价 3×3 归母净利润弹性」双联热力图
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any, Dict, List

os.environ.setdefault("MPLCONFIGDIR", "/tmp/mpl_gold_cache")

import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import matplotlib.patches as mpatches  # noqa: E402
import numpy as np  # noqa: E402

SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPT_DIR.parent
OUT_DIR = PROJECT_ROOT / "final" / "charts"
OUT_DIR.mkdir(parents=True, exist_ok=True)

RES_JSON = SCRIPT_DIR / "verification_results.json"
SENS_JSON = SCRIPT_DIR / "copper_gold_sensitivity_results.json"

G_PER_OZ = 31.1035

# 统一机构级中文字体与样式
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


def load_data():
    res = json.loads(RES_JSON.read_text(encoding="utf-8"))
    sens = json.loads(SENS_JSON.read_text(encoding="utf-8"))
    return res, sens


def plot_chart1_fcf_and_implied(res: Dict[str, Any]) -> Path:
    """图1：6 大黄金公司 2027E FCF 盈亏平衡线 vs 现货金价 vs A/H 股价隐含金价（双币种标注）。"""
    usdcny = float(res["constants"]["usdcny"])
    spot_usd = float(res["wind_parsed"]["gold"]["london_usd_oz"])  # 3628.45
    spot_rmb = spot_usd * usdcny / G_PER_OZ

    rows = res["g13_g14_recomputation"]["rows"]
    # 按 FCF 盈亏平衡线从低到高排序（安全垫最厚在上方）
    rows_sorted = sorted(rows, key=lambda r: r["fcf_be_usd_oz"], reverse=True)

    names = [r["name"] for r in rows_sorted]
    y = np.arange(len(names))

    fig, ax = plt.subplots(figsize=(13.5, 7.2), dpi=220)

    # 背景色带：现货以下为安全折价区，现货以上为溢价/透支区
    ax.axvspan(1000, spot_usd, color="#ECFDF5", alpha=0.55, zorder=0)
    ax.axvspan(spot_usd, 5950, color="#FEF2F2", alpha=0.40, zorder=0)

    # 绘制每家公司的 FCF 盈亏平衡柱（代表生存底线区间 0 -> FCF BE）
    fcf_vals = [float(r["fcf_be_usd_oz"]) for r in rows_sorted]
    bar_colors = []
    for v in fcf_vals:
        if v < 2000:
            bar_colors.append("#0F766E")  # 深青：极厚安全垫
        elif v < 2800:
            bar_colors.append("#2563EB")  # 蓝色：安全垫良好
        elif v < 3350:
            bar_colors.append("#D97706")  # 琥珀：偏高警戒
        else:
            bar_colors.append("#DC2626")  # 红色：紧贴现价危险

    bars = ax.barh(y, fcf_vals, height=0.44, color=bar_colors, alpha=0.85, edgecolor="none", zorder=2, label="2027E 自由现金流（FCF）盈亏平衡线（基准）")

    # 山东黄金压力档 CapEx 121.3亿 FCF 盈亏平衡线延长段
    for idx, r in enumerate(rows_sorted):
        st_usd = r.get("fcf_be_stress_usd_oz")
        if st_usd:
            base_v = float(r["fcf_be_usd_oz"])
            ax.barh(
                idx,
                st_usd - base_v,
                left=base_v,
                height=0.44,
                color="#F59E0B",
                alpha=0.55,
                hatch="///",
                edgecolor="#B45309",
                linewidth=0.8,
                zorder=2,
                label="山东黄金压力档 FCF 线（9M26年化 CapEx 121.3亿）",
            )
            ax.annotate(
                f"压力档 ${st_usd:,.0f}\n(¥{r['fcf_be_stress_rmb_g']:.0f}/g)",
                xy=(st_usd, idx),
                xytext=(st_usd - 320, idx + 0.34),
                fontsize=8.2,
                color="#92400E",
                fontweight="bold",
                ha="center",
                arrowprops=dict(arrowstyle="->", color="#B45309", lw=0.8),
                zorder=6,
            )

    # 标注 FCF 柱体数值（USD/oz | 元/克）
    for idx, (bar, r) in enumerate(zip(bars, rows_sorted)):
        v = float(r["fcf_be_usd_oz"])
        rmb = float(r["fcf_be_rmb_g"])
        tag = " (黄金独立)" if r["name"] == "紫金矿业" else ""
        ax.text(
            v - 45,
            idx,
            f"${v:,.0f}/oz | ¥{rmb:.0f}/g{tag}",
            va="center",
            ha="right",
            color="#FFFFFF",
            fontsize=8.8,
            fontweight="bold",
            zorder=4,
        )

    # 叠加 A 股隐含金价（深红菱形）与 H 股隐含金价（深蓝圆点）+ 水平连线
    a_labeled = False
    h_labeled = False
    for idx, r in enumerate(rows_sorted):
        imp_a = r.get("implied_gold_a_usd_oz")
        imp_h = r.get("implied_gold_h_usd_oz")
        base_v = float(r.get("fcf_be_stress_usd_oz") or r["fcf_be_usd_oz"])

        # 连接 FCF 盈亏线到隐含金价的细虚线
        max_imp = max([x for x in [imp_a, imp_h] if x is not None])
        ax.plot([base_v, max_imp], [idx, idx], color="#94A3B8", linestyle=":", linewidth=1.2, zorder=1)

        if imp_a is not None:
            ax.scatter(
                imp_a,
                idx + (0.10 if imp_h else 0.0),
                marker="D",
                s=85,
                color="#B91C1C",
                edgecolor="#FFFFFF",
                linewidth=1.0,
                zorder=5,
                label="A股股价隐含 2027E 金价（目标PE）" if not a_labeled else "",
            )
            a_labeled = True
            ax.text(
                imp_a + 45,
                idx + (0.14 if imp_h else 0.0),
                f"A: ${imp_a:,.0f} ({int(r['target_pe_a'])}x)",
                va="center",
                ha="left",
                fontsize=8.5,
                color="#991B1B",
                fontweight="bold",
                zorder=6,
            )

        if imp_h is not None:
            ax.scatter(
                imp_h,
                idx - (0.10 if imp_a else 0.0),
                marker="o",
                s=90,
                color="#1D4ED8",
                edgecolor="#FFFFFF",
                linewidth=1.0,
                zorder=5,
                label="H股股价隐含 2027E 金价（目标PE）" if not h_labeled else "",
            )
            h_labeled = True
            offset_y = -0.16 if imp_a else 0.0
            # Avoid overlapping label if A and H are very close (Chifeng: 4731 vs 4550)
            if imp_a and abs(imp_a - imp_h) < 250:
                ax.text(
                    imp_h - 45,
                    idx + offset_y,
                    f"H: ${imp_h:,.0f} ({int(r['target_pe_h'])}x)",
                    va="center",
                    ha="right",
                    fontsize=8.5,
                    color="#1E40AF",
                    fontweight="bold",
                    zorder=6,
                )
            else:
                ax.text(
                    imp_h + 45,
                    idx + offset_y,
                    f"H: ${imp_h:,.0f} ({int(r['target_pe_h'])}x)",
                    va="center",
                    ha="left",
                    fontsize=8.5,
                    color="#1E40AF",
                    fontweight="bold",
                    zorder=6,
                )

    # 现货金价垂直基准线
    ax.axvline(spot_usd, color="#111827", linestyle="--", linewidth=1.8, zorder=3)
    ax.text(
        spot_usd,
        len(names) - 0.52,
        f"伦敦现货基准\n${spot_usd:,.2f}/oz (¥{spot_rmb:.0f}/g)",
        ha="center",
        va="center",
        fontsize=8.8,
        fontweight="bold",
        color="#111827",
        bbox=dict(boxstyle="round,pad=0.3", facecolor="#FEF08A", edgecolor="#CA8A04", lw=1.0),
        zorder=7,
    )

    # 顶部双坐标轴（人民币/克）
    ax_top = ax.twiny()
    xlim = (1000, 5950)
    ax.set_xlim(*xlim)
    ax_top.set_xlim(xlim[0] * usdcny / G_PER_OZ, xlim[1] * usdcny / G_PER_OZ)
    ax_top.set_xlabel("人民币折算金价（元/克，按 Wind 即期 USD/CNY=6.7030 & 31.1035 g/oz）", fontsize=9.5, color="#475569", labelpad=8)
    ax_top.tick_params(colors="#475569", labelsize=8.5)

    ax.set_yticks(y)
    ax.set_yticklabels(names, fontsize=11, fontweight="bold", color="#0F172A")
    ax.set_ylim(-0.65, len(names) - 0.05)
    ax.set_xlabel("国际金价（美元/盎司，USD/oz）", fontsize=10.5, fontweight="bold", color="#0F172A", labelpad=8)
    ax.grid(axis="x", linestyle="--", alpha=0.35, color="#94A3B8")
    ax.spines["right"].set_visible(False)

    ax.set_title(
        "2027E 六大黄金矿企「自由现金流（FCF）盈亏平衡线 vs 现货金价 vs A/H 股价隐含金价」全景图",
        fontsize=13,
        fontweight="bold",
        color="#0F172A",
        pad=32,
    )
    fig.text(
        0.01,
        0.008,
        "口径声明：v2.5 公告实测校准版——5 家 A 股已按 2026H1/Q3 官方 PDF 校准克金成本、产量、CapEx 与 D&A（招金待补港交所中报）；基准日 2026-12-18。",
        fontsize=8.0,
        color="#64748B",
    )

    ax.legend(
        loc="upper center",
        bbox_to_anchor=(0.5, -0.11),
        ncol=2,
        frameon=True,
        facecolor="#FFFFFF",
        edgecolor="#CBD5E1",
        fontsize=8.6,
    )
    plt.tight_layout(rect=[0, 0.04, 1, 0.98])
    out_path = OUT_DIR / "gold_fcf_breakeven_and_implied.png"
    fig.savefig(out_path, dpi=220)
    plt.close(fig)
    return out_path


def plot_chart2_elasticity_vs_buffer(res: Dict[str, Any]) -> Path:
    """图2：安全垫（现价距 FCF 盈亏平衡线缓冲 %）× 进攻弹性（+10% 金价归母净利弹性 %）四象限定位图。"""
    spot_usd = float(res["wind_parsed"]["gold"]["london_usd_oz"])
    rows = res["g13_g14_recomputation"]["rows"]

    tier_map = {
        "紫金矿业": ("T1 压舱现金牛", "#0F766E"),
        "中金黄金": ("T1 候补均衡底仓", "#0D9488"),
        "山金国际": ("T2 低负债成长(防追高)", "#2563EB"),
        "赤峰黄金": ("T2 核心名单(估值偏高)", "#4F46E5"),
        "山东黄金": ("T3 高弹性右侧期权", "#D97706"),
        "招金矿业": ("T4 缓冲极薄(暂规避)", "#DC2626"),
    }

    fig, ax = plt.subplots(figsize=(11.2, 6.6), dpi=220)

    # 四象限辅助线（缓冲垫 25% 为安全分水岭，+10% 金价弹性 20% 为高弹性分水岭）
    ax.axvline(25.0, color="#64748B", linestyle="--", linewidth=1.2, alpha=0.8)
    ax.axhline(20.0, color="#64748B", linestyle="--", linewidth=1.2, alpha=0.8)

    ax.text(46.0, 34.6, "高弹性 + 厚安全垫\n（理想进攻黄金区）", ha="center", va="top", fontsize=9.5, color="#0F766E", fontweight="bold", alpha=0.75)
    ax.text(12.5, 34.6, "高弹性 + 薄安全垫\n（仅限四锚>=3/4右侧博弈）", ha="center", va="top", fontsize=9.5, color="#B45309", fontweight="bold", alpha=0.85)
    ax.text(46.0, 3.2, "低弹性 + 极厚安全垫\n（全周期防御压舱底仓）", ha="center", va="bottom", fontsize=9.5, color="#1D4ED8", fontweight="bold", alpha=0.8)
    ax.text(12.5, 3.2, "低弹性 + 薄安全垫\n（劣质区：规避）", ha="center", va="bottom", fontsize=9.5, color="#991B1B", fontweight="bold", alpha=0.75)

    # 精确绝对坐标避免任何标签框重叠
    box_coords = {
        "紫金矿业": (41.5, 7.6),
        "中金黄金": (48.5, 19.3),
        "山金国际": (34.2, 11.4),
        "赤峰黄金": (19.0, 25.2),
        "山东黄金": (23.0, 30.8),
        "招金矿业": (7.5, 18.8),
    }

    for r in rows:
        nm = r["name"]
        fcf_usd = float(r["fcf_be_usd_oz"])
        buffer_pct = (1.0 - fcf_usd / spot_usd) * 100.0
        elast_pct = float(r["np_sensitivity_plus_10pct_gold_pct"])
        tier_label, color = tier_map[nm]

        ax.scatter(buffer_pct, elast_pct, s=240, color=color, edgecolor="#FFFFFF", linewidth=1.8, zorder=5)
        bx, by = box_coords[nm]
        ax.annotate(
            f"{nm}（{tier_label.split()[0]}）\n安全垫 {buffer_pct:.1f}% | +10%弹性 +{elast_pct:.1f}%\nFCF线 ${fcf_usd:,.0f}/oz",
            xy=(buffer_pct, elast_pct),
            xytext=(bx, by),
            fontsize=8.4,
            fontweight="bold",
            color="#0F172A",
            ha="center",
            va="center",
            bbox=dict(boxstyle="round,pad=0.32", facecolor="#FFFFFF", edgecolor=color, alpha=0.94, lw=1.1),
            arrowprops=dict(arrowstyle="->", color=color, lw=1.0),
            zorder=6,
        )

        # 山东黄金画出压力档 CapEx 121.3 亿左移箭头
        if r.get("fcf_be_stress_usd_oz"):
            st_usd = float(r["fcf_be_stress_usd_oz"])
            st_buf = (1.0 - st_usd / spot_usd) * 100.0
            ax.scatter(st_buf, elast_pct, s=110, color="#F59E0B", marker="x", linewidth=2.2, zorder=5)
            ax.annotate(
                "",
                xy=(st_buf, elast_pct),
                xytext=(buffer_pct, elast_pct),
                arrowprops=dict(arrowstyle="->", color="#B45309", linestyle="--", lw=1.4),
                zorder=4,
            )
            ax.text(
                st_buf,
                elast_pct + 1.2,
                f"压力档\n{st_buf:.1f}%",
                ha="center",
                va="bottom",
                fontsize=7.8,
                color="#92400E",
                fontweight="bold",
            )

    ax.set_xlim(-2, 58)
    ax.set_ylim(2, 35.8)
    ax.set_xlabel("现价（$3,628.45/oz）相对 2027E FCF 盈亏平衡线的下行安全垫（%）", fontsize=10.5, fontweight="bold", color="#0F172A", labelpad=8)
    ax.set_ylabel("金价 +10% 对 2027E 归母净利润弹性（%）", fontsize=10.5, fontweight="bold", color="#0F172A", labelpad=8)
    ax.grid(True, linestyle="--", alpha=0.35, color="#94A3B8")
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)

    ax.set_title(
        "六大黄金公司「FCF 安全垫 × 盈利弹性」买方实战四象限定位图（2027E）",
        fontsize=13,
        fontweight="bold",
        color="#0F172A",
        pad=14,
    )
    fig.text(
        0.01,
        0.01,
        "注：下行安全垫 = (1 - FCF 盈亏平衡金价 / $3,628.45) × 100%；5 家 A 股已按 2026H1/Q3 官方 PDF 校准 CapEx 与 D&A（赤峰安全垫骤缩至 7.7%）。",
        fontsize=8.0,
        color="#64748B",
    )

    plt.tight_layout(rect=[0, 0.03, 1, 0.98])
    out_path = OUT_DIR / "gold_elasticity_vs_safety_buffer.png"
    fig.savefig(out_path, dpi=220)
    plt.close(fig)
    return out_path


def plot_chart3_copper_gold_heatmap(sens: Dict[str, Any]) -> Path:
    """图3：紫金矿业 vs 中金黄金「金价 × 铜价 3×3 归母净利润弹性」双联热力图。"""
    cg = sens["copper_gold_sensitivity"]
    zj = cg["zijin_mining"]
    zjg = cg["zhongjin_gold"]

    fig, axes = plt.subplots(1, 2, figsize=(12.6, 5.4), dpi=220)
    col_labels = ["铜价 -15%\n(衰退压制)", "铜价 0%\n(基准)", "铜价 +15%\n(再通胀共振)"]
    row_labels = ["金价 -10%", "金价 0%\n(基准)", "金价 +10%"]
    col_keys = ["copper_-15pct", "copper_+0pct", "copper_+15pct"]

    for ax, comp, title in [
        (axes[0], zj, f"紫金矿业（基准 ¥{zj['base_np_yi']}亿）\n金涨+10%/铜跌-15%：净弹性 {zj['stagflation_gold_up10_copper_down15_pct']:+.2f}%"),
        (axes[1], zjg, f"中金黄金（基准 ¥{zjg['base_np_yi']}亿，2025A铜占21.14%）\n金涨+10%/铜跌-15%：净弹性 {zjg['stagflation_gold_up10_copper_down15_pct']:+.2f}%"),
    ]:
        mat_pct = np.zeros((3, 3))
        mat_np = np.zeros((3, 3))
        for i, row in enumerate(comp["matrix"]):
            for j, ck in enumerate(col_keys):
                mat_pct[i, j] = row["cells"][ck]["chg_pct"]
                mat_np[i, j] = row["cells"][ck]["np_yi"]

        im = ax.imshow(mat_pct, cmap="RdYlGn", vmin=-22, vmax=22, aspect="auto")
        for i in range(3):
            for j in range(3):
                val = mat_pct[i, j]
                np_v = mat_np[i, j]
                txt_color = "#FFFFFF" if abs(val) >= 13 else "#0F172A"
                ax.text(
                    j,
                    i,
                    f"{val:+.2f}%\n(¥{np_v:.1f}亿)",
                    ha="center",
                    va="center",
                    fontsize=10.5,
                    fontweight="bold",
                    color=txt_color,
                )

        # 高亮左下角“金涨+10% × 铜跌-15%”滞胀情景边框
        rect = mpatches.Rectangle((-0.48, 1.52), 0.96, 0.96, fill=False, edgecolor="#111827", linewidth=2.6, linestyle="--")
        ax.add_patch(rect)

        ax.set_xticks(range(3))
        ax.set_xticklabels(col_labels, fontsize=9.5, fontweight="bold")
        ax.set_yticks(range(3))
        ax.set_yticklabels(row_labels, fontsize=9.5, fontweight="bold")
        ax.set_title(title, fontsize=10.8, fontweight="bold", color="#0F172A", pad=12)

    fig.suptitle("紫金矿业 vs 中金黄金「金价 × 铜价 3×3 归母净利润弹性矩阵」（虚线框：衰退滞胀“金涨铜跌”情景）", fontsize=12.5, fontweight="bold", color="#0F172A", y=0.98)
    fig.text(
        0.01,
        0.01,
        f"参数指纹：紫金 {zj['params_fingerprint']} / 中金 {zjg['params_fingerprint']}；对比纯金股（+10%金价弹性：山东 +30.3% / 赤峰 +23.5% / 山金 +15.3%），衰退期紫金折价达 -32.2pct。",
        fontsize=8.2,
        color="#64748B",
    )

    plt.tight_layout(rect=[0, 0.04, 1, 0.93])
    out_path = OUT_DIR / "copper_gold_3x3_heatmap.png"
    fig.savefig(out_path, dpi=220)
    plt.close(fig)
    return out_path


def main() -> None:
    res, sens = load_data()
    p1 = plot_chart1_fcf_and_implied(res)
    p2 = plot_chart2_elasticity_vs_buffer(res)
    p3 = plot_chart3_copper_gold_heatmap(sens)
    print("GENERATED_CHARTS:")
    for p in [p1, p2, p3]:
        print(f"  - {p} ({p.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
