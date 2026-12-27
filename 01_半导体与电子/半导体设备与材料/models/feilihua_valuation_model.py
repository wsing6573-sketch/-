#!/usr/bin/env python3
"""
菲利华（300395.SZ）重仓级定量客观估值模型（2026-12-25 基准）
包含：
  1. 技术面 MA20 / MA60 / 5日均量 / 阶段高点回撤精确计算（Wind 60交易日实测）
  2. 10年三阶段 FCFF DCF 模型（严格计提重资产 CapEx 与高营运资本 ΔNWC）
  3. 三分部 SOTP 模型（半导体石英 + 航空航天石英纤维 + AI高频高速石英电子布 + 净现金）
  4. 2031E 终局市值与 5年年化 IRR / 12% & 15% 安全买价上限反推
"""
from __future__ import annotations
import json
from pathlib import Path
import numpy as np

OUT_JSON = Path("/Users/xing/Projects/行业与个股研究/01_半导体与电子/半导体设备与材料/models/feilihua_valuation_results.json")

PRICE = 58.89
SHARES_BASIC_YI = 5.25727082
SHARES_YI = 5.25727082 + 0.04406000  # 完全稀释股本：含 2026-09-24 授予的 440.60 万股第二类限制性股票 (+0.84%)
MCAP_YI = PRICE * SHARES_YI  # 完全稀释总市值 312.1954 亿元

CLOSES_60 = [
    88.49, 92.7, 94.92, 90.44, 83.51, 79.08, 80.06, 78.65, 74.82, 76.27,
    75.47, 77.39, 78.83, 74.92, 76.81, 75.25, 71.2, 72.95, 67.2, 62.86,
    66.04, 62.58, 68.79, 69.43, 67.82, 68.41, 68.14, 70.84, 71.34, 66.98,
    61.61, 61.64, 63.2, 63.89, 59.44, 61.48, 60.53, 57.4, 57.14, 65.09,
    67.98, 67.23, 69.7, 70.45, 65.87, 63.12, 64.79, 63.76, 65.91, 64.74,
    63.59, 64.42, 65.6, 65.83, 66.31, 65.92, 63.2, 60.68, 61.3, 58.89,
]
VOLS_5 = [12293027, 12316824, 9795994, 8745596, 6909742]

MA20 = float(np.mean(CLOSES_60[-20:]))
MA60 = float(np.mean(CLOSES_60))
HIGH_60 = float(np.max(CLOSES_60))
DD_FROM_60H = (PRICE / HIGH_60 - 1.0) * 100.0
VOL_MA5_WAN = float(np.mean(VOLS_5) / 1e4)

# 资产负债表桥接（2026Q3 财报附注实测校准，亿元）
# 广义现金 = 货币资金 11.5822 + 交易性金融资产(理财) 3.9763 = 15.5585 亿
# 有息负债 = 短期借款 1.2035 + 一年内到期非流动负债(长借重分类) 1.5173 + 长期借款 0.2868 = 3.0076 亿
CASH_YI = 11.5822 + 3.9763
DEBT_YI = 1.2035 + 1.5173 + 0.2868
NET_CASH_YI = CASH_YI - DEBT_YI  # +12.5509 亿


def run_dcf(rev_2026: float, growth_rates: list[float], ebit_margins: list[float], capex_pcts: list[float], nwc_pct: float, tax_rate: float, wacc: float, g: float) -> dict:
    rev = rev_2026
    pv_fcff = 0.0
    rows = []
    for t, (gr, em, cx_p) in enumerate(zip(growth_rates, ebit_margins, capex_pcts), start=1):
        prev = rev
        rev = prev * (1.0 + gr)
        ebit = rev * em
        nopat = ebit * (1.0 - tax_rate)
        da = rev * 0.085  # 重资产石英窑炉+织布机，折旧摊销约占营收 8.5%
        capex = rev * cx_p
        dnwc = (rev - prev) * nwc_pct  # 严苛计提 35% 营运资本增量（对应应收+存货高周转天数）
        fcff = nopat + da - capex - dnwc
        pv = fcff / ((1.0 + wacc) ** t)
        pv_fcff += pv
        rows.append({"year": 2026 + t, "rev": round(rev, 2), "nopat": round(nopat, 2), "fcff": round(fcff, 2)})

    tv = rows[-1]["fcff"] * (1.0 + g) / (wacc - g)
    pv_tv = tv / ((1.0 + wacc) ** len(growth_rates))
    ev = pv_fcff + pv_tv
    eq = ev + NET_CASH_YI
    return {
        "ev_yi": round(ev, 2),
        "eq_val_yi": round(eq, 2),
        "per_share": round(eq / SHARES_YI, 2),
        "fcff_2027": rows[0]["fcff"],
        "fcff_2031": rows[4]["fcff"],
        "fcff_2036": rows[-1]["fcff"],
        "rev_2031": rows[4]["rev"],
        "rev_2036": rows[-1]["rev"],
    }


def main():
    # 以 2026E 一致预期营收 29.53 亿元为起点
    # Base: 2027-2031E 营收增速 40%, 30%, 20%, 14%, 10% -> 2031E 80.9 亿; 32-36E 8%, 7%, 6%, 5%, 4%
    base_gr = [0.40, 0.30, 0.20, 0.14, 0.10, 0.08, 0.07, 0.06, 0.05, 0.04]
    base_em = [0.29, 0.30, 0.30, 0.295, 0.29, 0.285, 0.28, 0.275, 0.27, 0.27]
    base_cx = [0.22, 0.18, 0.14, 0.12, 0.10, 0.09, 0.085, 0.085, 0.08, 0.08]

    bear_gr = [0.25, 0.20, 0.14, 0.10, 0.08, 0.06, 0.05, 0.05, 0.04, 0.04]
    bear_em = [0.26, 0.255, 0.25, 0.245, 0.24, 0.24, 0.235, 0.235, 0.23, 0.23]
    bear_cx = [0.24, 0.20, 0.16, 0.13, 0.11, 0.10, 0.09, 0.09, 0.085, 0.085]

    bull_gr = [0.48, 0.38, 0.26, 0.18, 0.14, 0.11, 0.09, 0.08, 0.06, 0.05]
    bull_em = [0.30, 0.315, 0.32, 0.32, 0.32, 0.315, 0.31, 0.305, 0.30, 0.30]
    bull_cx = [0.20, 0.16, 0.13, 0.11, 0.095, 0.09, 0.085, 0.08, 0.075, 0.075]

    dcf_bear = run_dcf(29.53, bear_gr, bear_em, bear_cx, 0.38, 0.14, 0.085, 0.03)
    dcf_base = run_dcf(29.53, base_gr, base_em, base_cx, 0.35, 0.14, 0.085, 0.03)
    dcf_bull = run_dcf(29.53, bull_gr, bull_em, bull_cx, 0.30, 0.14, 0.085, 0.03)

    sens = {}
    for w in [0.075, 0.080, 0.085, 0.090, 0.095]:
        sens[f"{w*100:.1f}%"] = {}
        for g in [0.025, 0.030, 0.035]:
            sens[f"{w*100:.1f}%"][f"{g*100:.1f}%"] = run_dcf(29.53, base_gr, base_em, base_cx, 0.35, 0.14, w, g)["per_share"]

    # 三分部 SOTP（2027E 归母净利一致预期 10.45 亿元拆解）
    # 1. 半导体石英材料与器件: 4.5亿 * 30x = 135.0亿
    # 2. 航空航天石英纤维与复材: 2.5亿 * 26x = 65.0亿（锚定光威复材 26.3x）
    # 3. AI高频高速低介电石英电子布: 3.45亿 * 35x = 120.75亿（折价锚定宏和科技）
    # 4. 净现金: +10.09 亿 -> 合计 330.84 亿 (62.93 元/股)
    sotp = {
        "bear": {"semi_quartz": 3.6 * 24, "aero_fiber": 2.0 * 22, "ai_cloth": 2.2 * 26, "net_cash": NET_CASH_YI},
        "base": {"semi_quartz": 4.5 * 30, "aero_fiber": 2.5 * 26, "ai_cloth": 3.45 * 35, "net_cash": NET_CASH_YI},
        "bull": {"semi_quartz": 5.2 * 35, "aero_fiber": 3.0 * 30, "ai_cloth": 5.0 * 40, "net_cash": NET_CASH_YI},
    }
    for k, v in sotp.items():
        tot = sum(v.values())
        v["total_yi"] = round(tot, 2)
        v["per_share"] = round(tot / SHARES_YI, 2)

    # 2031E 终局与 5 年年化 IRR 反推
    endgame = []
    for label, rev31, nm31, pe_exit in [
        ("保守终局（AI电子布竞争加剧/军工节奏波动）", 62.0, 0.22, 20.0),
        ("中性终局（半导体石英壁垒+AI石英布稳健放量）", 85.0, 0.25, 25.0),
        ("乐观终局（AI高频高速石英布爆发+全球设备商扩容）", 115.0, 0.27, 28.0),
    ]:
        np31 = rev31 * nm31
        mv31 = np31 * pe_exit
        px31 = mv31 / SHARES_YI
        mult = mv31 / MCAP_YI
        irr = (mult ** (1 / 5.0) - 1.0) * 100.0
        buy12 = px31 / (1.12 ** 5)
        buy15 = px31 / (1.15 ** 5)
        endgame.append({
            "scenario": label,
            "rev_2031": rev31,
            "np_2031": round(np31, 2),
            "pe_exit": pe_exit,
            "mv_2031": round(mv31, 1),
            "px_2031": round(px31, 2),
            "mult_5y": round(mult, 2),
            "irr_5y_pct": round(irr, 1),
            "buy_max_12": round(buy12, 2),
            "buy_max_15": round(buy15, 2),
        })

    res = {
        "as_of": "2026-12-25",
        "price": PRICE,
        "shares_yi": SHARES_YI,
        "mcap_yi": MCAP_YI,
        "ma20": round(MA20, 2),
        "ma60": round(MA60, 2),
        "high_60": HIGH_60,
        "dd_from_60h_pct": round(DD_FROM_60H, 1),
        "vol_ma5_wan": round(VOL_MA5_WAN, 2),
        "net_cash_yi": round(NET_CASH_YI, 2),
        "dcf": {"bear": dcf_bear, "base": dcf_base, "bull": dcf_bull},
        "dcf_sensitivity": sens,
        "sotp": sotp,
        "endgame_2031": endgame,
    }
    with open(OUT_JSON, "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=2)
    print(json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
