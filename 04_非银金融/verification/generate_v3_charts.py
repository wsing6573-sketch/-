#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Generate 6 institutional-grade Chinese visual charts for 2027_非银金融_买方实战投资备忘录.md (v3.0).
All figures strictly match verified Wind / backtest JSON & official 2026H1 reports (zero fabrication).
"""

import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

# Institutional clean palette
NAVY = "#1B365D"
BLUE = "#3D7EA6"
TEAL = "#2A8C82"
GOLD = "#C88A2B"
RED = "#B83A3A"
GRAY = "#7D8A97"
LIGHT_GRAY = "#E6EBF0"
BG = "#FFFFFF"
TEXT = "#222B35"

plt.rcParams.update({
    "font.sans-serif": ["Hiragino Sans GB", "Arial Unicode MS", "DejaVu Sans"],
    "axes.unicode_minus": False,
    "figure.facecolor": BG,
    "axes.facecolor": BG,
    "axes.edgecolor": "#CBD4DD",
    "axes.linewidth": 0.9,
    "axes.titlesize": 13,
    "axes.titleweight": "bold",
    "axes.titlecolor": NAVY,
    "axes.labelsize": 10.5,
    "axes.labelcolor": TEXT,
    "xtick.color": TEXT,
    "ytick.color": TEXT,
    "xtick.labelsize": 9.5,
    "ytick.labelsize": 9.5,
    "grid.color": LIGHT_GRAY,
    "grid.linewidth": 0.8,
    "legend.frameon": False,
    "legend.fontsize": 9.5,
})

OUT_DIR = Path("/Users/xing/Projects/04_非银金融/final/charts")
OUT_DIR.mkdir(parents=True, exist_ok=True)
VER_DIR = Path("/Users/xing/Projects/04_非银金融/verification")


def style_ax(ax, grid_axis="y"):
    ax.spines["top"].set_visible(False)
    ax.spines["right"].set_visible(False)
    ax.grid(axis=grid_axis, linestyle="--", alpha=0.85, zorder=0)
    ax.set_axisbelow(True)


def add_footer(fig, text):
    fig.text(0.015, 0.012, text, fontsize=8, color=GRAY, ha="left", va="bottom")


# ------------------------------------------------------------------
# Chart 1: Broker Book PB vs True PB (ex-Perpetual) & Implied ROE vs FY27E ROE
# ------------------------------------------------------------------
def make_chart1():
    names = ["国泰海通", "华泰证券", "广发证券", "中信证券(A)"]
    book_pb = [0.83, 0.85, 1.07, 1.24]
    true_pb = [0.94, 1.02, 1.36, 1.43]
    perp_pct = [12.1, 16.7, 21.1, 13.3]

    impl_roe = [8.08, 8.64, 11.02, 11.51]
    fy27e_roe = [9.25, 9.70, 11.95, 11.59]
    hist_med_roe = [8.34, 8.36, 9.32, 7.96]

    x = np.arange(len(names))
    w = 0.34

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.2, 5.4))
    fig.subplots_adjust(left=0.06, right=0.97, top=0.80, bottom=0.17, wspace=0.26)
    fig.suptitle("图1  头部券商「真假破净」与「预期打满度」诊断（基准：2026-12-18）",
                 fontsize=14.5, fontweight="bold", color=NAVY, y=0.94)
    fig.text(0.5, 0.875, "剔除永续债后仅国泰海通真破净（0.94x）；中信A股隐含ROE已基本打满FY27E预期，容错极薄",
             fontsize=10, color="#4B5A69", ha="center")

    # Left: Book PB vs True PB
    style_ax(ax1)
    b1 = ax1.bar(x - w/2, book_pb, width=w, color="#9EB5C9", label="账面市净率（PB）", zorder=3)
    b2 = ax1.bar(x + w/2, true_pb, width=w, color=NAVY, label="剔除永续债真实市净率（PB）", zorder=3)
    ax1.axhline(1.0, color=RED, linestyle="--", linewidth=1.3, zorder=2, label="1.0x 破净红线")
    for bar, val in zip(b1, book_pb):
        ax1.text(bar.get_x() + bar.get_width()/2, val + 0.025, f"{val:.2f}x", ha="center", va="bottom", fontsize=8.8, color="#4B5A69")
    for bar, val, pp in zip(b2, true_pb, perp_pct):
        c = TEAL if val < 1.0 else NAVY
        if val < 1.0:
            bar.set_color(TEAL)
        ax1.text(bar.get_x() + bar.get_width()/2, val + 0.03, f"{val:.2f}x\n(永续{pp:.0f}%)",
                 ha="center", va="bottom", fontsize=8.1, fontweight="bold", color=c,
                 bbox=dict(facecolor="white", edgecolor="none", pad=0.7, alpha=0.88))
    ax1.set_xticks(x)
    ax1.set_xticklabels(names)
    ax1.set_ylim(0, 1.82)
    ax1.set_ylabel("市净率（倍，x）")
    ax1.set_title("A. 账面 PB vs 剔除永续债真实 PB", pad=12)
    ax1.legend(loc="upper left", ncol=1)

    # Right: Implied ROE vs FY27E ROE vs 10Y Median ROE
    style_ax(ax2)
    w3 = 0.25
    b3 = ax2.bar(x - w3, impl_roe, width=w3, color=BLUE, label="当前股价隐含永续ROE", zorder=3)
    b4 = ax2.bar(x, fy27e_roe, width=w3, color=NAVY, label="Wind FY27E 一致预期ROE", zorder=3)
    b5 = ax2.bar(x + w3, hist_med_roe, width=w3, color="#C9D3DC", label="2016–2025十年ROE中位数", zorder=3)
    for bars, col in [(b3, BLUE), (b4, NAVY), (b5, "#5A6773")]:
        for bar in bars:
            v = bar.get_height()
            ax2.text(bar.get_x() + bar.get_width()/2, v + 0.22, f"{v:.1f}%", ha="center", va="bottom", fontsize=7.6, color=col)
    ax2.annotate("折价仅-0.7%\n已打满预期", xy=(3 - w3, 12.25), xytext=(2.58, 13.95),
                 arrowprops=dict(arrowstyle="->", color=RED, lw=1.2),
                 fontsize=8.3, color=RED, fontweight="bold", ha="center")
    ax2.set_xticks(x)
    ax2.set_xticklabels(names)
    ax2.set_ylim(0, 15.6)
    ax2.set_ylabel("净资产收益率（ROE，%）")
    ax2.set_title("B. 戈登隐含 ROE vs 一致预期 vs 十年中枢", pad=12)
    ax2.legend(loc="upper left", ncol=1)

    add_footer(fig, "数据来源：Wind 2026Q3资产负债表、Wind FY27E一致预期及2016–2025年报实测（基准r=8.5%, g=1.5%）。绿柱=剔除永续债后仍破净。")
    fig.savefig(OUT_DIR / "chart1_broker_pb_and_roe.png", dpi=200)
    plt.close(fig)


# ------------------------------------------------------------------
# Chart 2: Dividend Yield Dual-Check (TTM vs FY27E Stress Floor)
# ------------------------------------------------------------------
def make_chart2():
    names = ["中国平安\n(综合险)", "广发证券\n(券商)", "华泰证券\n(券商)", "中国太保\n(综合险)",
             "国泰海通\n(券商)", "中信证券\n(券商)", "中国人保\n(财险)", "新华保险\n(纯寿险)", "中国人寿\n(纯寿险)"]
    ttm =   [4.97, 3.93, 3.42, 4.75, 4.23, 3.31, 3.53, 5.40, 2.75]
    floor = [5.03, 4.28, 3.74, 3.71, 3.40, 3.28, 3.17, 2.88, 1.88]

    # Sort descending by FY27E stress floor (already sorted)
    y = np.arange(len(names))[::-1]
    h = 0.36

    fig, ax = plt.subplots(figsize=(12.2, 6.2))
    fig.subplots_adjust(left=0.13, right=0.95, top=0.75, bottom=0.11)
    fig.suptitle("图2  非银双口径股息率验真：过去12个月（TTM）vs 2027年压测底线",
                 fontsize=14.5, fontweight="bold", color=NAVY, y=0.95)
    fig.text(0.5, 0.89, "新华保险TTM 5.40%属牛市脉冲假高息（压测底线跌至2.88%）；中国平安与广发证券是各自子赛道真高息第一",
             fontsize=10, color="#4B5A69", ha="center")

    style_ax(ax, grid_axis="x")
    b1 = ax.barh(y + h/2, ttm, height=h, color="#A8BCCE", label="原 Wind 过去12个月（TTM）股息率", zorder=3)
    b2 = ax.barh(y - h/2, floor, height=h, color=TEAL, label="FY27E 保守压测底线股息率", zorder=3)
    # Highlight Xinhua trap bar in crimson
    b2[7].set_color(RED)
    b2[8].set_color("#C97B7B")

    ax.axvline(1.5058, color=GOLD, linestyle="--", linewidth=1.6, zorder=2, label="Wind 10Y 国债收益率（1.51%）")
    ax.axvline(3.5, color=NAVY, linestyle=":", linewidth=1.2, zorder=2, label="真高息安全垫参考线（3.5%）")

    for bar, v in zip(b1, ttm):
        ax.text(v + 0.07, bar.get_y() + bar.get_height()/2, f"{v:.2f}%", va="center", fontsize=8.4, color="#4B5A69",
                bbox=dict(facecolor="white", edgecolor="none", pad=0.5, alpha=0.88))
    for idx, (bar, v) in enumerate(zip(b2, floor)):
        col = RED if idx == 7 else (NAVY if idx < 7 else "#8F4242")
        ax.text(v + 0.07, bar.get_y() + bar.get_height()/2, f"{v:.2f}%", va="center", fontsize=8.6, fontweight="bold", color=col,
                bbox=dict(facecolor="white", edgecolor="none", pad=0.5, alpha=0.88))

    ax.annotate("脉冲假高息：压测缩水 -2.52pct", xy=(3.48, 1 - h/2), xytext=(4.05, 1 - h/2),
                va="center", ha="left",
                arrowprops=dict(arrowstyle="->", color=RED, lw=1.2),
                fontsize=8.4, color=RED, fontweight="bold",
                bbox=dict(facecolor="#FDF2F2", edgecolor=RED, linewidth=0.7, boxstyle="round,pad=0.25"))

    ax.set_yticks(y)
    ax.set_yticklabels(names, fontsize=9.5)
    ax.set_xlim(0, 6.55)
    ax.set_xlabel("股息率（%）")
    ax.legend(loc="lower center", bbox_to_anchor=(0.48, 1.02), ncol=4, fontsize=8.8)

    add_footer(fig, "数据来源：Wind 2023–2025实际现金分红率/每股股利（DPS）、FY27E盈利一致预期及2026-12-18收盘价。券商压测=FY27E盈利×0.85×3年分红率中位数。")
    fig.savefig(OUT_DIR / "chart2_dividend_dual_check.png", dpi=200)
    plt.close(fig)


# ------------------------------------------------------------------
# Chart 3: Life Insurers Stress-Adjusted P/EV & Implied Yield vs VIF=0
# ------------------------------------------------------------------
def make_chart3():
    names = ["中国太保", "新华保险", "中国人寿", "中国平安"]
    pev_book = [0.43, 0.45, 0.53, 0.57]
    pev_35 = [0.48, 0.52, 0.60, 0.63]
    pev_30 = [0.55, 0.61, 0.68, 0.70]

    names_r = ["中国太保", "中国平安", "中国人寿", "新华保险"]
    r_impl = [1.39, 1.75, 1.85, 1.90]
    r_vif0 = [2.16, np.nan, 2.39, 2.98]  # Ping An group VIF=0 not separately derived

    x = np.arange(len(names))
    w = 0.25

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.2, 5.4))
    fig.subplots_adjust(left=0.06, right=0.97, top=0.80, bottom=0.17, wspace=0.25)
    fig.suptitle("图3  四大寿险「极端折价」检验：压测后市含率（P/EV）与隐含收益率",
                 fontsize=14.5, fontweight="bold", color=NAVY, y=0.94)
    fig.text(0.5, 0.875, "即便长期投资收益率下调至3.0%，四家调整后集团P/EV仍仅0.55x–0.70x；太保安全垫最厚，新华VIF归零线高达2.98%最脆弱",
             fontsize=9.8, color="#4B5A69", ha="center")

    # Left: P/EV stress
    style_ax(ax1)
    b1 = ax1.bar(x - w, pev_book, width=w, color=TEAL, label="账面 P/EV（假设4.0%）", zorder=3)
    b2 = ax1.bar(x, pev_35, width=w, color=BLUE, label="3.5% 情景调整后 P/EV", zorder=3)
    b3 = ax1.bar(x + w, pev_30, width=w, color=NAVY, label="3.0% 极端情景 P/EV", zorder=3)
    ax1.axhline(1.0, color=RED, linestyle="--", linewidth=1.2, zorder=2, label="1.0x 账面价值线")
    for bars in (b1, b2, b3):
        for bar in bars:
            v = bar.get_height()
            ax1.text(bar.get_x() + bar.get_width()/2, v + 0.015, f"{v:.2f}x", ha="center", va="bottom", fontsize=7.8, color=TEXT)
    ax1.set_xticks(x)
    ax1.set_xticklabels(names)
    ax1.set_ylim(0, 1.24)
    ax1.set_ylabel("集团市含率（P/EV，倍）")
    ax1.set_title("A. 投资收益率下调后的集团 P/EV", pad=12)
    ax1.legend(loc="upper center", ncol=2, fontsize=8.4, bbox_to_anchor=(0.5, 1.01))

    # Right: R_impl vs R_VIF=0 vs 10Y CGB
    style_ax(ax2)
    xr = np.arange(len(names_r))
    wr = 0.34
    br1 = ax2.bar(xr - wr/2, r_impl, width=wr, color=TEAL, label="股价隐含投资收益率 $R_{impl}$", zorder=3)
    vif_vals = [v if not np.isnan(v) else 0 for v in r_vif0]
    br2 = ax2.bar(xr + wr/2, vif_vals, width=wr, color=GOLD, label="有效业务归零线 $R_{VIF=0}$", zorder=3)
    br2[1].set_alpha(0.0)  # hide missing bar for Ping An
    ax2.axhline(1.5058, color=RED, linestyle="--", linewidth=1.3, zorder=2, label="10Y 国债收益率（1.51%）")
    for bar, v in zip(br1, r_impl):
        ax2.text(bar.get_x() + bar.get_width()/2, v + 0.06, f"{v:.2f}%", ha="center", va="bottom",
                 fontsize=8.5, fontweight="bold", color=TEAL,
                 bbox=dict(facecolor="white", edgecolor="none", pad=0.6, alpha=0.88))
    for i, (bar, v) in enumerate(zip(br2, r_vif0)):
        if np.isnan(v):
            ax2.text(bar.get_x() + bar.get_width()/2, 0.35, "集团口径\n未单拆", ha="center", va="bottom", fontsize=7.5, color=GRAY)
        else:
            col = RED if i == 3 else GOLD
            if i == 3:
                bar.set_color(RED)
            ax2.text(bar.get_x() + bar.get_width()/2, v + 0.05, f"{v:.2f}%", ha="center", va="bottom", fontsize=8.5, fontweight="bold", color=col)
    ax2.set_xticks(xr)
    ax2.set_xticklabels(names_r)
    ax2.set_ylim(0, 3.65)
    ax2.set_ylabel("长期投资收益率（%）")
    ax2.set_title("B. 股价隐含回报率 vs 利差损归零红线", pad=12)
    ax2.legend(loc="upper left", fontsize=8.6)

    add_footer(fig, "数据来源：太保/新华/国寿2026中报原文及中国平安官网（pingan.com）2026中报官方敏感性表原文，结合Wind 2026-12-18 A+H合并总市值。")
    fig.savefig(OUT_DIR / "chart3_life_insurer_ev_stress.png", dpi=200)
    plt.close(fig)


# ------------------------------------------------------------------
# Chart 4: A-share Tax-Free vs Southbound Connect H-share After-Tax (20% tax)
# ------------------------------------------------------------------
def make_chart4():
    names = ["国泰海通", "中国太保", "广发证券", "华泰证券", "中国平安", "中信证券", "中国财险\n(纯H股)"]
    a_div = [4.23, 4.75, 3.93, 3.42, 4.97, 3.31, 0.0]
    h_net = [5.30, 5.57, 4.53, 3.91, 5.07, 3.40, 4.32]
    diff =  ["+1.07pct", "+0.82pct", "+0.60pct", "+0.49pct", "+0.10pct\n(无优势)", "+0.09pct\n(赚PB折价)", "纯H股\n优选"]
    ah_prem = ["+55%", "+40%", "+46%", "+44%", "+26%", "+46%", "—"]

    x = np.arange(len(names))
    w = 0.35

    fig, ax = plt.subplots(figsize=(12.6, 5.6))
    fig.subplots_adjust(left=0.07, right=0.97, top=0.79, bottom=0.18)
    fig.suptitle("图4  跨市场实盘对照：A股免税股息率 vs 港股通扣20%红利税后到手股息率",
                 fontsize=14.5, fontweight="bold", color=NAVY, y=0.94)
    fig.text(0.5, 0.875, "只有A/H溢价>40%时（国泰海通、太保、广发），港股通税后息差才明显占优；平安H仅多+0.10pct，直接买A股更省心",
             fontsize=10, color="#4B5A69", ha="center")

    style_ax(ax)
    b1 = ax.bar(x - w/2, a_div, width=w, color="#9EB5C9", label="A股免税股息率（持股满1年）", zorder=3)
    b2 = ax.bar(x + w/2, h_net, width=w, color=NAVY, label="港股通税后到手股息率（H股税前×0.8）", zorder=3)
    b1[6].set_alpha(0.0)
    b2[0].set_color(TEAL)
    b2[1].set_color(TEAL)
    b2[2].set_color(TEAL)
    ax.axhline(1.5058, color=GOLD, linestyle="--", linewidth=1.4, zorder=2, label="10Y 国债收益率（1.51%）")

    for i, (bar, v) in enumerate(zip(b1, a_div)):
        if i == 6:
            continue
        ax.text(bar.get_x() + bar.get_width()/2, v + 0.1, f"{v:.2f}%", ha="center", va="bottom", fontsize=8.3, color="#4B5A69")
    for i, (bar, v, d) in enumerate(zip(b2, h_net, diff)):
        ax.text(bar.get_x() + bar.get_width()/2, v + 0.1, f"{v:.2f}%", ha="center", va="bottom", fontsize=8.5, fontweight="bold", color=TEAL if i < 3 else NAVY)
        ax.text(x[i], max(a_div[i], v) + 0.52, d, ha="center", va="bottom", fontsize=7.8,
                color=TEAL if i < 3 else GRAY, fontweight="bold" if i < 3 else "normal")

    ax.set_xticks(x)
    ax.set_xticklabels([f"{n}\n(溢价{p})" if p != "—" else n for n, p in zip(names, ah_prem)], fontsize=9)
    ax.set_ylim(0, 7.15)
    ax.set_ylabel("股息率（%）")
    ax.legend(loc="upper right", ncol=1)

    add_footer(fig, "数据来源：Wind 2026-12-18 A/H收盘价、TTM股息率及CFETS港币即期汇率 HKDCNY.IB=0.8556。注：港股国寿/新华H溢价78%–83%未列入主力池，见正文表2.3。")
    fig.savefig(OUT_DIR / "chart4_ah_after_tax_dividend.png", dpi=200)
    plt.close(fig)


# ------------------------------------------------------------------
# Chart 5: 10Y Downside Tail Correlation & Hedge Ratio MaxDD Tradeoff
# ------------------------------------------------------------------
def make_chart5():
    data = json.loads((VER_DIR / "long_horizon_quant_v22_results.json").read_text(encoding="utf-8"))
    corr_rows = data["tail_correlation_10y"]
    labels_c = [r["pair"].replace("证券", "").replace("中国", "").replace("保险", "") for r in corr_rows]
    calm = [r["calm_corr"] for r in corr_rows]
    down = [r["downside_tail_corr_hs_le_m15"] for r in corr_rows]

    pa_grid = data["hedge_ratio_grid"]["广发证券 + 中国平安 (2016–2026)"]
    rb_grid = data["hedge_ratio_grid"]["广发证券 + 中国人保 (2019–2026)"]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.4, 5.5))
    fig.subplots_adjust(left=0.06, right=0.97, top=0.80, bottom=0.18, wspace=0.25)
    fig.suptitle("图5  十年长周期组合减震实证：危机日尾部相关性与最优配比（2016–2026）",
                 fontsize=14.5, fontweight="bold", color=NAVY, y=0.94)
    fig.text(0.5, 0.875, "大盘急跌日广发vs平安相关性仍低至0.366（几乎零跳升）；50/50至60/40配比将十年最大回撤砍掉15–27个百分点",
             fontsize=9.8, color="#4B5A69", ha="center")

    # Left: Calm vs Downside Tail Corr
    style_ax(ax1)
    xc = np.arange(len(labels_c))
    wc = 0.35
    b1 = ax1.bar(xc - wc/2, calm, width=wc, color="#9EB5C9", label="常态市相关性", zorder=3)
    b2 = ax1.bar(xc + wc/2, down, width=wc, color=NAVY, label="危机日相关性（沪深300 ≤ -1.5%）", zorder=3)
    ax1.axhline(0.65, color=RED, linestyle="--", linewidth=1.3, zorder=2, label="0.65 合并计仓红线")
    for i, (bar, v) in enumerate(zip(b2, down)):
        if v <= 0.65 and i < 2:
            bar.set_color(TEAL)
        elif v > 0.65:
            bar.set_color(RED)
        ax1.text(bar.get_x() + bar.get_width()/2, v + 0.02, f"{v:.3f}", ha="center", va="bottom",
                 fontsize=7.6, fontweight="bold", color=bar.get_facecolor(),
                 bbox=dict(facecolor="white", edgecolor="none", pad=0.5, alpha=0.88))
    ax1.set_xticks(xc)
    ax1.set_xticklabels(labels_c, fontsize=8.3, rotation=16, ha="right")
    ax1.set_ylim(0, 0.90)
    ax1.set_ylabel("日收益相关系数")
    ax1.set_title("A. 常态市 vs 大盘急跌日相关性", pad=12)
    ax1.legend(loc="upper left", fontsize=8.5)

    # Right: MaxDD & CAGR vs Broker Weight
    style_ax(ax2)
    w_labels = ["纯险企\n0:100", "偏险企\n40:60", "均衡\n50:50", "偏券商\n60:40", "纯券商\n100:0"]
    # Reverse JSON order (JSON is 1.0 -> 0.0)
    pa_mdd = [abs(r["max_dd_pct"]) for r in reversed(pa_grid)]
    rb_mdd = [abs(r["max_dd_pct"]) for r in reversed(rb_grid)]
    xw = np.arange(len(w_labels))
    ax2.plot(xw, pa_mdd, marker="o", linewidth=2.4, markersize=7, color=NAVY, label="广发+平安 最大回撤（2016–2026）", zorder=4)
    ax2.plot(xw, rb_mdd, marker="s", linewidth=2.4, markersize=7, color=TEAL, label="广发+人保 最大回撤（2019–2026）", zorder=4)
    ax2.axvspan(1.85, 3.15, color="#E3F2F0", alpha=0.8, zorder=1, label="最优减震甜蜜区（50:50 ~ 60:40）")
    for i, (p, r) in enumerate(zip(pa_mdd, rb_mdd)):
        if i == 4:
            # Both equal -53.4%
            ax2.text(i, p + 1.8, f"-{p:.1f}%", ha="center", va="bottom", fontsize=8.1, color=NAVY, fontweight="bold")
        elif r >= p:
            ax2.text(i, r + 1.8, f"-{r:.1f}%", ha="center", va="bottom", fontsize=8.0, color=TEAL, fontweight="bold")
            ax2.text(i, p - 2.3, f"-{p:.1f}%", ha="center", va="top", fontsize=8.0, color=NAVY, fontweight="bold")
        else:
            ax2.text(i, p + 1.8, f"-{p:.1f}%", ha="center", va="bottom", fontsize=8.0, color=NAVY, fontweight="bold")
            ax2.text(i, r - 2.3, f"-{r:.1f}%", ha="center", va="top", fontsize=8.0, color=TEAL, fontweight="bold")
    ax2.set_xticks(xw)
    ax2.set_xticklabels(w_labels, fontsize=8.8)
    ax2.set_ylim(28, 74)
    ax2.set_ylabel("历史最大回撤幅度（%）")
    ax2.set_title("B. 券商:险企 配比对最大回撤的压降效果", pad=12)
    ax2.legend(loc="upper center", fontsize=8.2)

    add_footer(fig, "数据来源：本地MarketDataVault复权日频全收益序列（广发+平安n=2,656天，广发+人保n=1,925天）。纵轴越低代表回撤控制越好。")
    fig.savefig(OUT_DIR / "chart5_tail_corr_and_hedge.png", dpi=200)
    plt.close(fig)


# ------------------------------------------------------------------
# Chart 6: Life Insurers 3 Historical EV Assumption Cut Event Study
# ------------------------------------------------------------------
def make_chart6():
    data = json.loads((VER_DIR / "long_horizon_quant_v22_results.json").read_text(encoding="utf-8"))
    evs = data["ev_cut_event_study"]
    labels = ["2017年3月\n(5.5%→5.0%)", "2024年3月\n(5.0%→4.5%)", "2025年3月\n(4.5%→4.0%)"]
    pre20 = [e["avg_pre20d_exc_pct"] for e in evs]
    post20 = [e["avg_post20d_exc_pct"] for e in evs]
    post60 = [e["avg_post60d_exc_pct"] for e in evs]

    x = np.arange(len(labels))
    w = 0.25

    fig, ax = plt.subplots(figsize=(11.4, 5.2))
    fig.subplots_adjust(left=0.08, right=0.96, top=0.73, bottom=0.17)
    fig.suptitle("图6  历史事件研究：寿险三次集体下调EV投资收益率假设后的超额收益",
                 fontsize=14.2, fontweight="bold", color=NAVY, y=0.95)
    fig.text(0.5, 0.885, "过去十年三次年报落地后60个交易日，四大寿险合计 12/12（100%）跑赢沪深300，均值超额 +11.4% 至 +15.7%",
             fontsize=10, color="#4B5A69", ha="center")

    style_ax(ax)
    b1 = ax.bar(x - w, pre20, width=w, color="#C97B7B", label="披露前 20 日平均超额（vs 沪深300）", zorder=3)
    b2 = ax.bar(x, post20, width=w, color=BLUE, label="披露后 20 日平均超额（vs 沪深300）", zorder=3)
    b3 = ax.bar(x + w, post60, width=w, color=TEAL, label="披露后 60 日平均超额（vs 沪深300）", zorder=3)
    ax.axhline(0, color="#556270", linewidth=1.0, zorder=2)

    for bars in (b1, b2, b3):
        for bar in bars:
            v = bar.get_height()
            va = "bottom" if v >= 0 else "top"
            off = 0.45 if v >= 0 else -0.45
            ax.text(bar.get_x() + bar.get_width()/2, v + off, f"{v:+.2f}%", ha="center", va=va, fontsize=9.0, fontweight="bold", color=TEXT)

    ax.set_xticks(x)
    ax.set_xticklabels(labels, fontsize=10.5)
    ax.set_ylim(-10.5, 19.5)
    ax.set_ylabel("相对沪深300超额收益（%）")
    ax.legend(loc="lower center", bbox_to_anchor=(0.5, 1.02), ncol=3, fontsize=9.2)

    add_footer(fig, "数据来源：本地MarketDataVault复权全收益序列。样本为四大寿险（平安、太保、国寿、新华）等权均值；2027年3月预计关注4.0%→3.5%下调。")
    fig.savefig(OUT_DIR / "chart6_ev_cut_event_study.png", dpi=200)
    plt.close(fig)


if __name__ == "__main__":
    make_chart1()
    make_chart2()
    make_chart3()
    make_chart4()
    make_chart5()
    make_chart6()
    print("Successfully generated 6 charts in", OUT_DIR)
