#!/usr/bin/env python3
"""
海通发展（603162.SH）干散货周期定位与定量客观估值模型（2026-12-25 基准）
严格遵循：
  1. 强周期反直觉估值纪律（拒用景气高点 BDI 3248 下的表观低 PE 喊便宜）
  2. PB-ROE 常态化估值锚 + P/NAV 船队重置价值检验
  3. 20 亿元定增潜在股本摊薄（强制采用完全稀释股本）
  4. 去高景气周期化稳态底盘测算（“去景气泡沫减法题”）
  5. 2031E（T+5）终局市值、5年纯股价 IRR & 含分红全回报 IRR，以及 12% / 15% 安全买价上限
"""
from __future__ import annotations
import json
from pathlib import Path

OUT_JSON = Path("/Users/xing/Projects/行业与个股研究/06_交通运输与航运/models/haitong_valuation_results.json")
OUT_JSON.parent.mkdir(parents=True, exist_ok=True)

# 2026-12-25 Wind 实测基础数据
PRICE = 9.98
SHARES_CUR_YI = 13.82681643       # 当前总股本 1,382,681,643 股
MCAP_CUR_YI = PRICE * SHARES_CUR_YI  # 137.99 亿元

# 定增完全稀释测算：2026年9月公告拟定增 ≤20 亿元，假设按基准价约 8.50 元发行（8折左右）
PLACEMENT_AMT_YI = 20.0
PLACEMENT_PRICE = 8.50
NEW_SHARES_YI = PLACEMENT_AMT_YI / PLACEMENT_PRICE  # ~2.3529 亿股 (+17.0% 摊薄)
SHARES_DILUTED_YI = SHARES_CUR_YI + NEW_SHARES_YI   # ~16.1798 亿股
MCAP_DILUTED_YI = PRICE * SHARES_DILUTED_YI         # ~161.47 亿元（按现价计入定增后完全稀释市值）

# 2026Q3 资产负债表核心科目（Wind 实测，单位：亿元）
EQUITY_2026Q3 = 51.407
FIXED_ASSETS_2026Q3 = 50.9122   # 自营船队账面净值（65艘干散+4重吊+3油船）
ROU_ASSETS_2026Q3 = 9.2624      # 使用权资产（长租船舶）
CASH_YI = 7.7970
TRADING_FIN_YI = 2.7685
BROAD_CASH_YI = CASH_YI + TRADING_FIN_YI  # 10.5655 亿元
DEBT_EX_LEASE_YI = 1.9216 + 7.6217 + 4.3368  # 短借+一年内到期(含1.92亿售后回租及3.56亿租赁重分类口径)+长借 = 13.8801 亿元
LEASE_LIAB_YI = 4.3635          # 经营性租赁负债（非流动）
LT_PAYABLES_LEASE_YI = 7.0747   # 2026Q3 长期应付款（非流动，2026H1 附注 48 实锤 100% 为船舶售后回租应付租赁款）
TOTAL_DEBT_YI = DEBT_EX_LEASE_YI + LEASE_LIAB_YI + LT_PAYABLES_LEASE_YI  # 25.3183 亿元（v2.0 PDF附注纠偏）
NET_DEBT_EX_LEASE_YI = DEBT_EX_LEASE_YI - BROAD_CASH_YI  # +3.3146 亿元（表观不含非流动租赁）
NET_DEBT_INCL_LEASE_YI = TOTAL_DEBT_YI - BROAD_CASH_YI   # +14.7528 亿元（真实广义净负债，较 v1.0 的 7.68 亿翻近一倍）


def main():
    # 1. PB-ROE 与 船队重置价值（P/NAV）锚定
    # 历史 ROE：FY21 39.0% / FY22 32.8% / FY23 5.1% / FY24 13.3% / FY25 10.3% / 9M26 TTM 20.1%
    # 跨周期常态化 ROE 锚定 12.5%，股权资本成本 Ke = 10.0%，永续 g = 2.0% -> 公允 PB = (ROE - g) / (Ke - g) = 1.31x
    # 考虑民营龙头高周转/船龄优势与 MPP 重吊船高毛利溢价，给予跨周期公允 PB 区间 1.4x - 1.7x
    # 计入定增 20 亿后，2026E 年末备考净资产 ≈ 51.41 + 3.0(Q4净利) + 20.0(定增) = 74.4 亿元（每股净资产 4.60 元）
    bv_2026e_no_place = 54.4
    bv_2026e_diluted = 74.4
    bps_cur = EQUITY_2026Q3 / SHARES_CUR_YI  # 3.72 元
    bps_diluted = bv_2026e_diluted / SHARES_DILUTED_YI  # 4.60 元

    # P/NAV 测算（假设高景气期二手船公允市价较账面固定资产 50.91 亿溢价 +20%，即船队增值 +10.2 亿）
    nav_cur_yi = EQUITY_2026Q3 + FIXED_ASSETS_2026Q3 * 0.20  # ~61.59 亿元
    p_nav_cur = MCAP_CUR_YI / nav_cur_yi  # ~2.24x（仍显著高于 1.0x 重置成本与全球同行！）

    # 2. 去高景气周期化稳态底盘测算（“去 BDI 3248 高景气泡沫减法题”）
    # 若 BDI 回归历史中枢（~1,500–1,800 点），以 550 万载重吨现有运力（不含定增新船）测算，
    # 稳态跨周期净利润约 6.0 亿元（对应稳态 ROE ~11%–12%），给予干散货同行常态估值 12x PE（约 1.32x PB）
    steady_np_yi = 6.0
    steady_floor_yi = steady_np_yi * 12.0  # 72.0 亿元（合当前股本 ¥5.21 / 股）
    implied_cycle_growth_premium_yi = MCAP_CUR_YI - steady_floor_yi  # 65.99 亿元（占市值 47.8%！）

    # 3. 买方去周期化 2027E 盈利校准（反卖方线性外推）
    # 卖方一致预期：2026E 11.19 亿 / 2027E 13.71 亿 / 2028E 16.09 亿（隐含 BDI 持续 3,000+ 且 20% ROE 常态化）
    # 买方跨周期校准 2027E（计入定增后 16.18 亿股）：
    #   - 悲观（BDI 回落至 1,400–1,600）：净利 6.0 亿 × 1.3x PB(或 12x) ≈ 95 亿（¥5.87）
    #   - 基准（BDI 温和回落至 2,000–2,300 + 运力扩张对冲）：净利 9.5 亿 × 12.5x PE ≈ 118.8 亿（¥7.34）
    #   - 乐观（BDI 维持 2,800–3,200 + MPP 重吊放量）：净利 13.5 亿 × 12.0x PE ≈ 162.0 亿（¥10.01）
    sotp_2027e = {
        "bear_eq_yi": 95.0,
        "bear_ps_diluted": round(95.0 / SHARES_DILUTED_YI, 2),
        "base_eq_yi": 118.75,
        "base_ps_diluted": round(118.75 / SHARES_DILUTED_YI, 2),
        "base_upside_pct": round(((118.75 / SHARES_DILUTED_YI) / PRICE - 1.0) * 100.0, 2),
        "bull_eq_yi": 162.0,
        "bull_ps_diluted": round(162.0 / SHARES_DILUTED_YI, 2),
    }

    # 4. T+5 (2031E) 终局市值与 5 年年化 IRR（强制采用定增完全稀释股本 16.18 亿股，分红率按常态 25% 计）
    # 逻辑：2031E 船队控制运力迈向 750–850 万 DWT（含定增 16 艘船及 MPP 重吊船），
    # 但在 2031E 必须回归跨周期常态盈利与 PB-ROE 退出倍数（不可给高点 PE！）
    t5_cases = [
        {
            "name": "保守终局",
            "desc": "干散货步入下行周期，BDI 回落至 1,400 点，定增船队低回报拖累 ROE 至 7%",
            "rev_2031": 62.0,
            "np_2031": 6.50,
            "exit_pe": 11.0,
            "avg_np_5y": 7.0,
            "payout": 0.25,
        },
        {
            "name": "中性终局",
            "desc": "西芒杜长运距托底 BDI 中枢 2,000 点，百船规模+重吊船实现稳态 12.5% ROE",
            "rev_2031": 90.0,
            "np_2031": 12.50,
            "exit_pe": 12.0,
            "avg_np_5y": 10.5,
            "payout": 0.25,
        },
        {
            "name": "乐观终局",
            "desc": "干散货超级周期延续 + MPP 重吊船高毛利爆发，稳态净利站上 18 亿",
            "rev_2031": 115.0,
            "np_2031": 18.00,
            "exit_pe": 13.0,
            "avg_np_5y": 14.5,
            "payout": 0.25,
        },
    ]
    t5_results = []
    for c in t5_cases:
        term_mcap = c["np_2031"] * c["exit_pe"]
        term_ps = term_mcap / SHARES_DILUTED_YI
        cum_div_ps = (c["avg_np_5y"] * c["payout"] * 5.0) / SHARES_DILUTED_YI
        total_val_ps = term_ps + cum_div_ps
        irr_price = (term_ps / PRICE) ** (1.0 / 5.0) - 1.0
        irr_total = (total_val_ps / PRICE) ** (1.0 / 5.0) - 1.0
        buy_12_total = total_val_ps / (1.12 ** 5)
        buy_15_total = total_val_ps / (1.15 ** 5)
        buy_12_price = term_ps / (1.12 ** 5)
        buy_15_price = term_ps / (1.15 ** 5)
        t5_results.append({
            **c,
            "term_mcap_yi": round(term_mcap, 2),
            "term_ps_diluted": round(term_ps, 2),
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
        "code": "603162.SH",
        "name": "海通发展",
        "price": PRICE,
        "shares_cur_yi": round(SHARES_CUR_YI, 4),
        "shares_diluted_yi": round(SHARES_DILUTED_YI, 4),
        "mcap_cur_yi": round(MCAP_CUR_YI, 2),
        "mcap_diluted_yi": round(MCAP_DILUTED_YI, 2),
        "pb_cur": round(PRICE / bps_cur, 2),
        "bps_cur": round(bps_cur, 2),
        "bps_2026e_diluted": round(bps_diluted, 2),
        "nav_cur_yi": round(nav_cur_yi, 2),
        "p_nav_cur": round(p_nav_cur, 2),
        "total_debt_incl_sale_leaseback_yi": round(TOTAL_DEBT_YI, 2),
        "lt_payables_lease_yi": round(LT_PAYABLES_LEASE_YI, 2),
        "net_debt_ex_lease_yi": round(NET_DEBT_EX_LEASE_YI, 2),
        "net_debt_incl_lease_yi": round(NET_DEBT_INCL_LEASE_YI, 2),
        "deconcept_floor": {
            "steady_np_yi": steady_np_yi,
            "floor_eq_yi": round(steady_floor_yi, 2),
            "floor_ps_cur": round(steady_floor_yi / SHARES_CUR_YI, 2),
            "implied_premium_yi": round(implied_cycle_growth_premium_yi, 2),
            "implied_premium_pct_mcap": round(implied_cycle_growth_premium_yi / MCAP_CUR_YI * 100.0, 2),
        },
        "sotp_2027e_diluted": sotp_2027e,
        "t5_2031e_diluted": t5_results,
    }
    OUT_JSON.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
