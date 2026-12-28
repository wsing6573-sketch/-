#!/usr/bin/env python3
"""
华峰测控（688200.SH）v2.0 官方 PDF 附注穿透校准定量估值模型（2026-12-25 基准）
核心 PDF 附注校准要点：
  1. 9M26 非经常性损益 1.4483 亿来源实锤：公允价值变动收益税前 +1.6309 亿（1H26 +1.9905 亿、Q3 单季 -0.3597 亿），
     底层系 688469 芯联集成股票 + 诺德基金浦江467号资管计划（交易性金融资产）及4只私募基金（其他非流动金融资产）。
  2. 重大纠正 v1.0 资产负债表误分类：剔除交易性金融资产（1.2657亿，实为股票/资管，非理财！），严扣租赁负债；
     同时发现并独立剥离“其他权益工具投资”37.0215 亿（核心为 688808 联讯仪器，原始成本仅 0.30 亿，1H26 账面 35.26 亿！）。
  3. 华峰转债（118071）精确条款：发行 7.49475 亿，最新转股价 335.33 元/股（深度虚值+51.9%），
     精确潜在转股稀释仅 223.50 万股（0.02235 亿股，+1.11%），转股期 2026-12-29 至 2032-06-22。
  4. 经营现金流真相：9M26 销售收现 13.80 亿 > 营收 13.53 亿（收现比 102.0%），OCF/扣非 0.39x 主因采购付现 +97.1% 积极备料。
  5. 治理变化：2026-03-01 一致行动协议终止，变更为“无实际控制人”；Q3 单季毛利率升至 75.12%，合同负债 1.88 亿(+142.2%)。
"""
from __future__ import annotations
import json
from pathlib import Path

OUT_JSON = Path("/Users/xing/Projects/行业与个股研究/01_半导体与电子/半导体设备与材料/models/huafeng_v2_valuation_results.json")

PRICE = 220.74
SHARES_CUR_YI = 2.01117417  # 2026-09-30 Q3 总股本 201,117,417 股（含 2026 年 5 月 10转4.8）
CB_FACE_YI = 7.494750       # 华峰转债 118071 发行总额 74,947.50 万元
CB_CONV_PRICE = 335.33      # 调整后转股价（初始 336.12 元/股，2026-11-12 公告至 2027-01-11 不下修）
CB_DILUTION_YI = CB_FACE_YI / CB_CONV_PRICE  # 0.022350 亿股 (+1.11%)
SHARES_DIL_YI = SHARES_CUR_YI + CB_DILUTION_YI  # 2.033525 亿股

MCAP_CUR_YI = PRICE * SHARES_CUR_YI  # 443.95 亿元
MCAP_DIL_YI = PRICE * SHARES_DIL_YI  # 448.88 亿元

# 2026Q3 资产负债表桥接（[PDF实测]，单位：亿元）
CASH_YI = 26.492514         # 货币资金（1H26附注含短期定存 8.91 亿+未到期利息 0.37 亿+保证金 0.005 亿）
# 注：1H26 其他非流动资产含一年以上大额定期存单及利息 1.7362 亿，Q3 未附注拆分，严口径暂不计入即时现金，另作备注
H1_LONG_TERM_CD_REF_YI = 1.736168
TRADING_FIN_YI = 1.265689   # 实为芯联集成股票 + 诺德资管计划，非理财！归入权益投资池
OTHER_EQ_INV_YI = 37.021452 # 主要为联讯仪器 688808.SH（1H26 账面 35.26 亿 / 原始成本 0.30 亿）
OTHER_NONCUR_FIN_YI = 2.798019 # 4只半导体私募股权基金
LTI_EQ_YI = 0.988199        # 长期股权投资（辰峰半导体等）
DTL_YI = 5.815234           # Q3 递延所得税负债（绝大部分对应金融资产公允浮盈 15% 递延税）

LEASE_CUR_YI = 0.077500     # 一年内到期的非流动负债（租赁）
LEASE_NC_YI = 0.186204      # 长期租赁负债
CB_BOOK_YI = 6.896514       # 应付债券账面摊余成本（Q3）

# 两套净现金口径（均彻底踢出交易性金融资产股票/资管！）
NET_CASH_EX_CB_YI = CASH_YI - (LEASE_CUR_YI + LEASE_NC_YI)         # 转股稀释口径：+26.2288 亿
NET_CASH_INC_CB_FACE_YI = NET_CASH_EX_CB_YI - CB_FACE_YI           # 转债未转股严口径（按面值）：+18.7341 亿
NET_CASH_INC_CB_BOOK_YI = NET_CASH_EX_CB_YI - CB_BOOK_YI           # 转债未转股账面口径：+19.3323 亿

# 非经营性战略权益投资组合（独立于主业，严禁混入经营利润表与现金！）
INV_BOOK_TOTAL_YI = OTHER_EQ_INV_YI + OTHER_NONCUR_FIN_YI + TRADING_FIN_YI + LTI_EQ_YI  # 42.0734 亿
INV_AFTER_TAX_YI = INV_BOOK_TOTAL_YI - DTL_YI  # 36.2582 亿（近似扣除全部公允浮盈递延税）
# 因联讯仪器为次新科创高波动股且限售至 2027-04-26，私募基金流动性受限，审慎采用三档税后折价
INV_BEAR_YI = INV_AFTER_TAX_YI * 0.40  # 14.50 亿
INV_BASE_YI = INV_AFTER_TAX_YI * 0.60  # 21.75 亿（主锚：比安集 0.75x 更保守）
INV_BULL_YI = INV_AFTER_TAX_YI * 0.75  # 27.19 亿


def run_dcf(
    rev0: float,
    grs: list[float],
    ems: list[float],
    cxs: list[float],
    da_p: float,
    nwc_p: float,
    tax: float,
    wacc: float,
    g: float,
    net_cash: float,
    inv_adj: float,
    shares: float,
) -> dict:
    rev = rev0
    pv_sum = 0.0
    rows = []
    for t, (gr, em, cx) in enumerate(zip(grs, ems, cxs), start=1):
        prev = rev
        rev = prev * (1.0 + gr)
        nopat = rev * em * (1.0 - tax)
        fcff = nopat + rev * da_p - rev * cx - (rev - prev) * nwc_p
        pv_sum += fcff / ((1.0 + wacc) ** t)
        rows.append({"year": 2026 + t, "rev": round(rev, 2), "fcff": round(fcff, 2)})
    tv = rows[-1]["fcff"] * (1.0 + g) / (wacc - g)
    ev = pv_sum + tv / ((1.0 + wacc) ** len(grs))
    eq_core = ev + net_cash
    eq_total = eq_core + inv_adj
    return {
        "ev_yi": round(ev, 2),
        "eq_core_yi": round(eq_core, 2),
        "core_ps": round(eq_core / shares, 2),
        "eq_total_yi": round(eq_total, 2),
        "total_ps": round(eq_total / shares, 2),
        "total_upside_pct": round((eq_total / (PRICE * shares) - 1.0) * 100.0, 2),
        "rev_2031": rows[4]["rev"],
        "fcff_2031": rows[4]["fcff"],
    }


def calc_t5(shares: float, cases: list[dict], inv_addon_yi: float = 0.0) -> list[dict]:
    out = []
    for c in cases:
        tm_core = c["np_2031"] * c["exit_pe"]
        tps_core = tm_core / shares
        irr_core = (tps_core / PRICE) ** (1.0 / 5.0) - 1.0
        tm_tot = tm_core + inv_addon_yi
        tps_tot = tm_tot / shares
        irr_tot = (tps_tot / PRICE) ** (1.0 / 5.0) - 1.0
        out.append({
            **c,
            "core_term_mcap_yi": round(tm_core, 2),
            "core_term_ps": round(tps_core, 2),
            "core_irr_pct": round(irr_core * 100.0, 2),
            "core_buy_12": round(tps_core / (1.12 ** 5), 2),
            "core_buy_15": round(tps_core / (1.15 ** 5), 2),
            "with_inv_term_mcap_yi": round(tm_tot, 2),
            "with_inv_term_ps": round(tps_tot, 2),
            "with_inv_irr_pct": round(irr_tot * 100.0, 2),
            "with_inv_buy_12": round(tps_tot / (1.12 ** 5), 2),
            "with_inv_buy_15": round(tps_tot / (1.15 ** 5), 2),
        })
    return out


def main():
    # 1. 去概念化减法题（纯模拟/混合/功率底盘，剔除 STS8600 SoC 测试机爆发预期）
    #    稳态模拟/功率扣非 7.5 亿 × 26x = 195.0 亿 + 纯现金(转股口径) 26.23 亿 = 221.23 亿
    floor_core_yi = 7.5 * 26.0 + NET_CASH_EX_CB_YI
    floor_total_yi = floor_core_yi + INV_BASE_YI
    implied_soc_core_only_yi = MCAP_DIL_YI - INV_BASE_YI - floor_core_yi  # 扣除折价股权后市场隐含给 STS8600 定价

    # 2. 2027E 扣非分部加总 SOTP（买方校准 2027E 扣非 10.5 亿，审慎低于卖方一致预期 12.38 亿）
    #    - 模拟/混合/功率：7.5 亿 × 28x = 210.0 亿
    #    - STS8600 SoC：3.0 亿 × 36x = 108.0 亿
    sotp_core_bear = 6.5 * 24.0 + 1.5 * 30.0 + NET_CASH_EX_CB_YI
    sotp_core_base = 7.5 * 28.0 + 3.0 * 36.0 + NET_CASH_EX_CB_YI
    sotp_core_bull = 8.2 * 30.0 + 4.3 * 40.0 + NET_CASH_EX_CB_YI

    sotp = {
        "bear": {"core_yi": round(sotp_core_bear, 2), "core_ps": round(sotp_core_bear / SHARES_DIL_YI, 2),
                 "total_yi": round(sotp_core_bear + INV_BEAR_YI, 2), "total_ps": round((sotp_core_bear + INV_BEAR_YI) / SHARES_DIL_YI, 2)},
        "base": {"core_yi": round(sotp_core_base, 2), "core_ps": round(sotp_core_base / SHARES_DIL_YI, 2),
                 "total_yi": round(sotp_core_base + INV_BASE_YI, 2), "total_ps": round((sotp_core_base + INV_BASE_YI) / SHARES_DIL_YI, 2),
                 "total_upside_pct": round(((sotp_core_base + INV_BASE_YI) / MCAP_DIL_YI - 1.0) * 100.0, 2)},
        "bull": {"core_yi": round(sotp_core_bull, 2), "core_ps": round(sotp_core_bull / SHARES_DIL_YI, 2),
                 "total_yi": round(sotp_core_bull + INV_BULL_YI, 2), "total_ps": round((sotp_core_bull + INV_BULL_YI) / SHARES_DIL_YI, 2)},
    }

    # 3. 10 年 FCFF DCF（2026E 营收 20.5 亿起点；9M26 已 13.53 亿，Q3 单季 6.14 亿，校准 EBIT 率体现高研发投入）
    base_gr = [0.35, 0.28, 0.22, 0.16, 0.12, 0.09, 0.08, 0.07, 0.06, 0.05]
    base_em = [0.42, 0.43, 0.43, 0.43, 0.42, 0.42, 0.41, 0.41, 0.40, 0.40]
    base_cx = [0.05, 0.045, 0.04, 0.04, 0.035, 0.035, 0.035, 0.03, 0.03, 0.03]

    bear_gr = [0.22, 0.18, 0.14, 0.11, 0.09, 0.07, 0.06, 0.05, 0.05, 0.04]
    bear_em = [0.38, 0.39, 0.39, 0.38, 0.38, 0.37, 0.37, 0.36, 0.36, 0.36]
    bear_cx = [0.055, 0.05, 0.045, 0.04, 0.04, 0.035, 0.035, 0.035, 0.03, 0.03]

    bull_gr = [0.42, 0.34, 0.26, 0.20, 0.15, 0.11, 0.09, 0.08, 0.06, 0.05]
    bull_em = [0.44, 0.45, 0.46, 0.46, 0.45, 0.45, 0.44, 0.44, 0.43, 0.43]
    bull_cx = [0.05, 0.045, 0.04, 0.04, 0.035, 0.035, 0.035, 0.03, 0.03, 0.03]

    dcf_bear = run_dcf(20.5, bear_gr, bear_em, bear_cx, 0.03, 0.28, 0.12, 0.085, 0.03, NET_CASH_EX_CB_YI, INV_BEAR_YI, SHARES_DIL_YI)
    dcf_base = run_dcf(20.5, base_gr, base_em, base_cx, 0.03, 0.25, 0.12, 0.085, 0.03, NET_CASH_EX_CB_YI, INV_BASE_YI, SHARES_DIL_YI)
    dcf_bull = run_dcf(20.5, bull_gr, bull_em, bull_cx, 0.03, 0.22, 0.12, 0.085, 0.03, NET_CASH_EX_CB_YI, INV_BULL_YI, SHARES_DIL_YI)

    sens_total = {}
    for w in [0.075, 0.080, 0.085, 0.090, 0.095]:
        sens_total[f"{w*100:.1f}%"] = {
            f"{g*100:.1f}%": run_dcf(20.5, base_gr, base_em, base_cx, 0.03, 0.25, 0.12, w, g, NET_CASH_EX_CB_YI, INV_BASE_YI, SHARES_DIL_YI)["total_ps"]
            for g in [0.025, 0.030, 0.035]
        }

    # 4. 2031E (T+5) 终局 IRR（主锚看纯主业；并列加回 0.60x 税后折价战略股权投资后的综合 IRR）
    t5 = calc_t5(SHARES_DIL_YI, [
        {"name": "保守终局", "desc": "STS8600导入慢于预期，仅稳守模拟与功率基本盘", "rev_2031": 36.0, "np_2031": 13.0, "exit_pe": 24.0},
        {"name": "中性终局", "desc": "模拟稳健+STS8600在SoC/AI放量", "rev_2031": 54.0, "np_2031": 20.5, "exit_pe": 26.0},
        {"name": "乐观终局", "desc": "成为中国版泰瑞达/爱德万", "rev_2031": 72.0, "np_2031": 28.0, "exit_pe": 30.0},
    ], inv_addon_yi=INV_BASE_YI)

    # 5. 双标敏感性：若无实控人下触发华峰转债大幅下修（极低概率压力测试，如按当前价下修至 221 元 -> +0.0339 亿股）
    res_dict = {
        "version": "v2.0_PDF穿透校准",
        "as_of": "2026-12-25",
        "code": "688200.SH",
        "name": "华峰测控",
        "price": PRICE,
        "shares_cur_yi": round(SHARES_CUR_YI, 6),
        "cb_118071": {
            "face_yi": CB_FACE_YI,
            "book_q3_yi": round(CB_BOOK_YI, 4),
            "conv_price": CB_CONV_PRICE,
            "init_conv_price": 336.12,
            "conv_start": "2026-12-29",
            "maturity": "2032-06-22",
            "dilution_shares_yi": round(CB_DILUTION_YI, 6),
            "dilution_pct": round(CB_DILUTION_YI / SHARES_CUR_YI * 100.0, 2),
        },
        "shares_diluted_yi": round(SHARES_DIL_YI, 6),
        "mcap_cur_yi": round(MCAP_CUR_YI, 2),
        "mcap_diluted_yi": round(MCAP_DIL_YI, 2),
        "balance_sheet_bridge_q3": {
            "cash_and_deposits_yi": round(CASH_YI, 2),
            "h1_long_term_cd_ref_yi": round(H1_LONG_TERM_CD_REF_YI, 2),
            "lease_cur_yi": round(LEASE_CUR_YI, 2),
            "lease_nc_yi": round(LEASE_NC_YI, 2),
            "net_cash_ex_cb_yi": round(NET_CASH_EX_CB_YI, 2),
            "net_cash_inc_cb_face_yi": round(NET_CASH_INC_CB_FACE_YI, 2),
            "net_cash_inc_cb_book_yi": round(NET_CASH_INC_CB_BOOK_YI, 2),
        },
        "strategic_equity_pool_q3": {
            "trading_fin_assets_stock_yi": round(TRADING_FIN_YI, 2),
            "other_eq_instruments_yi": round(OTHER_EQ_INV_YI, 2),
            "other_noncur_fin_pe_yi": round(OTHER_NONCUR_FIN_YI, 2),
            "lti_eq_yi": round(LTI_EQ_YI, 2),
            "book_total_yi": round(INV_BOOK_TOTAL_YI, 2),
            "dtl_deducted_yi": round(DTL_YI, 2),
            "after_tax_total_yi": round(INV_AFTER_TAX_YI, 2),
            "after_tax_ps": round(INV_AFTER_TAX_YI / SHARES_DIL_YI, 2),
            "discounted_40pct_yi": round(INV_BEAR_YI, 2),
            "discounted_60pct_yi": round(INV_BASE_YI, 2),
            "discounted_60pct_ps": round(INV_BASE_YI / SHARES_DIL_YI, 2),
            "discounted_75pct_yi": round(INV_BULL_YI, 2),
        },
        "deconcept_floor": {
            "floor_core_yi": round(floor_core_yi, 2),
            "floor_core_ps": round(floor_core_yi / SHARES_DIL_YI, 2),
            "floor_total_with_60pct_inv_yi": round(floor_total_yi, 2),
            "floor_total_ps": round(floor_total_yi / SHARES_DIL_YI, 2),
            "implied_soc_option_after_inv_yi": round(implied_soc_core_only_yi, 2),
            "implied_soc_option_pct_of_mcap": round(implied_soc_core_only_yi / MCAP_DIL_YI * 100.0, 2),
        },
        "sotp_2027e": sotp,
        "dcf_10y": {"bear": dcf_bear, "base": dcf_base, "bull": dcf_bull, "sensitivity_total_ps": sens_total},
        "t5_2031e": t5,
    }
    OUT_JSON.write_text(json.dumps(res_dict, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(res_dict, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
