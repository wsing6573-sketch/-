#!/usr/bin/env python3
"""
航天彩虹（002389.SZ）v1.0 客观定量估值模型（2026-12-25 收盘基准）
模型方法论：
  - 当前连续 3 期扣非亏损（FY24 -0.07亿 / FY25 -0.65亿 / 9M26 -0.82亿）且连续 3 期 OCF 大额为负（合计 -10.57亿），
    不适用 10 年常规 FCFF DCF（易失真）；主锚采用“一业务一模型”分部加总（SOTP）+ 海外军用无人机 PS 重力锚
    + 去概念化减法题 + T+5（2031E）终局 IRR 统一标尺。
  - 严守全局铁律 #8：触发“低毛利拖累 + 连续扣非亏损 + OCF 持续大额为负”硬熔断 -> RED / 0% 仓位，
    不设左侧接飞刀买点；12%/15% IRR 买价上限仅作跨标的横向比价标尺。
"""
from __future__ import annotations
import json
from pathlib import Path

OUT_JSON = Path("/Users/xing/Projects/行业与个股研究/07_国防军工与航空航天/models/caihong_valuation_results.json")
OUT_JSON.parent.mkdir(parents=True, exist_ok=True)

PRICE = 17.34
SHARES_YI = 9.84916021  # 2026-09-30 总股本 984,916,021 股（无转债，流通 99.98%）
MCAP_YI = PRICE * SHARES_YI  # 170.78 亿元

# 2026Q3 资产负债表桥接（[Wind API实测]，单位：亿元）
CASH_YI = 11.0120          # 货币资金（由 FY24 18.10 亿大幅消耗至 11.01 亿）
TRADING_FIN_YI = 1.5078    # 交易性金融资产（推测含 688818 电科蓝天战配浮盈，待 PDF 核验）
ST_DEBT_YI = 8.0543        # 短期借款（由 FY24 2.41 亿飙升 3.3 倍！）
CUR_PORTION_YI = 0.2043    # 一年内到期的非流动负债
LEASE_NC_YI = 0.2052       # 长期租赁负债
MINORITY_EQ_YI = 1.6909    # 少数股东权益
GOODWILL_YI = 3.5750       # 商誉（FY24 4.26 亿 -> FY25 减值后 3.58 亿）

NET_CASH_STRICT_YI = CASH_YI - (ST_DEBT_YI + CUR_PORTION_YI + LEASE_NC_YI)         # +2.5482 亿（不含股票）
NET_CASH_EX_MINORITY_YI = NET_CASH_STRICT_YI - MINORITY_EQ_YI                      # +0.8573 亿（扣少数股东权益）
FIN_DISC_BASE_YI = TRADING_FIN_YI * 0.70                                           # 战配股票审慎折价 0.70x = +1.0555 亿
NET_CASH_BRIDGE_YI = NET_CASH_EX_MINORITY_YI + FIN_DISC_BASE_YI                    # +1.9128 亿

# 海外军用无人机龙头对照（2026-12-25 Wind 实测；USDCNY.EX = 6.7060 参照 2026-12-22 Wind 官方基准）
FX_USDCNY = 6.7060
OV_COMPS = {
    "AVAV.O": {"mcap_usd_yi": 68.80, "mcap_cny_yi": round(68.80 * FX_USDCNY, 1), "ps_ttm": 3.31, "pb_lf": 1.56, "fy28e_pe": 69.3},
    "KTOS.O": {"mcap_usd_yi": 63.27, "mcap_cny_yi": round(63.27 * FX_USDCNY, 1), "ps_ttm": 3.84, "pb_lf": 1.83, "fy28e_pe": 44.8},
}


def calc_t5(cases: list[dict]) -> list[dict]:
    out = []
    for c in cases:
        tm = c["np_2031"] * c["exit_pe"]
        tps = tm / SHARES_YI
        irr = (tps / PRICE) ** (1.0 / 5.0) - 1.0
        out.append({
            **c,
            "term_mcap_yi": round(tm, 2),
            "term_ps": round(tps, 2),
            "irr_pct": round(irr * 100.0, 2),
            "buy_12_benchmark": round(tps / (1.12 ** 5), 2),
            "buy_15_benchmark": round(tps / (1.15 ** 5), 2),
        })
    return out


def main():
    # 1. 去概念化纯传统底盘减法题（剔除 CH-7 隐身/CH-9 爆发及低空经济叙事，仅保留成熟 CH-4/CH-5 军贸+光学膜）
    #    - 成熟无人机及服务（年营收 20 亿 × 3.0x PS，锚定 AVAV/KTOS 3.3-3.8x 折价）= 60.0 亿
    #    - 光学膜（年营收 4.0 亿 × 1.2x PS）= 4.8 亿
    #    - 功能性聚酯薄膜（连续 3 期毛亏 -10% 至 -14%，按 0 清算处置净值计）= 0.0 亿
    #    - 严口径净现金及折价金融资产桥接 = +1.91 亿
    floor_ps_yi = 20.0 * 3.0 + 4.0 * 1.2 + 0.0 + NET_CASH_BRIDGE_YI   # 66.71 亿（¥6.77/股）
    floor_pe_yi = 1.8 * 22.0 + 4.0 * 1.2 + 0.0 + NET_CASH_BRIDGE_YI   # 46.31 亿（¥4.70/股，若按稳态扣非 1.8 亿 × 22x）

    # 2. 2027E 分部加总 SOTP（“一业务一模型”）
    #    基准假设：航空航天 2027E 营收 28.0 亿（vs FY25 21.65 亿），给 4.0x PS（略高于 AVAV/KTOS 3.3-3.8x，体现国防军贸 CH 品牌稀缺）= 112.0 亿
    sotp_bear_eq = 25.0 * 3.0 + 3.2 - 3.0 - GOODWILL_YI + NET_CASH_BRIDGE_YI  # 73.54 亿（扣聚酯膜继续失血与商誉全额减值）
    sotp_base_eq = 28.0 * 4.0 + 4.8 + 0.0 + NET_CASH_BRIDGE_YI                # 118.71 亿
    sotp_bull_eq = 33.0 * 5.0 + 6.4 + 2.0 + NET_CASH_BRIDGE_YI                # 175.31 亿

    # 3. 研发资本化“100% 费用化”压力测试（[Wind API实测] FY24/FY25 研发支出合计 vs 研发费用）
    rd_stress = {
        "FY2024": {"rd_total_yi": 5.1571, "rd_expensed_yi": 1.3122, "implied_cap_yi": round(5.1571 - 1.3122, 2),
                   "implied_cap_rate_pct": round((5.1571 - 1.3122) / 5.1571 * 100.0, 1),
                   "non_gaap_np_yi": -0.0724,
                   "adj_np_15tax_yi": round(-0.0724 - (5.1571 - 1.3122) * 0.85, 2)},
        "FY2025": {"rd_total_yi": 3.6868, "rd_expensed_yi": 1.5341, "implied_cap_yi": round(3.6868 - 1.5341, 2),
                   "implied_cap_rate_pct": round((3.6868 - 1.5341) / 3.6868 * 100.0, 1),
                   "non_gaap_np_yi": -0.6478,
                   "adj_np_15tax_yi": round(-0.6478 - (3.6868 - 1.5341) * 0.85, 2)},
        "H1FY2026": {"rd_total_yi": 0.9435, "rd_expensed_yi": 0.6359, "implied_cap_yi": round(0.9435 - 0.6359, 2),
                     "implied_cap_rate_pct": round((0.9435 - 0.6359) / 0.9435 * 100.0, 1),
                     "non_gaap_np_yi": -0.9982,
                     "adj_np_15tax_yi": round(-0.9982 - (0.9435 - 0.6359) * 0.85, 2)},
        "9MFY2026": {"rd_total_yi": 1.0507, "rd_expensed_yi": 1.0507, "implied_cap_yi": 0.0,
                     "implied_cap_rate_pct": 0.0,
                     "non_gaap_np_yi": -0.8160,
                     "adj_np_15tax_yi": -0.8160,
                     "note": "开发支出由 1H26 3.11 亿骤降至 Q3 1.70 亿，需 PDF 核验是否结转无形资产摊销"},
    }

    # 4. 2031E (T+5) 终局 IRR 统一标尺
    t5 = calc_t5([
        {"name": "保守终局", "desc": "膜业务出清慢、军贸受翼龙/土耳其挤压，2031E 营收 42 亿/扣非 2.0 亿", "rev_2031": 42.0, "np_2031": 2.0, "exit_pe": 22.0},
        {"name": "中性终局", "desc": "膜业务出清+CH-7/CH-9放量净利率修复至8.6%，2031E 营收 56 亿/扣非 4.8 亿", "rev_2031": 56.0, "np_2031": 4.8, "exit_pe": 26.0},
        {"name": "乐观终局", "desc": "斩获百亿级海外重型/隐身大单且全面剥离膜业务，2031E 营收 78 亿/扣非 8.5 亿", "rev_2031": 78.0, "np_2031": 8.5, "exit_pe": 30.0},
    ])

    out = {
        "version": "v1.0_Wind实测（待官方PDF附注穿透）",
        "as_of": "2026-12-25",
        "code": "002389.SZ",
        "name": "航天彩虹",
        "price": PRICE,
        "shares_yi": round(SHARES_YI, 4),
        "mcap_yi": round(MCAP_YI, 2),
        "signal": "RED",
        "conviction_0_100": 36,
        "target_position_pct": 0.0,
        "balance_sheet_bridge_q3": {
            "cash_yi": CASH_YI,
            "trading_fin_stock_yi": TRADING_FIN_YI,
            "st_debt_yi": ST_DEBT_YI,
            "cur_portion_yi": CUR_PORTION_YI,
            "lease_nc_yi": LEASE_NC_YI,
            "minority_eq_yi": MINORITY_EQ_YI,
            "goodwill_yi": GOODWILL_YI,
            "net_cash_strict_yi": round(NET_CASH_STRICT_YI, 2),
            "net_cash_ex_minority_yi": round(NET_CASH_EX_MINORITY_YI, 2),
            "fin_disc_70pct_yi": round(FIN_DISC_BASE_YI, 2),
            "net_cash_bridge_yi": round(NET_CASH_BRIDGE_YI, 2),
            "ar_plus_notes_yi": round(34.8587 + 2.4319, 2),
            "inventory_yi": 23.5347,
            "contract_liab_yi": 1.5632,
            "inv_covered_by_contract_pct": round(1.5632 / 23.5347 * 100.0, 2),
        },
        "overseas_comps": OV_COMPS,
        "rd_capitalization_stress": rd_stress,
        "deconcept_floor": {
            "floor_ps_yi": round(floor_ps_yi, 2),
            "floor_ps_per_share": round(floor_ps_yi / SHARES_YI, 2),
            "implied_option_yi": round(MCAP_YI - floor_ps_yi, 2),
            "implied_option_pct": round((MCAP_YI - floor_ps_yi) / MCAP_YI * 100.0, 2),
            "floor_pe_yi": round(floor_pe_yi, 2),
            "floor_pe_per_share": round(floor_pe_yi / SHARES_YI, 2),
        },
        "sotp_2027e": {
            "bear_eq_yi": round(sotp_bear_eq, 2), "bear_ps": round(sotp_bear_eq / SHARES_YI, 2), "bear_upside_pct": round((sotp_bear_eq / MCAP_YI - 1.0) * 100.0, 2),
            "base_eq_yi": round(sotp_base_eq, 2), "base_ps": round(sotp_base_eq / SHARES_YI, 2), "base_upside_pct": round((sotp_base_eq / MCAP_YI - 1.0) * 100.0, 2),
            "bull_eq_yi": round(sotp_bull_eq, 2), "bull_ps": round(sotp_bull_eq / SHARES_YI, 2), "bull_upside_pct": round((sotp_bull_eq / MCAP_YI - 1.0) * 100.0, 2),
        },
        "t5_2031e": t5,
    }
    OUT_JSON.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
