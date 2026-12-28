#!/usr/bin/env python3
"""
时代电气 (688187.SH / 3898.HK) 可复现买方定量估值模型 (v1.0)
- 数据基准日: 2026-12-28 盘中 (A股 52.70元, H股 32.76港元; 2026-12-25 收盘 A 51.21元 / H 31.60港元)
- 汇率 (Wind 2026-12-28 09:15): HKDCNY = 0.8551, USDCNY = 6.7017, EURCNY = 7.1628
- 总股本 (2026Q3 末回购注销后): 13.30703412 亿股 (A股 8.68907512 亿 + H股 4.61795900 亿)
- 口径纪律: 所有每股价值均以全公司总股本 13.3070 亿股摊薄计算; 严格区分真实 A+H 合计市值 (587.27亿) 与全A同价总市值 (701.28亿)
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import List

OUT_PATH = Path(__file__).parent / "shidai_valuation_results.json"

# --- 1. 市场快照与基础股本 (Wind API实测) ---
SHARES_TOTAL = 13.30703412          # 亿股 (2026Q3末)
SHARES_A = 8.68907512               # 亿股
SHARES_H = SHARES_TOTAL - SHARES_A  # 4.61795900 亿股

HKDCNY = 0.8551
USDCNY = 6.7017
EURCNY = 7.1628

PRICE_A = 52.70                     # 2026-12-28 11:30 CNY
PRICE_H_HKD = 32.76                 # 2026-12-28 11:46 HKD
PRICE_H_CNY = PRICE_H_HKD * HKDCNY  # 28.0131 CNY

PRICE_A_CLOSE_1225 = 51.21
PRICE_H_HKD_CLOSE_1225 = 31.60

MCAP_A_PART = SHARES_A * PRICE_A
MCAP_H_PART = SHARES_H * PRICE_H_CNY
MCAP_COMBINED_AH = MCAP_A_PART + MCAP_H_PART          # 真实 A+H 合计总市值 587.27 亿
MCAP_ALL_A_EQUIV = SHARES_TOTAL * PRICE_A             # 全A同价总市值 701.28 亿
MCAP_ALL_H_EQUIV = SHARES_TOTAL * PRICE_H_CNY         # 全H同价总市值 372.77 亿
AH_PREMIUM = PRICE_A / PRICE_H_CNY - 1.0
H_DISCOUNT = 1.0 - PRICE_H_CNY / PRICE_A

# 资产负债表与净现金 (亿元, Wind API实测)
CASH_9M26 = 31.3265
TRADING_FIN_9M26 = 1.0051
LIQUID_CASH_9M26 = CASH_9M26 + TRADING_FIN_9M26       # 32.3316 亿

DEBT_ST_9M26 = 1.2543
DEBT_LT_9M26 = 0.317762
DEBT_1Y_NONCUR_9M26 = 9.0549
LEASE_9M26 = 2.6726
TOTAL_DEBT_9M26 = DEBT_ST_9M26 + DEBT_LT_9M26 + DEBT_1Y_NONCUR_9M26 + LEASE_9M26  # 13.2996 亿
STRICT_NET_CASH = LIQUID_CASH_9M26 - TOTAL_DEBT_9M26  # +19.0320 亿 (基准保守口径, 不含大额存单待PDF实锤)

# 1H26 备查口径 (含一年内到期非流动资产 30.1931 + 其他非流动资产 98.6354, 具体存单占比 UNVERIFIABLE)
CD_PROXY_1H26_MEMO = 80.0   # 仅作敏感性备查: 假设128.83亿非流/一年内资产中约62%为银行大额存单
MINORITY_BOOK_9M26 = 35.0891
PARENT_EQUITY_9M26 = 428.8992
SEMI_STAKE = 0.7786         # 中车时代半导体持股比例 (公开公告)

# TTM 盈利核对 (亿元)
REV_TTM = 287.0270 + (208.1787 - 208.1787 / 1.105564)
NP_TTM = 40.9654 + (28.0515 - 28.0515 / 1.031115)
NONGAAP_TTM = 38.9996 + (27.2107 - 27.2107 / 1.0411)


def solve_irr(cashflows: List[float]) -> float:
    """二分法求解年化内部收益率 (IRR), cashflows[0] < 0."""
    lo, hi = -0.60, 1.50
    for _ in range(120):
        mid = (lo + hi) / 2.0
        npv = sum(cf / ((1.0 + mid) ** t) for t, cf in enumerate(cashflows))
        if npv > 0:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2.0


def pv_of_future_flows(flows_t1_to_t5: List[float], rate: float) -> float:
    return sum(cf / ((1.0 + rate) ** t) for t, cf in enumerate(flows_t1_to_t5, start=1))


# --- 2. 去概念化纯轨交底盘减法题 ---
# FY25 总扣非 39.00亿; 扣除半导体(9.26*0.7786=7.21亿)与其余新兴业务保守估算净利润(1.80亿) -> 稳态轨交约 30.0~31.0亿
RAIL_STEADY_NP = 31.0
decon_results = {}
for label, pe in [("conservative_9.0x_H_anchor", 9.0), ("base_12.5x_A_anchor", 12.5), ("peer_13.5x", 13.5)]:
    rail_val = RAIL_STEADY_NP * pe
    floor_val = rail_val + STRICT_NET_CASH
    decon_results[label] = {
        "rail_steady_np": RAIL_STEADY_NP,
        "pe_multiple": pe,
        "floor_total_bn": round(floor_val, 2),
        "floor_per_share_cny": round(floor_val / SHARES_TOTAL, 2),
        "floor_per_share_hkd": round(floor_val / SHARES_TOTAL / HKDCNY, 2),
        "implied_emerging_at_all_A_bn": round(MCAP_ALL_A_EQUIV - floor_val, 2),
        "implied_emerging_at_combined_AH_bn": round(MCAP_COMBINED_AH - floor_val, 2),
        "implied_emerging_at_all_H_bn": round(MCAP_ALL_H_EQUIV - floor_val, 2),
    }

# --- 3. 2027E "一业一法" SOTP (严守中车时代半导体 77.86% 归母权益) ---
sotp_specs = {
    "bear": {
        "rail_np": 30.5, "rail_pe": 11.0,
        "semi_total_np": 9.5, "semi_pe": 14.0,
        "nev_rev": 36.0, "nev_ps": 0.7,
        "ocean_rev": 11.0, "ocean_ps": 1.8,
        "ind_ren_rev": 15.0, "ind_ren_ps": 0.6,
    },
    "base": {
        "rail_np": 34.0, "rail_pe": 13.0,
        "semi_total_np": 11.5, "semi_pe": 18.0,  # 对标 ON 16.5x / STM 16.9x / IFX 19.3x / 扬杰 13.9x
        "nev_rev": 42.0, "nev_ps": 1.0,
        "ocean_rev": 14.0, "ocean_ps": 2.5,
        "ind_ren_rev": 19.0, "ind_ren_ps": 0.8,
    },
    "bull": {
        "rail_np": 36.5, "rail_pe": 14.5,
        "semi_total_np": 14.0, "semi_pe": 22.0,
        "nev_rev": 48.0, "nev_ps": 1.3,
        "ocean_rev": 17.0, "ocean_ps": 3.0,
        "ind_ren_rev": 24.0, "ind_ren_ps": 1.0,
    },
}

sotp_results = {}
for sc, p in sotp_specs.items():
    rail_v = p["rail_np"] * p["rail_pe"]
    semi_attrib_np = p["semi_total_np"] * SEMI_STAKE
    semi_v = semi_attrib_np * p["semi_pe"]
    semi_minority_v = p["semi_total_np"] * (1.0 - SEMI_STAKE) * p["semi_pe"]
    nev_v = p["nev_rev"] * p["nev_ps"]
    ocean_v = p["ocean_rev"] * p["ocean_ps"]
    ind_ren_v = p["ind_ren_rev"] * p["ind_ren_ps"]
    total_v = rail_v + semi_v + nev_v + ocean_v + ind_ren_v + STRICT_NET_CASH
    ps_cny = total_v / SHARES_TOTAL
    sotp_results[sc] = {
        "rail_val_bn": round(rail_v, 2),
        "semi_attrib_np_27e_bn": round(semi_attrib_np, 2),
        "semi_attrib_val_bn": round(semi_v, 2),
        "semi_minority_val_bn": round(semi_minority_v, 2),
        "nev_val_bn": round(nev_v, 2),
        "ocean_val_bn": round(ocean_v, 2),
        "ind_ren_val_bn": round(ind_ren_v, 2),
        "strict_net_cash_bn": round(STRICT_NET_CASH, 2),
        "total_val_bn": round(total_v, 2),
        "per_share_cny": round(ps_cny, 2),
        "per_share_hkd": round(ps_cny / HKDCNY, 2),
        "upside_vs_A_pct": round((ps_cny / PRICE_A - 1.0) * 100.0, 2),
        "upside_vs_H_pct": round((ps_cny / PRICE_H_CNY - 1.0) * 100.0, 2),
        "memo_with_80bn_cd_per_share_cny": round((total_v + CD_PROXY_1H26_MEMO) / SHARES_TOTAL, 2),
        "memo_with_80bn_cd_per_share_hkd": round((total_v + CD_PROXY_1H26_MEMO) / SHARES_TOTAL / HKDCNY, 2),
    }

# --- 4. 10年期合并 FCFF DCF (2026E-2035E, 显式扣除少数股东市价) ---
# 2025 基准: Rev 287.03, EBIT 46.86, D&A 15.54, CapEx 40.10 (株洲8寸增资 52.93->69.77 令 26-27E CapEx 维持高位, 28E 后回落)
def run_fcff_dcf(rev_growth: List[float], ebit_margins: List[float], capex_pct: List[float],
                 da_pct: List[float], nwc_pct_of_drev: float, tax_rate: float,
                 wacc: float, term_g: float, minority_mv: float) -> dict:
    rev = 287.0270
    pv_fcff = 0.0
    schedule = []
    for t, (rg, em, cx, dp) in enumerate(zip(rev_growth, ebit_margins, capex_pct, da_pct), start=1):
        new_rev = rev * (1.0 + rg)
        drev = new_rev - rev
        ebit = new_rev * em
        nopat = ebit * (1.0 - tax_rate)
        da = new_rev * dp
        capex = new_rev * cx
        dnwc = drev * nwc_pct_of_drev
        fcff = nopat + da - capex - dnwc
        pv = fcff / ((1.0 + wacc) ** t)
        pv_fcff += pv
        schedule.append({"year": 2025 + t, "rev": round(new_rev, 1), "ebit": round(ebit, 1),
                         "da": round(da, 1), "capex": round(capex, 1), "fcff": round(fcff, 1), "pv": round(pv, 1)})
        rev = new_rev
    term_fcff = schedule[-1]["fcff"] * (1.0 + term_g)
    tv = term_fcff / (wacc - term_g)
    pv_tv = tv / ((1.0 + wacc) ** len(rev_growth))
    ev = pv_fcff + pv_tv
    eq_val = ev + STRICT_NET_CASH - minority_mv
    return {
        "pv_fcff_bn": round(pv_fcff, 2),
        "pv_tv_bn": round(pv_tv, 2),
        "ev_bn": round(ev, 2),
        "strict_net_cash_bn": round(STRICT_NET_CASH, 2),
        "minority_mv_deducted_bn": round(minority_mv, 2),
        "equity_val_bn": round(eq_val, 2),
        "per_share_cny": round(eq_val / SHARES_TOTAL, 2),
        "per_share_hkd": round(eq_val / SHARES_TOTAL / HKDCNY, 2),
        "upside_vs_A_pct": round((eq_val / SHARES_TOTAL / PRICE_A - 1.0) * 100.0, 2),
        "upside_vs_H_pct": round((eq_val / SHARES_TOTAL / PRICE_H_CNY - 1.0) * 100.0, 2),
        "schedule": schedule,
    }


base_rg = [0.09, 0.08, 0.075, 0.07, 0.065, 0.06, 0.055, 0.045, 0.04, 0.035]
base_em = [0.155, 0.158, 0.162, 0.165, 0.168, 0.168, 0.165, 0.162, 0.160, 0.158]
base_cx = [0.100, 0.095, 0.075, 0.065, 0.060, 0.055, 0.052, 0.050, 0.048, 0.045]
base_dp = [0.062, 0.064, 0.065, 0.064, 0.062, 0.058, 0.055, 0.052, 0.050, 0.048]
# 少数股东估值扣减: 严口径按 Base 中车时代半导体 22.14% 归属市价 45.84亿 (高于账面 35.09亿, 更审慎)
minority_mv_base = sotp_results["base"]["semi_minority_val_bn"]

dcf_base = run_fcff_dcf(base_rg, base_em, base_cx, base_dp, 0.22, 0.13, 0.085, 0.025, minority_mv_base)
dcf_bear = run_fcff_dcf(
    [0.06, 0.04, 0.035, 0.03, 0.03, 0.025, 0.025, 0.02, 0.02, 0.02],
    [0.145, 0.140, 0.138, 0.138, 0.135, 0.135, 0.132, 0.130, 0.130, 0.128],
    [0.105, 0.100, 0.080, 0.070, 0.065, 0.060, 0.055, 0.052, 0.050, 0.050],
    [0.064, 0.068, 0.070, 0.068, 0.065, 0.062, 0.058, 0.055, 0.052, 0.050],
    0.26, 0.14, 0.095, 0.020, max(sotp_results["bear"]["semi_minority_val_bn"], MINORITY_BOOK_9M26),
)
dcf_bull = run_fcff_dcf(
    [0.10, 0.11, 0.105, 0.095, 0.09, 0.08, 0.07, 0.06, 0.05, 0.04],
    [0.160, 0.168, 0.175, 0.180, 0.183, 0.183, 0.180, 0.176, 0.173, 0.170],
    [0.095, 0.085, 0.070, 0.060, 0.055, 0.052, 0.050, 0.048, 0.045, 0.042],
    [0.060, 0.061, 0.060, 0.058, 0.056, 0.054, 0.051, 0.049, 0.047, 0.045],
    0.18, 0.12, 0.080, 0.030, sotp_results["bull"]["semi_minority_val_bn"],
)

# 敏感性矩阵 (WACC x g)
wacc_grid = [0.075, 0.080, 0.085, 0.090, 0.095]
g_grid = [0.015, 0.020, 0.025, 0.030]
dcf_sensitivity = {}
for w in wacc_grid:
    row = {}
    for g in g_grid:
        res = run_fcff_dcf(base_rg, base_em, base_cx, base_dp, 0.22, 0.13, w, g, minority_mv_base)
        row[f"g={g*100:.1f}%"] = res["per_share_cny"]
    dcf_sensitivity[f"WACC={w*100:.1f}%"] = row

# --- 5. T+5 (2031E) 终局与 5 年年化复合回报率 (IRR) 终极标尺 ---
# 分红假设: 常态现金分红率 38% (对标 FY25 36.7%, 暂不含 20周年特别股息持续性假设)
PAYOUT = 0.38
HK_DIV_TAX = 0.20  # 港股通个人/内地公募通常按20%代扣红利税 (A股持股满1年免税)

t5_specs = {
    "conservative": {
        "rev_2031": 330.0,
        "np_2031": 40.0,  # 扣非口径与 TTM 40.1亿持平 (轨交平+新兴压价)
        "exit_pe": 11.0,
        "annual_np_path": [40.5, 40.2, 40.0, 40.0, 40.0],
    },
    "neutral": {
        "rev_2031": 425.0,
        "np_2031": 58.0,  # CAGR ~7.7% vs TTM 40.1亿
        "exit_pe": 15.0,
        "annual_np_path": [42.5, 46.0, 49.8, 53.8, 58.0],
    },
    "optimistic": {
        "rev_2031": 510.0,
        "np_2031": 74.0,  # CAGR ~13.0% vs TTM 40.1亿
        "exit_pe": 18.0,
        "annual_np_path": [44.5, 51.0, 58.0, 65.8, 74.0],
    },
}

t5_results = {}
for sc, p in t5_specs.items():
    term_mcap = p["np_2031"] * p["exit_pe"]
    term_ps_cny = term_mcap / SHARES_TOTAL
    divs_pretax = [np_y * PAYOUT / SHARES_TOTAL for np_y in p["annual_np_path"]]
    divs_h_net = [d * (1.0 - HK_DIV_TAX) for d in divs_pretax]
    cum_div_cny = sum(divs_pretax)

    # A股现金流 (含全额税前/满1年免税分红)
    cf_a_total = [-PRICE_A] + divs_pretax[:-1] + [divs_pretax[-1] + term_ps_cny]
    irr_a_ex_div = (term_ps_cny / PRICE_A) ** (1.0 / 5.0) - 1.0
    irr_a_total = solve_irr(cf_a_total)

    # H股现金流 (人民币同口径; 同时输出税前与扣20%港股通红利税后)
    cf_h_pretax = [-PRICE_H_CNY] + divs_pretax[:-1] + [divs_pretax[-1] + term_ps_cny]
    cf_h_net = [-PRICE_H_CNY] + divs_h_net[:-1] + [divs_h_net[-1] + term_ps_cny]
    irr_h_ex_div = (term_ps_cny / PRICE_H_CNY) ** (1.0 / 5.0) - 1.0
    irr_h_pretax = solve_irr(cf_h_pretax)
    irr_h_after_tax = solve_irr(cf_h_net)

    # 12% 与 15% 安全买价上限 (含息全回报口径: A股免税 / H股税后)
    flows_a_t1_t5 = divs_pretax[:-1] + [divs_pretax[-1] + term_ps_cny]
    flows_h_net_t1_t5 = divs_h_net[:-1] + [divs_h_net[-1] + term_ps_cny]

    t5_results[sc] = {
        "rev_2031_bn": p["rev_2031"],
        "nongaap_np_2031_bn": p["np_2031"],
        "exit_pe": p["exit_pe"],
        "term_mcap_bn": round(term_mcap, 2),
        "term_ps_cny": round(term_ps_cny, 2),
        "term_ps_hkd": round(term_ps_cny / HKDCNY, 2),
        "cum_5y_div_cny": round(cum_div_cny, 2),
        "irr_a_ex_div_pct": round(irr_a_ex_div * 100.0, 2),
        "irr_a_total_pct": round(irr_a_total * 100.0, 2),
        "irr_h_ex_div_pct": round(irr_h_ex_div * 100.0, 2),
        "irr_h_pretax_pct": round(irr_h_pretax * 100.0, 2),
        "irr_h_after20pct_tax_pct": round(irr_h_after_tax * 100.0, 2),
        "buy_cap_12pct_a_cny": round(pv_of_future_flows(flows_a_t1_t5, 0.12), 2),
        "buy_cap_15pct_a_cny": round(pv_of_future_flows(flows_a_t1_t5, 0.15), 2),
        "buy_cap_12pct_ex_div_cny": round(term_ps_cny / (1.12 ** 5), 2),
        "buy_cap_15pct_ex_div_cny": round(term_ps_cny / (1.15 ** 5), 2),
        "buy_cap_12pct_h_net_hkd": round(pv_of_future_flows(flows_h_net_t1_t5, 0.12) / HKDCNY, 2),
        "buy_cap_15pct_h_net_hkd": round(pv_of_future_flows(flows_h_net_t1_t5, 0.15) / HKDCNY, 2),
    }

# --- 6. 零双标 100 分制信念评分 (锚定 思维列控 v2.0 GREEN / 华峰测控 v2.0 81分 YELLOW) ---
rubric = {
    "benchmark_note": "v1.0 未完成官方 PDF 附注 4 黄金页穿透审计，验真完备度严格封顶 5/10，总分严禁超过已验真 v2.0 标杆（华峰 81 分、思维列控 GREEN）",
    "items": [
        {"dim": "护城河与行业地位", "max": 20, "a_score": 17, "h_score": 17, "note": "城轨牵引14年市占第一(60.9%)+功率半导体IDM; 但NEV电驱与新能源竞争烈"},
        {"dim": "盈利质量与毛利率韧性", "max": 20, "a_score": 13, "h_score": 13, "note": "扣非纯度97%轨交GM 41.3%, 但新兴GM 28.2%→21.2%下滑且ROE仅9.8%"},
        {"dim": "现金流与资产负债健康", "max": 20, "a_score": 12, "h_score": 12, "note": "9M26 OCF -2.1亿/FCF持续为负(重CapEx), AR 165亿/存货105亿, 128.8亿其他非流待核"},
        {"dim": "治理与股东回报", "max": 15, "a_score": 12, "h_score": 12, "note": "央企零质押零限售+回购注销+37%分红+特别股息; 半导体22.14%少数股东权益摊薄"},
        {"dim": "估值赔率与安全边际", "max": 15, "a_score": 8, "h_score": 14, "note": "A股52.70贴合中性SOTP(IRR<9%); H股32.76港元0.87x PB/新兴业务负估值"},
        {"dim": "验真完备度(PDF穿透)", "max": 10, "a_score": 5, "h_score": 5, "note": "v1.0仅Wind结构化+公开披露, 尚未穿透PDF附注4黄金页"},
    ],
    "total_a": 67,
    "signal_a": "YELLOW",
    "total_h": 73,
    "signal_h": "YELLOW+ (高赔率候选, 待PDF升级v2.0)",
}

output = {
    "meta": {
        "ticker_a": "688187.SH",
        "ticker_h": "3898.HK",
        "as_of": "2026-12-28",
        "version": "v1.0",
        "shares_total_bn": round(SHARES_TOTAL, 8),
        "shares_a_bn": round(SHARES_A, 8),
        "shares_h_bn": round(SHARES_H, 8),
        "fx_hkdcny": HKDCNY,
        "fx_usdcny": USDCNY,
        "fx_eurcny": EURCNY,
        "price_a_cny": PRICE_A,
        "price_h_hkd": PRICE_H_HKD,
        "price_h_cny": round(PRICE_H_CNY, 4),
        "price_a_close_1225": PRICE_A_CLOSE_1225,
        "price_h_hkd_close_1225": PRICE_H_HKD_CLOSE_1225,
        "mcap_a_part_bn": round(MCAP_A_PART, 2),
        "mcap_h_part_bn": round(MCAP_H_PART, 2),
        "mcap_combined_ah_bn": round(MCAP_COMBINED_AH, 2),
        "mcap_all_a_equiv_bn": round(MCAP_ALL_A_EQUIV, 2),
        "mcap_all_h_equiv_bn": round(MCAP_ALL_H_EQUIV, 2),
        "ah_premium_pct": round(AH_PREMIUM * 100.0, 2),
        "h_discount_pct": round(H_DISCOUNT * 100.0, 2),
        "rev_ttm_bn": round(REV_TTM, 2),
        "np_ttm_bn": round(NP_TTM, 2),
        "nongaap_ttm_bn": round(NONGAAP_TTM, 2),
        "strict_net_cash_9m26_bn": round(STRICT_NET_CASH, 2),
        "total_debt_9m26_bn": round(TOTAL_DEBT_9M26, 2),
    },
    "deconceptualized_floor": decon_results,
    "sotp_2027e": sotp_results,
    "dcf_fcff_10y": {"bear": dcf_bear, "base": dcf_base, "bull": dcf_bull, "sensitivity_base_cny": dcf_sensitivity},
    "t5_2031e_irr": t5_results,
    "rubric": rubric,
}

OUT_PATH.write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps({
    "meta": output["meta"],
    "decon": output["deconceptualized_floor"],
    "sotp_summary": {k: {fk: fv for fk, fv in v.items()} for k, v in sotp_results.items()},
    "dcf_summary": {k: {fk: v[fk] for fk in ("ev_bn", "equity_val_bn", "per_share_cny", "per_share_hkd", "upside_vs_A_pct", "upside_vs_H_pct")} for k, v in [("bear", dcf_bear), ("base", dcf_base), ("bull", dcf_bull)]},
    "dcf_sens": dcf_sensitivity,
    "t5": t5_results,
}, ensure_ascii=False, indent=2))
