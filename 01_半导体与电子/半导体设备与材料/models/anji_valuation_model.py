#!/usr/bin/env python3
"""
安集科技（688019.SH）定量客观估值模型（2026-12-25 基准）
包含：
  1. 技术面 MA20 / MA60 / 5日均量精确计算（Wind 60交易日实测）
  2. 10年三阶段 FCFF DCF 模型（主业经营口径，严格剥离一次性公允价值变动损益）
  3. 分部加总 SOTP 模型（CMP抛光液 + 功能性湿电子化学品/电镀液 + 净现金与金融资产桥接）
  4. 2031E 终局市值与 5年年化 IRR / 安全买价反推
"""
from __future__ import annotations
import json
from pathlib import Path
import numpy as np

OUT_JSON = Path("/Users/xing/Projects/行业与个股研究/01_半导体与电子/半导体设备与材料/models/anji_valuation_results.json")

# 2026-12-25 Wind 实测基础数据
PRICE = 212.60
SHARES_YI = 2.28356543  # 228,356,543 股（可转债已全部转股清零）
MCAP_YI = 485.4860

# 60日收盘价序列（2026-09-28 ~ 2026-12-25，Wind 实测前复权）
CLOSES_60 = [
    214.9, 214.22, 211.0, 204.21, 201.4, 198.6, 198.12, 192.33, 184.9, 188.0,
    188.94, 189.32, 189.0, 180.0, 185.0, 178.5, 168.3, 174.72, 165.9, 158.0,
    184.66, 181.96, 207.0, 214.0, 205.7, 207.0, 211.34, 216.8, 214.8, 218.0,
    214.0, 216.3, 214.5, 219.45, 205.56, 206.92, 217.79, 195.86, 190.71, 228.85,
    246.01, 237.51, 240.1, 241.25, 236.1, 228.1, 241.29, 243.19, 246.62, 243.07,
    236.19, 241.0, 242.72, 238.91, 237.98, 237.96, 225.43, 222.0, 223.66, 212.6,
]
VOLS_5 = [3606137, 5059680, 4995991, 4088699, 4970861]

MA20 = float(np.mean(CLOSES_60[-20:]))
MA60 = float(np.mean(CLOSES_60))
VOL_MA5_WAN = float(np.mean(VOLS_5) / 1e4)

# 资产负债表桥接（2026Q3 Wind 实测，单位：亿元）
CASH_YI = 15.9197
TRADING_FIN_YI = 1.7895
OTHER_NONCUR_FIN_YI = 11.2626  # 产业链股权投资，基准按 0.75x 税后/流动性折价计入
DEBT_YI = 0.4493 + 3.6327  # 短借 4493万 + 长借 3.6327亿 = 4.0820 亿（应付债券已清零）

NET_CASH_STRICT_YI = CASH_YI + TRADING_FIN_YI - DEBT_YI  # 13.6272 亿
NET_CASH_WITH_FIN_YI = NET_CASH_STRICT_YI + OTHER_NONCUR_FIN_YI * 0.75  # 22.0742 亿


def run_dcf(rev_2026: float, growth_rates: list[float], ebit_margins: list[float], capex_pcts: list[float], nwc_pct_rev_chg: float, tax_rate: float, wacc: float, g: float, fin_disc: float = 0.75) -> dict:
    """10-year FCFF DCF (2027E-2036E)."""
    rev = rev_2026
    pv_fcff = 0.0
    fcff_list = []
    for t, (gr, em, cx_p) in enumerate(zip(growth_rates, ebit_margins, capex_pcts), start=1):
        prev_rev = rev
        rev = prev_rev * (1.0 + gr)
        ebit = rev * em
        nopat = ebit * (1.0 - tax_rate)
        da = rev * 0.045  # 折旧摊销约占营收 4.5%（轻资产混配+高毛利）
        capex = rev * cx_p
        dnwc = (rev - prev_rev) * nwc_pct_rev_chg  # 存货+应收净营运资本增加
        fcff = nopat + da - capex - dnwc
        pv = fcff / ((1.0 + wacc) ** t)
        pv_fcff += pv
        fcff_list.append({"year": 2026 + t, "rev": round(rev, 2), "nopat": round(nopat, 2), "fcff": round(fcff, 2)})

    tv = fcff_list[-1]["fcff"] * (1.0 + g) / (wacc - g)
    pv_tv = tv / ((1.0 + wacc) ** len(growth_rates))
    ev = pv_fcff + pv_tv
    eq_val = ev + NET_CASH_STRICT_YI + OTHER_NONCUR_FIN_YI * fin_disc
    return {
        "ev_yi": round(ev, 2),
        "eq_val_yi": round(eq_val, 2),
        "per_share": round(eq_val / SHARES_YI, 2),
        "fcff_2027": fcff_list[0]["fcff"],
        "fcff_2031": fcff_list[4]["fcff"],
        "fcff_2036": fcff_list[-1]["fcff"],
        "rev_2031": fcff_list[4]["rev"],
        "rev_2036": fcff_list[-1]["rev"],
    }


def main():
    # 三情景 DCF 参数（基于 2026E 营收 33.26 亿元，主业扣非口径）
    # Base: 27-31E 营收增速 26%, 24%, 20%, 16%, 13%; 32-36E 10%, 8%, 7%, 6%, 5%
    base_gr = [0.26, 0.24, 0.20, 0.16, 0.13, 0.10, 0.08, 0.07, 0.06, 0.05]
    base_em = [0.34, 0.345, 0.35, 0.35, 0.35, 0.345, 0.34, 0.335, 0.33, 0.33]
    base_cx = [0.11, 0.10, 0.09, 0.08, 0.07, 0.065, 0.06, 0.06, 0.055, 0.055]

    bear_gr = [0.18, 0.16, 0.13, 0.10, 0.08, 0.06, 0.05, 0.05, 0.04, 0.04]
    bear_em = [0.31, 0.305, 0.30, 0.295, 0.29, 0.29, 0.285, 0.285, 0.28, 0.28]
    bear_cx = [0.12, 0.11, 0.10, 0.09, 0.08, 0.07, 0.065, 0.065, 0.06, 0.06]

    bull_gr = [0.30, 0.28, 0.24, 0.20, 0.17, 0.14, 0.11, 0.09, 0.08, 0.06]
    bull_em = [0.35, 0.36, 0.365, 0.37, 0.37, 0.37, 0.365, 0.365, 0.36, 0.36]
    bull_cx = [0.10, 0.09, 0.085, 0.08, 0.07, 0.065, 0.06, 0.055, 0.055, 0.05]

    dcf_bear = run_dcf(33.26, bear_gr, bear_em, bear_cx, 0.28, 0.12, 0.085, 0.03, fin_disc=0.60)
    dcf_base = run_dcf(33.26, base_gr, base_em, base_cx, 0.25, 0.12, 0.085, 0.03, fin_disc=0.75)
    dcf_bull = run_dcf(33.26, bull_gr, bull_em, bull_cx, 0.22, 0.12, 0.085, 0.03, fin_disc=0.85)

    # DCF 敏感性矩阵 (WACC x g)
    sens = {}
    for w in [0.075, 0.080, 0.085, 0.090, 0.095]:
        sens[f"{w*100:.1f}%"] = {}
        for g in [0.025, 0.030, 0.035]:
            r = run_dcf(33.26, base_gr, base_em, base_cx, 0.25, 0.12, w, g, fin_disc=0.75)
            sens[f"{w*100:.1f}%"][f"{g*100:.1f}%"] = r["per_share"]

    # 2027E 扣非分部 SOTP（严格剥离一次性投资收益，按主业 2027E 扣非净利润 14.2 亿元拆解）
    # CMP抛光液 2027E 扣非净利 10.8 亿；功能性湿电子化学品 + 电镀液 2027E 扣非净利 3.4 亿
    sotp = {
        "bear": {"cmp": 9.2 * 25, "wet_ecp": 2.6 * 28, "bridge": NET_CASH_STRICT_YI + OTHER_NONCUR_FIN_YI * 0.60},
        "base": {"cmp": 10.8 * 32, "wet_ecp": 3.4 * 35, "bridge": NET_CASH_STRICT_YI + OTHER_NONCUR_FIN_YI * 0.75},
        "bull": {"cmp": 12.2 * 38, "wet_ecp": 4.3 * 42, "bridge": NET_CASH_STRICT_YI + OTHER_NONCUR_FIN_YI * 0.85},
    }
    for k, v in sotp.items():
        tot = v["cmp"] + v["wet_ecp"] + v["bridge"]
        v["total_yi"] = round(tot, 2)
        v["per_share"] = round(tot / SHARES_YI, 2)

    # 2031E 终局与 5年年化 IRR 反推（现价 212.60 元 / 市值 485.49 亿元）
    endgame = []
    for label, rev31, nm31, pe_exit in [
        ("保守终局（竞争加剧/增速放缓）", 62.0, 0.27, 22.0),
        ("中性终局（国内CMP液+湿化学品双龙头）", 82.0, 0.30, 26.0),
        ("乐观终局（电镀液放量+海外出海突破）", 108.0, 0.32, 30.0),
    ]:
        np31 = rev31 * nm31
        mv31 = np31 * pe_exit
        px31 = mv31 / SHARES_YI
        mult = mv31 / MCAP_YI
        irr = (mult ** (1 / 5.0) - 1.0) * 100.0
        buy_12 = px31 / (1.12 ** 5)
        buy_15 = px31 / (1.15 ** 5)
        endgame.append({
            "scenario": label,
            "rev_2031": rev31,
            "np_2031": round(np31, 2),
            "pe_exit": pe_exit,
            "mv_2031": round(mv31, 1),
            "px_2031": round(px31, 2),
            "mult_5y": round(mult, 2),
            "irr_5y_pct": round(irr, 1),
            "buy_max_12": round(buy_12, 2),
            "buy_max_15": round(buy_15, 2),
        })

    res = {
        "as_of": "2026-12-25",
        "price": PRICE,
        "shares_yi": SHARES_YI,
        "mcap_yi": MCAP_YI,
        "ma20": round(MA20, 2),
        "ma60": round(MA60, 2),
        "vol_ma5_wan": round(VOL_MA5_WAN, 2),
        "net_cash_strict_yi": round(NET_CASH_STRICT_YI, 2),
        "net_cash_with_fin_yi": round(NET_CASH_WITH_FIN_YI, 2),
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
