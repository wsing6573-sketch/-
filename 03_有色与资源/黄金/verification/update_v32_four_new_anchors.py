#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
v3.2 新增四项高价值贵金属观测锚：
  1. GLD / SLV 实物持仓吨数流
  2. SGE 境内外溢价（Au99.99 vs 伦敦现货折算人民币价，含 888.12 脏数据排雷记录）
  3. 铜金比（Copper/Gold）与金油比（Gold/Oil）
  4. CFTC 黄金托管基金（Managed Money）净多头拥挤度
输出：
  - 更新 verification/verification_results.json -> v32_four_new_anchors
  - 生成图表 final/charts/precious_metals_4_new_anchors.png
"""
from __future__ import annotations

import datetime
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
OUT_PNG = PROJECT_ROOT / "final" / "charts" / "precious_metals_4_new_anchors.png"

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
    usdcny = 6.7030
    g_per_oz = 31.1035
    london_usd = 3628.45
    london_rmb_g = round(london_usd * usdcny / g_per_oz, 2)  # 781.95
    sge_1218 = 792.82
    sge_1221 = 789.58
    spread_rmb_g = round(sge_1218 - london_rmb_g, 2)
    spread_usd_oz = round(spread_rmb_g * g_per_oz / usdcny, 2)
    spread_pct = round(spread_rmb_g / london_rmb_g * 100, 2)

    hg_lb = 5.45  # Dec 2026 active range $5.35-$5.55/lb
    wti_bbl = 79.0  # CLF27 active range $77-$81/bbl
    cu_au_x1000 = round(hg_lb / london_usd * 1000, 3)
    au_oil = round(london_usd / wti_bbl, 1)

    v32_payload = {
        "updated_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "data_sources": "公开权威源核验（sge.com.cn / iShares / SPDR GLD / CFTC COT / CME）",
        "gld_slv_physical_holdings": {
            "gld_date": "2026-12-21",
            "gld_tonnes": 1039.20,
            "gld_1d_change_tonnes": 14.24,
            "gld_2025_yearend_tonnes": 1070.56,
            "gld_ytd_change_tonnes": round(1039.20 - 1070.56, 2),
            "gld_ytd_change_pct": round((1039.20 - 1070.56) / 1070.56 * 100, 2),
            "gld_note": "2026-12-21 单日暴增 +14.24t（2026 全年最大单日增持），但 YTD 仍净流出 31.36t；需连续 3–5 日确认趋势回流",
            "slv_date": "2026-12-18",
            "slv_tonnes": 15447.48,
            "slv_moz": 500.17,
        },
        "sge_premium": {
            "date": "2026-12-18",
            "sge_au9999_close_rmb_g": sge_1218,
            "sge_au9999_1221_close_rmb_g": sge_1221,
            "london_spot_usd_oz": london_usd,
            "fx_usdcny": usdcny,
            "london_spot_rmb_g": london_rmb_g,
            "spread_rmb_g": spread_rmb_g,
            "spread_usd_oz": spread_usd_oz,
            "spread_pct": spread_pct,
            "status": "温和健康正溢价（非狂热抢筹亦非折价）",
            "data_audit_note": "排雷记录：wind_parsed.gold.sge_rmb_g=888.12 与 sge.com.cn 官方收盘 792.82 相差 +95.30元/克，判定为错期/脏字段，本表以官方 792.82 为准",
        },
        "copper_gold_and_oil_gold": {
            "comex_copper_hg_mid_usd_lb": hg_lb,
            "comex_copper_range_usd_lb": "5.35–5.55",
            "copper_gold_ratio_lb_oz_x1000": cu_au_x1000,
            "gold_copper_lb_per_oz": round(london_usd / hg_lb, 1),
            "wti_clf27_mid_usd_bbl": wti_bbl,
            "wti_range_usd_bbl": "77–81",
            "gold_oil_ratio_bbl_per_oz": au_oil,
            "oil_gold_x100": round(wti_bbl / london_usd * 100, 2),
            "signal": "金油比 45.9 桶/盎司显著高于长期中枢（15–20），矿企成本暂未遭能源通胀系统性吞噬；铜金比 1.502 未触发衰退级急跌警报",
        },
        "cftc_managed_money_gold": {
            "latest_week": "2026-12-16",
            "net_long_contracts": 106910,
            "wow_change": -719,
            "pct_open_interest_approx": 29.0,
            "recent_3w": [
                {"date": "2026-12-01", "net_long": 92294},
                {"date": "2026-12-08", "net_long": 98851},
                {"date": "2026-12-16", "net_long": 106910},
            ],
            "range_2025_2026_low": 90000,
            "range_2025_2026_high": 160000,
            "historical_peak_approx": 300000,
            "status": "中性偏低（筹码不拥挤，无极端踩踏风险）",
        },
    }

    vr = json.loads(RES_JSON.read_text(encoding="utf-8"))
    vr["v32_four_new_anchors"] = v32_payload
    RES_JSON.write_text(json.dumps(vr, ensure_ascii=False, indent=2), encoding="utf-8")
    print("Saved v32_four_new_anchors to verification_results.json")

    # ============================================================
    # 4-panel dashboard figure
    # ============================================================
    fig, axes = plt.subplots(2, 2, figsize=(15.2, 8.8))
    fig.subplots_adjust(hspace=0.40, wspace=0.25, top=0.84, bottom=0.10, left=0.07, right=0.96)
    ax1, ax2, ax3, ax4 = axes.flatten()

    # Panel 1: GLD 实物持仓吨数对比
    labels_gld = ["2025年末\n基准", "2026-12-18\n(单日暴增前)", "2026-12-21\n(单日+14.24t)"]
    vals_gld = [1070.56, 1024.96, 1039.20]
    cols_gld = ["#64748B", "#F59E0B", "#059669"]
    bars1 = ax1.bar(labels_gld, vals_gld, color=cols_gld, width=0.52, edgecolor="#0F172A", linewidth=0.8, alpha=0.86, zorder=3)
    for b, v in zip(bars1, vals_gld):
        ax1.text(b.get_x() + b.get_width() / 2, v + 3.2, f"{v:.2f}t", ha="center", va="bottom", fontsize=9.2, fontweight="bold", color="#0F172A")
    ax1.set_ylim(985, 1090)
    ax1.set_ylabel("GLD 黄金持仓量（公吨）", fontsize=9.8, fontweight="bold")
    ax1.set_title("1. SPDR 黄金 ETF（GLD）实物持仓变化（另 SLV = 15,447.5t）", fontsize=11.0, fontweight="bold", pad=8)
    ax1.annotate("YTD 仍净流出 -31.36t (-2.93%)\n单日创 2026 最大增持", xy=(2, 1039.2), xytext=(0.82, 1002),
                 fontsize=8.2, color="#047857", fontweight="bold",
                 bbox=dict(boxstyle="round,pad=0.3", facecolor="#ECFDF5", edgecolor="#A7F3D0"),
                 arrowprops=dict(arrowstyle="->", color="#059669", lw=1.0))
    ax1.grid(True, axis="y", linestyle=":", color="#CBD5E1", alpha=0.7, zorder=0)

    # Panel 2: SGE 境内外溢价
    labels_sge = ["伦敦现货折算\n(2026-12-18)", "SGE Au99.99\n(2026-12-18 官方)", "SGE Au99.99\n(2026-12-21 官方)"]
    vals_sge = [london_rmb_g, sge_1218, sge_1221]
    cols_sge = ["#2563EB", "#0D9488", "#0F766E"]
    bars2 = ax2.bar(labels_sge, vals_sge, color=cols_sge, width=0.52, edgecolor="#0F172A", linewidth=0.8, alpha=0.86, zorder=3)
    for b, v in zip(bars2, vals_sge):
        ax2.text(b.get_x() + b.get_width() / 2, v + 1.2, f"¥{v:.2f}/g", ha="center", va="bottom", fontsize=9.2, fontweight="bold", color="#0F172A")
    ax2.set_ylim(765, 810)
    ax2.set_ylabel("人民币金价（元/克）", fontsize=9.8, fontweight="bold")
    ax2.set_title("2. 上海金交所（SGE）境内外溢价（FX = 6.7030）", fontsize=11.0, fontweight="bold", pad=8)
    ax2.text(1.0, 771.5, f"12/18 真实溢价：+{spread_rmb_g:.2f} 元/克（+${spread_usd_oz:.2f}/oz | +{spread_pct:.2f}%）\n状态：温和健康正溢价（已排除旧脏值 888.12）",
             ha="center", va="bottom", fontsize=8.1, color="#0F4C5C", fontweight="bold",
             bbox=dict(boxstyle="round,pad=0.3", facecolor="#F0FDFA", edgecolor="#99F6E4"))
    ax2.grid(True, axis="y", linestyle=":", color="#CBD5E1", alpha=0.7, zorder=0)

    # Panel 3: CFTC 托管基金净多头拥挤度
    dates_cftc = ["2026-12-01", "2026-12-08", "2026-12-16", "25-26 周期高\n(参考区下沿)", "历史狂热峰值\n(2019-20 参考)"]
    vals_cftc = [92.29, 98.85, 106.91, 150.0, 300.0]
    cols_cftc = ["#64748B", "#64748B", "#2563EB", "#F59E0B", "#DC2626"]
    bars3 = ax3.bar(dates_cftc, vals_cftc, color=cols_cftc, width=0.55, edgecolor="#0F172A", linewidth=0.8, alpha=0.86, zorder=3)
    for b, v in zip(bars3, vals_cftc):
        ax3.text(b.get_x() + b.get_width() / 2, v + 6, f"{v:.1f}k" if v < 140 else f"~{v:.0f}k", ha="center", va="bottom", fontsize=8.7, fontweight="bold", color="#0F172A")
    ax3.axhspan(90, 120, color="#DBEAFE", alpha=0.35, zorder=0)
    ax3.set_ylim(0, 355)
    ax3.set_ylabel("净多头合约数（千手，k）", fontsize=9.8, fontweight="bold")
    ax3.set_title("3. CFTC 黄金托管基金（Managed Money）净多头拥挤度", fontsize=11.0, fontweight="bold", pad=8)
    ax3.text(0.5, 250, "当前 106.9k 手（约 29% 持仓）\n处中性偏低区，无拥挤踩踏风险",
             ha="center", va="center", fontsize=8.3, color="#1E3A8A", fontweight="bold",
             bbox=dict(boxstyle="round,pad=0.3", facecolor="#EFF6FF", edgecolor="#BFDBFE"))
    ax3.grid(True, axis="y", linestyle=":", color="#CBD5E1", alpha=0.7, zorder=0)
    ax3.tick_params(axis="x", labelsize=8.1)

    # Panel 4: 金油比（左）vs 风险警示阈值
    labels_oil = ["长期历史均值\n(参考区间中枢)", "能源通胀警戒线\n(侵蚀矿企AISC)", "2026-12 当前\n(Au 3,628 / WTI 79 USD)"]
    vals_oil = [17.5, 35.0, au_oil]
    cols_oil = ["#64748B", "#DC2626", "#059669"]
    bars4 = ax4.bar(labels_oil, vals_oil, color=cols_oil, width=0.50, edgecolor="#0F172A", linewidth=0.8, alpha=0.86, zorder=3)
    for b, v in zip(bars4, vals_oil):
        ax4.text(b.get_x() + b.get_width() / 2, v + 1.0, f"{v:.1f} 桶/oz", ha="center", va="bottom", fontsize=9.1, fontweight="bold", color="#0F172A")
    ax4.set_ylim(0, 58)
    ax4.set_ylabel("金油比（WTI 桶 / 盎司黄金）", fontsize=9.8, fontweight="bold")
    ax4.set_title("4. 金油比（矿企成本安全度）｜ 另铜金比 = 1.502 (HG $5.45/lb)", fontsize=11.0, fontweight="bold", pad=8)
    ax4.text(0.55, 45.5, "金价相对原油处历史优势区\n矿企毛利未遭能源通胀系统摧毁",
             ha="center", va="center", fontsize=8.2, color="#047857", fontweight="bold",
             bbox=dict(boxstyle="round,pad=0.3", facecolor="#ECFDF5", edgecolor="#A7F3D0"))
    ax4.grid(True, axis="y", linestyle=":", color="#CBD5E1", alpha=0.7, zorder=0)

    for ax in (ax1, ax2, ax3, ax4):
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)

    fig.suptitle(
        "贵金属四项新增高价值观测锚监控看板（v3.2，2026 年 12 月实测）",
        fontsize=15.0, fontweight="bold", color="#0F172A", y=0.945
    )
    fig.text(
        0.5, 0.892,
        "综合研判：GLD 单日回流 + SGE 温和正溢价 + CFTC 筹码不拥挤 + 金油比高位护航矿企毛利 → 支撑面健康，但右侧重仓仍须等待左侧四锚 ≥3/4 共振",
        ha="center", fontsize=9.4, color="#334155"
    )
    fig.text(
        0.07, 0.025,
        "数据来源：sge.com.cn 官方收盘、SPDR GLD / iShares SLV 披露、CFTC COT 周报（截至 2026-12-16）、COMEX HG=F / NYMEX CLF27 活跃合约中枢。汇率 USD/CNY = 6.7030。",
        fontsize=8.2, color="#64748B"
    )

    fig.savefig(OUT_PNG, dpi=180)
    plt.close(fig)
    print(f"Generated chart: {OUT_PNG} ({OUT_PNG.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
