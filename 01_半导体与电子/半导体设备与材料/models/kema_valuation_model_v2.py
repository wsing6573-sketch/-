#!/usr/bin/env python3
"""
珂玛科技（301611.SZ）v2.0 官方 PDF 附注穿透校准定量估值模型（2026-12-25 基准）
核心 PDF 附注校准要点：
  1. 毛利率崩塌四重真相（FY24 58.49% -> FY25 51.55% -> 1H26 45.59% -> 9M26 42.94% -> Q3单季 38.41%！）：
     - 1H26 折旧同比激增（固资折旧 5,513 万/+65.3% + 使用权折旧 1,083 万/+125.8%），占比升至 11.1%（+3.8pp）
     - 产品结构下沉：高毛利“功能-结构”模块仅 +8.98%（占比 33.1% -> 31.7%），低毛利批量结构件及非半导(+251%)快增
     - 并购 73% 子公司集群（苏州铠欣+湖南铠欣+铠欣苏州+安徽珂玛）亏损拖累：9M26 少数股东损益 -1,463 万（权益跌成 -795 万）
     - 母公司单体毛利仍从 58.76% 骤降至 49.75%（-9.01pp），体现折旧+降价/结构混合挤压
  2. 珂玛转债（123267）精确条款：发行 7.50 亿，调整后转股价 97.47 元/股（深度虚值+51.9%），
     精确潜在转股稀释仅 769.47 万股（+1.76%），转股期 2026-10-22 至 2032-04-15。
  3. 2026-12-25 复牌暴跌 -18.16%：公告拟以 53.88 元/股发行股份+可转债+现金收购沈阳晶润 66.69% 股权（最终对价待审），
     另 2026-03 曾签霍克海默收购意向书（Q3 其他应收款挂账 3,000+ 万意向金），双线并购带来稀释与整合不确定性。
  4. 存货跌价准备高企：1H26 跌价 5,574 万（占余额 12.80%！库存商品跌价率高达 32.38%！），9M26 资产减值 -2,537 万(+45.9%)。
  5. 超级筹码红线：2027-08-16 首发原股东限售解禁 2.8942 亿股（占当前总股本 66.38%，流通盘瞬间扩容 2.97 倍）。
"""
from __future__ import annotations
import json
from pathlib import Path

OUT_JSON = Path("/Users/xing/Projects/行业与个股研究/01_半导体与电子/半导体设备与材料/models/kema_v2_valuation_results.json")

PRICE = 64.18
SHARES_CUR_YI = 4.360000    # 2026-09-30 Q3 总股本
CB_FACE_YI = 7.500000       # 珂玛转债 123267 发行总额
CB_CONV_PRICE = 97.47       # 2026-06-03 分红除息后转股价（初始 97.57）
CB_DILUTION_YI = CB_FACE_YI / CB_CONV_PRICE  # 0.076947 亿股 (+1.76%)
RSU_2025_YI = 0.013000      # 2025 年限制性股票激励计划总授予 130 万股（首次授予 104 万股 @ 27.62 元/股）

# 沈阳晶润 66.69% 股权收购（2026-12-25 复牌预案，最终对价 UNVERIFIABLE，按 100% 估值三档测算，70% 股份/转债按 53.88 元/股发行）
JY_ISSUE_PRICE = 53.88
JY_STAKE = 0.6669
JY_CASH_SHARE = 0.30
JY_SHARES_LOW_YI = (8.0 * JY_STAKE * (1.0 - JY_CASH_SHARE)) / JY_ISSUE_PRICE   # 8亿估值：+0.0693 亿股
JY_SHARES_BASE_YI = (10.0 * JY_STAKE * (1.0 - JY_CASH_SHARE)) / JY_ISSUE_PRICE # 10亿估值：+0.0866 亿股
JY_SHARES_HIGH_YI = (13.0 * JY_STAKE * (1.0 - JY_CASH_SHARE)) / JY_ISSUE_PRICE # 13亿估值：+0.1126 亿股

SHARES_ENDO_DIL_YI = SHARES_CUR_YI + CB_DILUTION_YI + RSU_2025_YI              # 4.4499 亿股（不含并购纯内生）
SHARES_BASE_DIL_YI = SHARES_ENDO_DIL_YI + JY_SHARES_BASE_YI                    # 4.5366 亿股（含并购基准，不含配套募资）
SHARES_STRESS_DIL_YI = 4.6900                                                  # 压力上限（含高估值并购+配套募资，对齐 v1.0）

MCAP_CUR_YI = PRICE * SHARES_CUR_YI            # 279.82 亿
MCAP_BASE_DIL_YI = PRICE * SHARES_BASE_DIL_YI  # 291.16 亿

# 2026Q3 资产负债表桥接（[PDF实测]，单位：亿元）
CASH_YI = 4.411353          # 货币资金（1H26附注含受限保证金 0.14 亿+3个月以上定存 0.31 亿）
STRUCT_DEP_YI = 4.319828    # 交易性金融资产（实测确认为结构性存款！）
GROSS_CASH_YI = CASH_YI + STRUCT_DEP_YI  # 8.7312 亿

ST_DEBT_YI = 0.898196
CUR_PORTION_YI = 0.520755   # 一年内到期长期借款 + 一年内到期租赁负债
LT_DEBT_YI = 1.567968
LEASE_NC_YI = 0.853893      # 长期租赁负债
CB_BOOK_YI = 7.101666       # 应付债券账面（Q3）

DEBT_EX_LEASE_NC_EX_CB_YI = ST_DEBT_YI + CUR_PORTION_YI + LT_DEBT_YI           # 2.9869 亿
DEBT_ALL_EX_CB_YI = DEBT_EX_LEASE_NC_EX_CB_YI + LEASE_NC_YI                    # 3.8409 亿

NET_CASH_EX_CB_EX_LEASE_YI = GROSS_CASH_YI - DEBT_EX_LEASE_NC_EX_CB_YI         # +5.7443 亿（对齐 v1.0）
NET_CASH_EX_CB_STRICT_YI = GROSS_CASH_YI - DEBT_ALL_EX_CB_YI                   # +4.8903 亿（严扣长期租赁，v2.0主锚）
NET_CASH_INC_CB_FACE_STRICT_YI = NET_CASH_EX_CB_STRICT_YI - CB_FACE_YI         # -2.6097 亿（未转股严口径）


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
    eq = ev + net_cash
    return {
        "ev_yi": round(ev, 2),
        "eq_yi": round(eq, 2),
        "per_share": round(eq / shares, 2),
        "upside_pct": round((eq / (PRICE * shares) - 1.0) * 100.0, 2),
        "rev_2031": rows[4]["rev"],
        "fcff_2031": rows[4]["fcff"],
    }


def calc_t5(shares: float, cases: list[dict]) -> list[dict]:
    out = []
    for c in cases:
        tm = c["np_2031"] * c["exit_pe"]
        tps = tm / shares
        irr = (tps / PRICE) ** (1.0 / 5.0) - 1.0
        out.append({
            **c,
            "term_mcap_yi": round(tm, 2),
            "term_ps": round(tps, 2),
            "irr_pct": round(irr * 100.0, 2),
            "buy_12": round(tps / (1.12 ** 5), 2),
            "buy_15": round(tps / (1.15 ** 5), 2),
        })
    return out


def main():
    # 1. 去概念化纯现有陶瓷底盘减法题（剔除 12 寸 ESC 爆发与并购期权）
    #    陶瓷加热器+常规结构件稳态 2.8 亿扣非（考虑毛利回归 42%-45% 与折旧压力）× 26x + 严口径净现金 4.89 亿 = 77.69 亿
    floor_eq = 2.8 * 26.0 + NET_CASH_EX_CB_STRICT_YI

    # 2. 10 年纯内生 FCFF DCF（以 2026E 营收 13.2 亿为起点，不含沈阳晶润并表，对应 SHARES_ENDO_DIL_YI = 4.4499 亿股）
    #    反映 Q3 毛利率降至 38.41%、1H26 折旧占比 11.1%、募投项目持续高 CapEx 现实约束
    base_gr = [0.30, 0.26, 0.22, 0.17, 0.13, 0.10, 0.08, 0.07, 0.06, 0.05]
    base_em = [0.21, 0.23, 0.24, 0.25, 0.25, 0.25, 0.24, 0.24, 0.23, 0.23]
    base_cx = [0.16, 0.14, 0.11, 0.09, 0.08, 0.07, 0.06, 0.06, 0.05, 0.05]

    bear_gr = [0.18, 0.16, 0.14, 0.11, 0.09, 0.07, 0.06, 0.05, 0.05, 0.04]
    bear_em = [0.16, 0.17, 0.18, 0.19, 0.19, 0.19, 0.19, 0.18, 0.18, 0.18]
    bear_cx = [0.16, 0.14, 0.11, 0.09, 0.08, 0.07, 0.06, 0.06, 0.05, 0.05]

    bull_gr = [0.38, 0.32, 0.26, 0.20, 0.15, 0.11, 0.09, 0.08, 0.06, 0.05]
    bull_em = [0.24, 0.27, 0.29, 0.30, 0.30, 0.30, 0.29, 0.29, 0.28, 0.28]
    bull_cx = [0.16, 0.14, 0.11, 0.09, 0.08, 0.07, 0.06, 0.06, 0.05, 0.05]

    dcf_bear = run_dcf(13.2, bear_gr, bear_em, bear_cx, 0.08, 0.28, 0.15, 0.09, 0.03, NET_CASH_EX_CB_STRICT_YI, SHARES_ENDO_DIL_YI)
    dcf_base = run_dcf(13.2, base_gr, base_em, base_cx, 0.08, 0.26, 0.15, 0.09, 0.03, NET_CASH_EX_CB_STRICT_YI, SHARES_ENDO_DIL_YI)
    dcf_bull = run_dcf(13.2, bull_gr, bull_em, bull_cx, 0.08, 0.24, 0.15, 0.09, 0.03, NET_CASH_EX_CB_STRICT_YI, SHARES_ENDO_DIL_YI)

    # 敏感性矩阵 (WACC x g)
    sens = {}
    for w in [0.080, 0.085, 0.090, 0.095, 0.100]:
        sens[f"{w*100:.1f}%"] = {
            f"{g*100:.1f}%": run_dcf(13.2, base_gr, base_em, base_cx, 0.08, 0.26, 0.15, w, g, NET_CASH_EX_CB_STRICT_YI, SHARES_ENDO_DIL_YI)["per_share"]
            for g in [0.025, 0.030, 0.035]
        }

    # 3. 2027E 买方校准 SOTP（含沈阳晶润基准并表 66.69%，审慎大幅低于卖方一致预期 5.50 亿）
    #    陶瓷主业扣非 3.0 亿 × 30x = 90.0 亿 + 沈阳晶润归母 0.40 亿 × 28x = 11.2 亿 + 净现金 4.89 亿 = 106.09 亿 (扣除预计并购现金支付 2.0 亿 -> 104.09 亿)
    jy_cash_pay_base_yi = 10.0 * JY_STAKE * JY_CASH_SHARE  # 2.00 亿现金对价
    sotp_base_eq = 3.0 * 30.0 + 0.40 * 28.0 + (NET_CASH_EX_CB_STRICT_YI - jy_cash_pay_base_yi)
    sotp_bear_eq = 2.0 * 22.0 + 0.25 * 22.0 + (NET_CASH_EX_CB_STRICT_YI - jy_cash_pay_base_yi)
    sotp_bull_eq = 4.2 * 34.0 + 0.55 * 30.0 + (NET_CASH_EX_CB_STRICT_YI - jy_cash_pay_base_yi)

    # 4. 2031E (T+5) 终局 IRR（按含并购基准完全稀释股本 4.5366 亿股）
    t5 = calc_t5(SHARES_BASE_DIL_YI, [
        {"name": "保守终局", "desc": "价格战延续+ESC/铠欣消化慢，2031E 营收 28 亿/归母扣非 5.6 亿", "rev_2031": 28.0, "np_2031": 5.6, "exit_pe": 22.0},
        {"name": "中性终局", "desc": "加热器稳健+12寸ESC放量+晶润石英协同，2031E 营收 42 亿/归母扣非 9.6 亿", "rev_2031": 42.0, "np_2031": 9.6, "exit_pe": 26.0},
        {"name": "乐观终局", "desc": "中国版NGK/日本特殊陶业，2031E 营收 56 亿/归母扣非 14.0 亿", "rev_2031": 56.0, "np_2031": 14.0, "exit_pe": 28.0},
    ])

    # 5. 沈阳晶润收购稀释敏感性
    jy_sens = {
        "8亿估值_低": {"consideration_66_69_yi": round(8.0 * JY_STAKE, 2), "new_shares_yi": round(JY_SHARES_LOW_YI, 4), "cash_yi": round(8.0 * JY_STAKE * JY_CASH_SHARE, 2), "total_dil_yi": round(SHARES_ENDO_DIL_YI + JY_SHARES_LOW_YI, 4)},
        "10亿估值_中": {"consideration_66_69_yi": round(10.0 * JY_STAKE, 2), "new_shares_yi": round(JY_SHARES_BASE_YI, 4), "cash_yi": round(10.0 * JY_STAKE * JY_CASH_SHARE, 2), "total_dil_yi": round(SHARES_BASE_DIL_YI, 4)},
        "13亿估值_高": {"consideration_66_69_yi": round(13.0 * JY_STAKE, 2), "new_shares_yi": round(JY_SHARES_HIGH_YI, 4), "cash_yi": round(13.0 * JY_STAKE * JY_CASH_SHARE, 2), "total_dil_yi": round(SHARES_ENDO_DIL_YI + JY_SHARES_HIGH_YI, 4)},
        "压力上限_含配套募资": {"total_dil_yi": SHARES_STRESS_DIL_YI},
    }

    out = {
        "version": "v2.0_PDF穿透校准",
        "as_of": "2026-12-25",
        "code": "301611.SZ",
        "name": "珂玛科技",
        "price": PRICE,
        "shares_cur_yi": SHARES_CUR_YI,
        "cb_123267": {
            "face_yi": CB_FACE_YI,
            "book_q3_yi": round(CB_BOOK_YI, 4),
            "init_conv_price": 97.57,
            "conv_price": CB_CONV_PRICE,
            "conv_start": "2026-10-22",
            "maturity": "2032-04-15",
            "dilution_shares_yi": round(CB_DILUTION_YI, 6),
            "dilution_pct": round(CB_DILUTION_YI / SHARES_CUR_YI * 100.0, 2),
        },
        "shares_endo_dil_yi": round(SHARES_ENDO_DIL_YI, 4),
        "shares_base_dil_yi": round(SHARES_BASE_DIL_YI, 4),
        "mcap_cur_yi": round(MCAP_CUR_YI, 2),
        "mcap_base_dil_yi": round(MCAP_BASE_DIL_YI, 2),
        "balance_sheet_bridge_q3": {
            "gross_cash_yi": round(GROSS_CASH_YI, 2),
            "debt_ex_lease_nc_ex_cb_yi": round(DEBT_EX_LEASE_NC_EX_CB_YI, 2),
            "lease_nc_yi": round(LEASE_NC_YI, 2),
            "net_cash_ex_cb_ex_lease_yi": round(NET_CASH_EX_CB_EX_LEASE_YI, 2),
            "net_cash_ex_cb_strict_yi": round(NET_CASH_EX_CB_STRICT_YI, 2),
            "net_cash_inc_cb_face_strict_yi": round(NET_CASH_INC_CB_FACE_STRICT_YI, 2),
        },
        "jingrun_dilution_sensitivity": jy_sens,
        "deconcept_floor": {
            "floor_yi": round(floor_eq, 2),
            "floor_ps": round(floor_eq / SHARES_BASE_DIL_YI, 2),
            "implied_option_yi": round(MCAP_BASE_DIL_YI - floor_eq, 2),
            "implied_option_pct": round((MCAP_BASE_DIL_YI - floor_eq) / MCAP_BASE_DIL_YI * 100.0, 2),
        },
        "sotp_2027e_with_jingrun": {
            "bear_eq_yi": round(sotp_bear_eq, 2), "bear_ps": round(sotp_bear_eq / SHARES_BASE_DIL_YI, 2),
            "base_eq_yi": round(sotp_base_eq, 2), "base_ps": round(sotp_base_eq / SHARES_BASE_DIL_YI, 2),
            "base_upside_pct": round((sotp_base_eq / MCAP_BASE_DIL_YI - 1.0) * 100.0, 2),
            "bull_eq_yi": round(sotp_bull_eq, 2), "bull_ps": round(sotp_bull_eq / SHARES_BASE_DIL_YI, 2),
        },
        "dcf_endo_10y": {"bear": dcf_bear, "base": dcf_base, "bull": dcf_bull, "sensitivity_ps": sens},
        "t5_2031e": t5,
        "lockup_warning": "2027-08-16 首发原股东限售解禁 289,417,312 股（占当前总股本 66.38%，流通盘扩容 2.97 倍）",
    }
    OUT_JSON.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
