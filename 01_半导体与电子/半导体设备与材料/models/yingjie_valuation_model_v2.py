#!/usr/bin/env python3
"""
英杰电气（300820.SZ）v2.0 官方 PDF 附注穿透校准定量估值模型（2026-12-25 基准）
核心 PDF 附注校准要点：
  1. 1H26 半导体及电子材料营收 2.43 亿(+51.8%)、毛利率 52.84%(+12.19pp)、新签订单 4.36 亿(+101.5%)，首次超越光伏成第一大主业
  2. 核心射频电源+开物真空泵平台“成都英杰晨晖” 1H26 净利 4,446 万(+315%)/净利率 36.7%/OCF 4,215 万；
     上市公司持股比例因换股收购开物智能调整为 59.364%（少数股东 40.636%），估值严格按归母口径折算！
  3. 广义现金 16.10 亿（货币 6.99 亿 + 结构性存款 9.11 亿），零银行借款，严口径净现金 16.05 亿（占总市值 14.3%）
  4. 9M26 信用减值转回 +85 万、资产减值收窄至 -803 万，光伏减值高峰已过，且 1H26 光伏海外/改造新签订单 2.77 亿(+589%)
"""
from __future__ import annotations
import json
from pathlib import Path

OUT_JSON = Path("/Users/xing/Projects/行业与个股研究/01_半导体与电子/半导体设备与材料/models/yingjie_v2_valuation_results.json")

PRICE = 50.42
SHARES_YI = 2.22204138  # 222,204,138 股（无转债、员工持股使用回购库存股 139.4 万股无新增摊薄）
MCAP_YI = PRICE * SHARES_YI  # 112.0353 亿元

# 2026Q3 资产负债表桥接（[PDF实测]，单位：亿元）
CASH_YI = 6.9932
TRADING_FIN_YI = 9.1058        # 结构性存款
OTHER_NONCUR_FIN_YI = 0.5819   # 其他非流动金融资产
DEBT_YI = 0.0457               # 仅一年内到期租赁负债 456.6 万，无任何银行借款与债券
NET_CASH_STRICT_YI = CASH_YI + TRADING_FIN_YI - DEBT_YI  # 16.0533 亿元
NET_CASH_WITH_FIN_YI = NET_CASH_STRICT_YI + OTHER_NONCUR_FIN_YI * 0.75  # 16.4897 亿元
CHENHUI_EQUITY_RATIO = 0.59364  # 母公司对成都英杰晨晖（含开物智能）的精确持股比例


def run_dcf(
    rev_2026: float,
    grs: list[float],
    ems: list[float],
    cxs: list[float],
    nwc_p: float,
    tax: float,
    minority_drag: float,
    wacc: float,
    g: float,
) -> dict:
    """10-year Parent-Adjusted FCFF DCF (2027E-2036E), deducting minority profit share from Chenhui."""
    rev = rev_2026
    pv_sum = 0.0
    rows = []
    for t, (gr, em, cx) in enumerate(zip(grs, ems, cxs), start=1):
        prev = rev
        rev = prev * (1.0 + gr)
        ebit = rev * em
        nopat_parent = ebit * (1.0 - tax) * (1.0 - minority_drag)
        da = rev * 0.032
        capex = rev * cx
        dnwc = (rev - prev) * nwc_p
        fcff = nopat_parent + da - capex - dnwc
        pv_sum += fcff / ((1.0 + wacc) ** t)
        rows.append({"year": 2026 + t, "rev": round(rev, 2), "fcff": round(fcff, 2)})
    tv = rows[-1]["fcff"] * (1.0 + g) / (wacc - g)
    ev = pv_sum + tv / ((1.0 + wacc) ** len(grs))
    eq = ev + NET_CASH_WITH_FIN_YI
    return {
        "ev_yi": round(ev, 2),
        "eq_yi": round(eq, 2),
        "per_share": round(eq / SHARES_YI, 2),
        "upside_pct": round((eq / MCAP_YI - 1.0) * 100.0, 2),
        "rev_2031": rows[4]["rev"],
        "fcff_2031": rows[4]["fcff"],
    }


def main():
    # 1. 去概念化纯传统底盘减法题（剔除半导体射频电源与开物真空泵高成长，仅保留：
    #    (a) 其他工业特种电源底盘：年营收 ~5.0 亿、毛利 42%、稳态扣非 ~1.15 亿 × 16x = 18.4 亿
    #    (b) 光伏海外及存量改造电源底盘：年营收 ~5.0 亿、毛利 18%、稳态扣非 ~0.45 亿 × 12x = 5.4 亿
    #    (c) 严口径净现金 + 折价金融资产：16.49 亿
    #    合计纯传统底盘 = 40.29 亿元（¥18.13 / 股） -> 市场隐含给“半导体射频+开物真空”定价 = 112.04 - 40.29 = 71.75 亿元
    trad_other_eq = 1.15 * 16.0  # 18.4 亿
    trad_pv_eq = 0.45 * 12.0     # 5.4 亿
    deconcept_floor_yi = trad_other_eq + trad_pv_eq + NET_CASH_WITH_FIN_YI  # 40.29 亿
    implied_semi_option_yi = MCAP_YI - deconcept_floor_yi  # 71.75 亿

    # 2. 2027E 归母扣非分部加总 SOTP（严格扣除英杰晨晖 40.636% 少数股东权益！）
    #    基准 2027E 归母扣非拆分（合计 3.90 亿，审慎低于卖方一致预期 4.14 亿）：
    #      - 半导体及电子材料归母扣非：2.25 亿（其中英杰晨晖单体净利 ~1.70 亿 × 59.364% = 1.01 亿 + 母公司半导体/电子材料电源 1.24 亿）× 34x = 76.5 亿
    #      - 其他高毛利工业特种电源（42%毛利）：1.20 亿 × 16x = 19.2 亿
    #      - 光伏海外/存量改造电源：0.45 亿 × 12x = 5.4 亿
    #      - 净现金与折价金融资产桥接：16.49 亿
    #      合计 = 117.59 亿元（¥52.92 / 股）
    sotp_base_eq = 2.25 * 34.0 + 1.20 * 16.0 + 0.45 * 12.0 + NET_CASH_WITH_FIN_YI
    sotp_bear_eq = 1.55 * 26.0 + 0.95 * 14.0 + 0.20 * 10.0 + NET_CASH_WITH_FIN_YI
    sotp_bull_eq = 2.90 * 38.0 + 1.35 * 18.0 + 0.65 * 14.0 + NET_CASH_WITH_FIN_YI

    # 3. 10 年归母调整 FCFF DCF（2026E 营收 16.0 亿起点；计入 14% 少数股东利润分流！）
    base_gr = [0.28, 0.22, 0.18, 0.14, 0.12, 0.09, 0.07, 0.06, 0.05, 0.04]
    base_em = [0.23, 0.25, 0.26, 0.27, 0.27, 0.27, 0.26, 0.26, 0.25, 0.25]
    base_cx = [0.06, 0.05, 0.045, 0.04, 0.04, 0.035, 0.035, 0.035, 0.03, 0.03]

    bear_gr = [0.15, 0.14, 0.12, 0.10, 0.08, 0.06, 0.05, 0.05, 0.04, 0.04]
    bear_em = [0.19, 0.20, 0.21, 0.21, 0.21, 0.21, 0.20, 0.20, 0.20, 0.20]
    bear_cx = [0.06, 0.05, 0.045, 0.04, 0.04, 0.035, 0.035, 0.035, 0.03, 0.03]

    bull_gr = [0.35, 0.28, 0.22, 0.18, 0.15, 0.11, 0.09, 0.07, 0.06, 0.05]
    bull_em = [0.25, 0.27, 0.285, 0.295, 0.30, 0.30, 0.29, 0.29, 0.28, 0.28]
    bull_cx = [0.06, 0.05, 0.045, 0.04, 0.04, 0.035, 0.035, 0.035, 0.03, 0.03]

    dcf_bear = run_dcf(16.0, bear_gr, bear_em, bear_cx, 0.25, 0.14, 0.14, 0.085, 0.025)
    dcf_base = run_dcf(16.0, base_gr, base_em, base_cx, 0.22, 0.14, 0.14, 0.085, 0.025)
    dcf_bull = run_dcf(16.0, bull_gr, bull_em, bull_cx, 0.20, 0.14, 0.14, 0.085, 0.025)

    # 敏感性矩阵 (WACC x g)
    sens = {}
    for w in [0.075, 0.080, 0.085, 0.090, 0.095]:
        sens[f"{w*100:.1f}%"] = {f"{g*100:.1f}%": run_dcf(16.0, base_gr, base_em, base_cx, 0.22, 0.14, 0.14, w, g)["per_share"] for g in [0.020, 0.025, 0.030]}

    # 4. 2031E (T+5) 终局市值与 5 年年化 IRR（严格归母扣非口径，已扣减英杰晨晖 40.6% 少数股东份额！）
    t5_cases = [
        {"name": "保守终局", "desc": "光伏低迷+射频竞争加剧，2031E 营收 25 亿/归母扣非 4.8 亿", "rev_2031": 25.0, "np_2031": 4.80, "exit_pe": 20.0},
        {"name": "中性终局", "desc": "射频电源+开物真空泵放量+工业底盘稳健，2031E 营收 38 亿/归母扣非 8.5 亿", "rev_2031": 38.0, "np_2031": 8.50, "exit_pe": 25.0},
        {"name": "乐观终局", "desc": "对标AEIS+MKS成国产半导体电源+真空平台龙头，2031E 营收 52 亿/归母扣非 12.8 亿", "rev_2031": 52.0, "np_2031": 12.80, "exit_pe": 28.0},
    ]
    t5 = []
    for c in t5_cases:
        tm = c["np_2031"] * c["exit_pe"]
        tps = tm / SHARES_YI
        irr = (tps / PRICE) ** (1.0 / 5.0) - 1.0
        t5.append({
            **c,
            "term_mcap_yi": round(tm, 2),
            "term_ps": round(tps, 2),
            "irr_pct": round(irr * 100.0, 2),
            "buy_12": round(tps / (1.12 ** 5), 2),
            "buy_15": round(tps / (1.15 ** 5), 2),
        })

    out = {
        "version": "v2.0_PDF穿透校准",
        "as_of": "2026-12-25",
        "code": "300820.SZ",
        "name": "英杰电气",
        "price": PRICE,
        "shares_yi": round(SHARES_YI, 4),
        "mcap_yi": round(MCAP_YI, 2),
        "net_cash_strict_yi": round(NET_CASH_STRICT_YI, 2),
        "net_cash_with_fin_yi": round(NET_CASH_WITH_FIN_YI, 2),
        "chenhui_equity_pct": round(CHENHUI_EQUITY_RATIO * 100.0, 3),
        "deconcept_floor": {
            "floor_yi": round(deconcept_floor_yi, 2),
            "floor_ps": round(deconcept_floor_yi / SHARES_YI, 2),
            "implied_semi_option_yi": round(implied_semi_option_yi, 2),
            "implied_semi_option_pct": round(implied_semi_option_yi / MCAP_YI * 100.0, 2),
        },
        "sotp_2027e": {
            "bear_eq_yi": round(sotp_bear_eq, 2), "bear_ps": round(sotp_bear_eq / SHARES_YI, 2),
            "base_eq_yi": round(sotp_base_eq, 2), "base_ps": round(sotp_base_eq / SHARES_YI, 2),
            "base_upside_pct": round((sotp_base_eq / MCAP_YI - 1.0) * 100.0, 2),
            "bull_eq_yi": round(sotp_bull_eq, 2), "bull_ps": round(sotp_bull_eq / SHARES_YI, 2),
        },
        "dcf_parent_adj": {"bear": dcf_bear, "base": dcf_base, "bull": dcf_bull, "sensitivity": sens},
        "t5_2031e": t5,
    }
    OUT_JSON.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
