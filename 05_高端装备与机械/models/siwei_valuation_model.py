#!/usr/bin/env python3
"""
思维列控（603508.SH）定量客观估值模型（2026-12-25 基准）
包含：
  1. 10年三阶段 FCFF DCF 模型（主业经营口径 + 严口径净现金桥接）
  2. 2027E 扣非分部加总 SOTP 模型（LKJ列控 + 蓝信高铁监测 + 机务安防 + 净现金）
  3. 去概念化纯维保/低增长底盘测算
  4. 2031E（T+5）终局市值、5年纯资本利得 IRR & 含分红全回报 IRR，以及 12% / 15% 买价上限
"""
from __future__ import annotations
import json
from pathlib import Path

OUT_JSON = Path("/Users/xing/Projects/行业与个股研究/05_高端装备与机械/models/siwei_valuation_results.json")
OUT_JSON.parent.mkdir(parents=True, exist_ok=True)

# 2026-12-25 Wind 实测基础数据
PRICE = 21.63
SHARES_YI = 3.81274377  # 381,274,377 股（全流通，无转债、无限售股）
MCAP_YI = PRICE * SHARES_YI  # 82.4696 亿元

# 2026Q3 资产负债表桥接（Wind 实测，单位：亿元）
CASH_YI = 9.4306
TRADING_FIN_YI = 4.3046
DEBT_YI = 0.0  # 短期借款、长期借款、一年内到期非流动负债、应付债券均为 0
MINORITY_EQ_YI = 43.585 - 42.069  # 1.516 亿元（极小）
NET_CASH_YI = CASH_YI + TRADING_FIN_YI - DEBT_YI  # 13.7352 亿元（占总市值 16.65%）
GOODWILL_YI = 13.9148  # 商誉（主要源自收购蓝信科技），占归母净资产 42.07 亿的 33.1%

# 基准经营起点（买方审慎口径：9M26 营收 9.79 亿/+2.7%、扣非 3.97 亿/+0.7%，不盲信单家卖方 2026E 6.65 亿高预期）
REV_2026E = 15.80
DEDUCTED_NP_2026E = 5.75


def run_dcf(
    rev_2026: float,
    growth_rates: list[float],
    ebit_margins: list[float],
    capex_pcts: list[float],
    nwc_pct_rev_chg: float,
    tax_rate: float,
    wacc: float,
    g: float,
) -> dict:
    """10-year FCFF DCF (2027E-2036E)."""
    rev = rev_2026
    pv_fcff = 0.0
    rows = []
    for t, (gr, em, cx_p) in enumerate(zip(growth_rates, ebit_margins, capex_pcts), start=1):
        prev_rev = rev
        rev = prev_rev * (1.0 + gr)
        ebit = rev * em
        nopat = ebit * (1.0 - tax_rate)
        da = rev * 0.032  # 历年折旧摊销约 0.5 亿，占营收 ~3.2%
        capex = rev * cx_p
        dnwc = (rev - prev_rev) * nwc_pct_rev_chg  # 应收+存货占营收变动比重较高（铁路客户结算特性）
        fcff = nopat + da - capex - dnwc
        pv = fcff / ((1.0 + wacc) ** t)
        pv_fcff += pv
        rows.append({"year": 2026 + t, "rev": round(rev, 2), "nopat": round(nopat, 2), "fcff": round(fcff, 2)})

    tv = rows[-1]["fcff"] * (1.0 + g) / (wacc - g)
    pv_tv = tv / ((1.0 + wacc) ** len(growth_rates))
    ev = pv_fcff + pv_tv
    # 扣减极小少数股东权益，加回严口径净现金
    eq_val = ev + NET_CASH_YI - MINORITY_EQ_YI
    return {
        "ev_yi": round(ev, 2),
        "eq_val_yi": round(eq_val, 2),
        "per_share": round(eq_val / SHARES_YI, 2),
        "upside_pct": round((eq_val / MCAP_YI - 1.0) * 100.0, 2),
        "rev_2031": rows[4]["rev"],
        "fcff_2027": rows[0]["fcff"],
        "fcff_2031": rows[4]["fcff"],
        "fcff_2036": rows[-1]["fcff"],
    }


def main():
    # 三情景 10 年 DCF（2027E-2036E）
    # Base: LKJ-15S 换代+蓝信高铁监测稳健推进，27-31E 营收增速 9%, 8%, 7%, 6%, 5%；32-36E 逐步回落至 3%
    base_gr = [0.09, 0.08, 0.07, 0.06, 0.05, 0.04, 0.035, 0.03, 0.03, 0.025]
    base_em = [0.42, 0.42, 0.415, 0.41, 0.405, 0.40, 0.395, 0.39, 0.385, 0.38]
    base_cx = [0.025] * 10

    # Bear: 铁路招标持续延后、LKJ-15S 换代不及预期，毛利率小幅承压
    bear_gr = [0.02, 0.02, 0.01, 0.01, 0.00, 0.00, 0.00, 0.00, 0.00, 0.00]
    bear_em = [0.38, 0.37, 0.365, 0.36, 0.355, 0.35, 0.35, 0.345, 0.345, 0.34]
    bear_cx = [0.025] * 10

    # Bull: 2027-2029 LKJ-15S+5G-R+高铁高级修监测集中放量
    bull_gr = [0.14, 0.13, 0.11, 0.09, 0.07, 0.05, 0.04, 0.04, 0.03, 0.03]
    bull_em = [0.43, 0.435, 0.44, 0.435, 0.43, 0.425, 0.42, 0.415, 0.41, 0.405]
    bull_cx = [0.025] * 10

    dcf_bear = run_dcf(REV_2026E, bear_gr, bear_em, bear_cx, 0.30, 0.14, 0.085, 0.015)
    dcf_base = run_dcf(REV_2026E, base_gr, base_em, base_cx, 0.25, 0.14, 0.085, 0.020)
    dcf_bull = run_dcf(REV_2026E, bull_gr, bull_em, bull_cx, 0.22, 0.14, 0.085, 0.025)

    # DCF 敏感性矩阵 (WACC x g)
    waccs = [0.075, 0.080, 0.085, 0.090, 0.095]
    gs = [0.015, 0.020, 0.025]
    sensitivity = {}
    for w in waccs:
        row = {}
        for g in gs:
            res = run_dcf(REV_2026E, base_gr, base_em, base_cx, 0.25, 0.14, w, g)
            row[f"{g*100:.1f}%"] = res["per_share"]
        sensitivity[f"{w*100:.1f}%"] = row

    # 2027E 分部加总 SOTP（买方校准 2027E 扣非净利 6.30 亿元，低于单家卖方 7.43 亿元）
    # 拆分：LKJ 系统 ~2.25 亿（12x）+ 蓝信高铁监测 ~2.35 亿（15x）+ 机务安防 ~1.70 亿（13x）+ 严口径净现金 13.74 亿（扣少数股东权益 1.52 亿）
    sotp_base_op = 2.25 * 12.0 + 2.35 * 15.0 + 1.70 * 13.0  # 27.0 + 35.25 + 22.1 = 84.35 亿
    sotp_base_eq = sotp_base_op + (NET_CASH_YI - MINORITY_EQ_YI)  # 96.57 亿
    sotp_bear_eq = (2.00 * 10.0 + 2.00 * 12.0 + 1.50 * 10.0) + (NET_CASH_YI - MINORITY_EQ_YI)  # 59.0 + 12.22 = 71.22 亿
    sotp_bull_eq = (2.50 * 14.0 + 2.75 * 18.0 + 1.95 * 15.0) + (NET_CASH_YI - MINORITY_EQ_YI)  # 113.75 + 12.22 = 125.97 亿

    # 去概念化纯维保/零增长底盘测算（剔除 LKJ-15S 大规模换代与 5G-R 弹性，仅按存量稳态 5.2 亿扣非净利 × 11x PE + 净现金）
    deconcept_floor_eq = 5.20 * 11.0 + (NET_CASH_YI - MINORITY_EQ_YI)  # 57.2 + 12.22 = 69.42 亿
    deconcept_floor_ps = deconcept_floor_eq / SHARES_YI
    implied_growth_option_yi = MCAP_YI - deconcept_floor_eq

    # T+5 (2031E) 终局市值与 5 年年化 IRR（同时计算纯股价 IRR 与 含分红全回报 IRR，假设常态 65% 分红率）
    # 5年累计每股分红近似：按 2027-2031E 平均扣非净利 × 65% 分红率 × 5年 / 总股本
    t5_cases = [
        {"name": "保守终局", "rev_2031": 16.8, "np_2031": 5.80, "exit_pe": 12.0, "avg_np_5y": 5.65, "payout": 0.65},
        {"name": "中性终局", "rev_2031": 22.1, "np_2031": 7.95, "exit_pe": 15.0, "avg_np_5y": 6.85, "payout": 0.65},
        {"name": "乐观终局", "rev_2031": 26.4, "np_2031": 9.80, "exit_pe": 18.0, "avg_np_5y": 7.90, "payout": 0.65},
    ]
    t5_results = []
    for c in t5_cases:
        term_mcap = c["np_2031"] * c["exit_pe"]
        term_ps = term_mcap / SHARES_YI
        cum_div_ps = (c["avg_np_5y"] * c["payout"] * 5.0) / SHARES_YI
        # 纯资本利得 IRR
        irr_price = (term_ps / PRICE) ** (1.0 / 5.0) - 1.0
        # 含分红全回报 IRR（保守不计分红再投资复利，直接将5年累计现金分红加至终局价值）
        total_val_ps = term_ps + cum_div_ps
        irr_total = (total_val_ps / PRICE) ** (1.0 / 5.0) - 1.0
        # 要求 12% / 15% 含分红全回报对应的今日安全买价上限
        buy_12_total = total_val_ps / (1.12 ** 5)
        buy_15_total = total_val_ps / (1.15 ** 5)
        # 要求 12% / 15% 纯股价回报对应的今日安全买价上限
        buy_12_price = term_ps / (1.12 ** 5)
        buy_15_price = term_ps / (1.15 ** 5)
        t5_results.append({
            **c,
            "term_mcap_yi": round(term_mcap, 2),
            "term_ps": round(term_ps, 2),
            "cum_div_5y_ps": round(cum_div_ps, 2),
            "total_val_ps": round(total_val_ps, 2),
            "irr_price_pct": round(irr_price * 100.0, 2),
            "irr_total_pct": round(irr_total * 100.0, 2),
            "buy_12_price": round(buy_12_price, 2),
            "buy_15_price": round(buy_15_price, 2),
            "buy_12_total": round(buy_12_total, 2),
            "buy_15_total": round(buy_15_total, 2),
        })

    out = {
        "as_of": "2026-12-25",
        "code": "603508.SH",
        "name": "思维列控",
        "price": PRICE,
        "shares_yi": round(SHARES_YI, 4),
        "mcap_yi": round(MCAP_YI, 2),
        "net_cash_yi": round(NET_CASH_YI, 2),
        "net_cash_pct_mcap": round(NET_CASH_YI / MCAP_YI * 100.0, 2),
        "goodwill_yi": GOODWILL_YI,
        "dcf": {"bear": dcf_bear, "base": dcf_base, "bull": dcf_bull, "sensitivity": sensitivity},
        "sotp_2027e": {
            "bear_eq_yi": round(sotp_bear_eq, 2),
            "bear_ps": round(sotp_bear_eq / SHARES_YI, 2),
            "base_eq_yi": round(sotp_base_eq, 2),
            "base_ps": round(sotp_base_eq / SHARES_YI, 2),
            "base_upside_pct": round((sotp_base_eq / MCAP_YI - 1.0) * 100.0, 2),
            "bull_eq_yi": round(sotp_bull_eq, 2),
            "bull_ps": round(sotp_bull_eq / SHARES_YI, 2),
        },
        "deconcept_floor": {
            "floor_eq_yi": round(deconcept_floor_eq, 2),
            "floor_ps": round(deconcept_floor_ps, 2),
            "implied_option_yi": round(implied_growth_option_yi, 2),
            "implied_option_pct_mcap": round(implied_growth_option_yi / MCAP_YI * 100.0, 2),
        },
        "t5_2031e": t5_results,
    }
    OUT_JSON.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
