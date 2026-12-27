#!/usr/bin/env python3
"""
潍柴动力（000338.SZ / 2338.HK）定量客观估值模型（2026-12-25 基准）
包含：
  1. A/H 双市场现价与隐含折溢价校验
  2. 去概念化纯传统底盘减法题（剥离 AIDC 柴发高成长溢价与 SOFC 期权）
  3. 2027E 归母扣非分部加总 SOTP 模型（反卖方线性外推：采用买方去周期校准口径，且对 AIDC 分部实施估值封顶）
  4. 10年归母自由现金流折现（FCFE / 归母口径 DCF）三情景与敏感性矩阵
  5. 2031E（T+5）终局市值、5年纯资本利得 IRR & 含分红全回报 IRR，以及 12% / 15% 安全买价上限（A/H 双锚）
"""
from __future__ import annotations
import json
from pathlib import Path

OUT_JSON = Path("/Users/xing/Projects/行业与个股研究/05_高端装备与机械/models/weichai_valuation_results.json")
OUT_JSON.parent.mkdir(parents=True, exist_ok=True)

# 2026-12-25 / 12-24 Wind 实测基础数据
PRICE_A = 18.64       # 000338.SZ (CNY)
PRICE_H = 21.20       # 2338.HK (HKD)
HKD_CNY = 0.8556      # 基准汇率（与 canonical_registry.yaml 保持一致）
PRICE_H_CNY = PRICE_H * HKD_CNY  # 18.1387 CNY
AH_PREMIUM_PCT = (PRICE_A / PRICE_H_CNY - 1.0) * 100.0

SHARES_TOTAL_YI = 86.40220621   # 8,640,220,621 股（A股 66.9718 亿 + H股 19.4304 亿）
SHARES_A_YI = 66.97180621
SHARES_H_YI = 19.43040000
MCAP_A_EQ_YI = PRICE_A * SHARES_TOTAL_YI  # 按 A 股口径总市值 1,610.54 亿元（Wind 综合 A+H 实时总市值 1,600.74 亿元）
MCAP_WIND_YI = 1600.74

# 2026Q3 合并资产负债表核心科目（Wind 实测，单位：亿元）
CASH_YI = 716.8019
TRADING_FIN_YI = 157.0371
BROAD_CASH_YI = CASH_YI + TRADING_FIN_YI  # 873.84 亿（合并口径）
DEBT_YI = 52.7452 + 106.6048 + 80.5799 + 100.9883  # 短借+一年内到期+长借+应付债券 = 340.92 亿
NET_CASH_CONSOL_YI = BROAD_CASH_YI - DEBT_YI       # +532.92 亿（合并口径）
GOODWILL_YI = 240.5199  # 主要源自收购德国凯傲（KION）
MINORITY_EQ_YI = 397.7941
PARENT_EQ_YI = 940.1190
PARENT_EQ_RATIO = PARENT_EQ_YI / (PARENT_EQ_YI + MINORITY_EQ_YI)  # 70.27%


def run_parent_dcf(
    base_np_2026: float,
    np_growth: list[float],
    fcf_conv: float,
    ke: float,
    g: float,
    excess_cash_parent_yi: float,
) -> dict:
    """
    10-year Parent Equity Cash Flow DCF (2027E-2036E).
    Why Parent Equity DCF (FCFE proxy) instead of naive Consolidated EV?
    Because 潍柴动力 consolidates KION (46.5% stake), Shaanxi Heavy Duty Truck (51%), and Fast Gear (51%),
    making minority interest 29.7% of equity and ~21% of net profit. Modeling Parent Deducted Net Profit * FCF Conversion
    strictly avoids overstating parent claim on subsidiary cash flows and debt!
    """
    np_cur = base_np_2026
    pv_sum = 0.0
    rows = []
    for t, gr in enumerate(np_growth, start=1):
        np_cur = np_cur * (1.0 + gr)
        fcfe = np_cur * fcf_conv
        pv = fcfe / ((1.0 + ke) ** t)
        pv_sum += pv
        rows.append({"year": 2026 + t, "np": round(np_cur, 2), "fcfe": round(fcfe, 2)})
    tv = rows[-1]["fcfe"] * (1.0 + g) / (ke - g)
    pv_tv = tv / ((1.0 + ke) ** len(np_growth))
    # 经营股权价值 + 审慎折算的母公司超额净现金（仅取归母比例的 40% 作为可自由分配超额现金，防营运资金占用高估）
    eq_val = pv_sum + pv_tv + excess_cash_parent_yi
    ps_a = eq_val / SHARES_TOTAL_YI
    ps_h = ps_a / HKD_CNY
    return {
        "op_eq_yi": round(pv_sum + pv_tv, 2),
        "eq_val_yi": round(eq_val, 2),
        "per_share_a": round(ps_a, 2),
        "per_share_h": round(ps_h, 2),
        "upside_a_pct": round((ps_a / PRICE_A - 1.0) * 100.0, 2),
        "np_2027": rows[0]["np"],
        "np_2031": rows[4]["np"],
        "np_2036": rows[-1]["np"],
    }


def main():
    # 买方校准 2026E 归母扣非净利润起点：125 亿元（9M26 扣非 93.39 亿/+17.1%，全年约 124–126 亿；归母净利含非经约 140–145 亿）
    BASE_DEDUCTED_NP_2026E = 125.0
    # 审慎母公司超额净现金：合并净现金 532.9 亿 × 归母占比 70.3% × 超额可用系数 40% ≈ 150 亿元
    EXCESS_CASH_PARENT_YI = 150.0

    # 1. 去概念化纯传统底盘减法题（2026E-2027E 稳态去周期口径）
    # 传统重卡/非道路动力总成 + 陕重汽/法士特 + 凯傲 KION 归母 + 雷沃农机（剔除 AIDC 大缸径数据中心增量利润 ~16 亿）
    trad_np_steady = 110.0  # 稳态去周期归母扣非净利（参考 FY24 无 AIDC 爆发时即达 105.3 亿）
    trad_pe_low, trad_pe_mid, trad_pe_high = 11.0, 12.0, 12.5
    trad_floor_low = trad_np_steady * trad_pe_low    # 1,210 亿
    trad_floor_mid = trad_np_steady * trad_pe_mid    # 1,320 亿
    trad_floor_high = trad_np_steady * trad_pe_high  # 1,375 亿
    implied_ai_option_mid = MCAP_WIND_YI - trad_floor_mid  # ~280.7 亿

    # 2. 2027E 归母扣非分部加总 SOTP（反卖方线性外推：卖方一致预期 2027E 归母 190 亿，买方去周期校准为 152 亿扣非）
    # 分部拆分（2027E 买方基准归母扣非 152 亿）：
    #   (a) 传统重卡/非道路动力总成 + 整车（陕重汽/法士特等）：92 亿 × 11.5x PE = 1,058 亿
    #   (b) 德国凯傲 KION（46.5% 持股，智慧物流修复）：24 亿 × 12.0x PE = 288 亿
    #   (c) 雷沃农业装备及其他零部件：10 亿 × 11.0x PE = 110 亿
    #   (d) AIDC 大缸径柴发/电力能源分部：26 亿 × 18.0x PE（对 AI 算力 CapEx 敞口执行统一估值封顶 ≤18x-20x，绝不给 35x！）= 468 亿
    #   (e) SOFC 固态氧化物燃料电池等前瞻期权：基准保守计 0 亿（仅乐观情景计 80 亿 rNPV）
    sotp_base_eq = 92.0 * 11.5 + 24.0 * 12.0 + 10.0 * 11.0 + 26.0 * 18.0  # 1,058 + 288 + 110 + 468 = 1,924 亿
    sotp_bear_eq = 78.0 * 10.0 + 18.0 * 10.0 + 8.0 * 9.0 + 16.0 * 14.0    # 780 + 180 + 72 + 224 = 1,256 亿
    sotp_bull_eq = 102.0 * 12.5 + 30.0 * 14.0 + 12.0 * 12.0 + 36.0 * 20.0 + 80.0  # 1,275 + 420 + 144 + 720 + 80 = 2,639 亿

    # 3. 10年归母自由现金流折现（FCFE DCF）
    # Base: 27-31E 归母扣非增速 16%, 11%, 7%, 5%, 4%（2031E 约 188 亿）；32-36E 3%→2%；现金转化率 95%（折旧远高于 CapEx）
    base_gr = [0.16, 0.11, 0.07, 0.05, 0.04, 0.03, 0.03, 0.025, 0.02, 0.02]
    bear_gr = [0.02, -0.05, 0.03, 0.04, 0.02, 0.02, 0.015, 0.015, 0.01, 0.01]
    bull_gr = [0.24, 0.16, 0.12, 0.08, 0.06, 0.04, 0.04, 0.03, 0.03, 0.025]

    dcf_bear = run_parent_dcf(BASE_DEDUCTED_NP_2026E, bear_gr, 0.85, 0.095, 0.015, 100.0)
    dcf_base = run_parent_dcf(BASE_DEDUCTED_NP_2026E, base_gr, 0.95, 0.095, 0.020, EXCESS_CASH_PARENT_YI)
    dcf_bull = run_parent_dcf(BASE_DEDUCTED_NP_2026E, bull_gr, 1.00, 0.090, 0.025, 180.0)

    # 敏感性矩阵 (Ke x g)
    kes = [0.085, 0.090, 0.095, 0.100, 0.105]
    gs = [0.015, 0.020, 0.025]
    sensitivity = {}
    for ke in kes:
        row = {}
        for g in gs:
            r = run_parent_dcf(BASE_DEDUCTED_NP_2026E, base_gr, 0.95, ke, g, EXCESS_CASH_PARENT_YI)
            row[f"{g*100:.1f}%"] = r["per_share_a"]
        sensitivity[f"{ke*100:.1f}%"] = row

    # 4. T+5 (2031E) 终局市值与 5 年年化 IRR（含 55% 稳定分红率全回报 IRR）
    t5_cases = [
        {"name": "保守终局", "rev_2031": 2700.0, "np_2031": 135.0, "exit_pe": 10.5, "avg_np_5y": 130.0, "payout": 0.55},
        {"name": "中性终局", "rev_2031": 3350.0, "np_2031": 190.0, "exit_pe": 13.0, "avg_np_5y": 165.0, "payout": 0.55},
        {"name": "乐观终局", "rev_2031": 3900.0, "np_2031": 245.0, "exit_pe": 15.5, "avg_np_5y": 200.0, "payout": 0.55},
    ]
    t5_results = []
    for c in t5_cases:
        term_mcap = c["np_2031"] * c["exit_pe"]
        term_ps_a = term_mcap / SHARES_TOTAL_YI
        cum_div_5y_ps = (c["avg_np_5y"] * c["payout"] * 5.0) / SHARES_TOTAL_YI
        total_val_ps_a = term_ps_a + cum_div_5y_ps
        irr_price_a = (term_ps_a / PRICE_A) ** (1.0 / 5.0) - 1.0
        irr_total_a = (total_val_ps_a / PRICE_A) ** (1.0 / 5.0) - 1.0
        irr_total_h = (total_val_ps_a / PRICE_H_CNY) ** (1.0 / 5.0) - 1.0
        buy_12_total_a = total_val_ps_a / (1.12 ** 5)
        buy_15_total_a = total_val_ps_a / (1.15 ** 5)
        buy_12_price_a = term_ps_a / (1.12 ** 5)
        buy_15_price_a = term_ps_a / (1.15 ** 5)
        t5_results.append({
            **c,
            "term_mcap_yi": round(term_mcap, 2),
            "term_ps_a": round(term_ps_a, 2),
            "term_ps_h": round(term_ps_a / HKD_CNY, 2),
            "cum_div_5y_ps": round(cum_div_5y_ps, 2),
            "total_val_ps_a": round(total_val_ps_a, 2),
            "irr_price_a_pct": round(irr_price_a * 100.0, 2),
            "irr_total_a_pct": round(irr_total_a * 100.0, 2),
            "irr_total_h_pct": round(irr_total_h * 100.0, 2),
            "buy_12_price_a": round(buy_12_price_a, 2),
            "buy_15_price_a": round(buy_15_price_a, 2),
            "buy_12_total_a": round(buy_12_total_a, 2),
            "buy_15_total_a": round(buy_15_total_a, 2),
            "buy_12_total_h": round(buy_12_total_a / HKD_CNY, 2),
            "buy_15_total_h": round(buy_15_total_a / HKD_CNY, 2),
        })

    out = {
        "as_of": "2026-12-25",
        "code_a": "000338.SZ",
        "code_h": "2338.HK",
        "name": "潍柴动力",
        "price_a": PRICE_A,
        "price_h": PRICE_H,
        "price_h_cny": round(PRICE_H_CNY, 2),
        "ah_premium_pct": round(AH_PREMIUM_PCT, 2),
        "shares_total_yi": round(SHARES_TOTAL_YI, 4),
        "mcap_wind_yi": MCAP_WIND_YI,
        "net_cash_consol_yi": round(NET_CASH_CONSOL_YI, 2),
        "goodwill_yi": GOODWILL_YI,
        "minority_eq_yi": MINORITY_EQ_YI,
        "parent_eq_ratio_pct": round(PARENT_EQ_RATIO * 100.0, 2),
        "deconcept_floor": {
            "trad_np_steady_yi": trad_np_steady,
            "floor_low_yi": round(trad_floor_low, 2),
            "floor_mid_yi": round(trad_floor_mid, 2),
            "floor_high_yi": round(trad_floor_high, 2),
            "floor_mid_ps_a": round(trad_floor_mid / SHARES_TOTAL_YI, 2),
            "implied_ai_option_yi": round(implied_ai_option_mid, 2),
            "implied_ai_option_pct_mcap": round(implied_ai_option_mid / MCAP_WIND_YI * 100.0, 2),
        },
        "sotp_2027e": {
            "bear_eq_yi": round(sotp_bear_eq, 2),
            "bear_ps_a": round(sotp_bear_eq / SHARES_TOTAL_YI, 2),
            "base_eq_yi": round(sotp_base_eq, 2),
            "base_ps_a": round(sotp_base_eq / SHARES_TOTAL_YI, 2),
            "base_ps_h": round((sotp_base_eq / SHARES_TOTAL_YI) / HKD_CNY, 2),
            "base_upside_a_pct": round(((sotp_base_eq / SHARES_TOTAL_YI) / PRICE_A - 1.0) * 100.0, 2),
            "bull_eq_yi": round(sotp_bull_eq, 2),
            "bull_ps_a": round(sotp_bull_eq / SHARES_TOTAL_YI, 2),
        },
        "dcf_parent": {"bear": dcf_bear, "base": dcf_base, "bull": dcf_bull, "sensitivity": sensitivity},
        "t5_2031e": t5_results,
    }
    OUT_JSON.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
