#!/usr/bin/env python3
"""
半导体设备与零部件 Top 5 定量客观估值模型总引擎（2026-12-25 基准，严格执行 v1.1 补丁框架）
覆盖：1. 中科飞测 (688361.SH)  2. 珂玛科技 (301611.SZ)  3. 英杰电气 (300820.SZ)
      4. 华峰测控 (688200.SH)  5. 长川科技 (300604.SZ)
"""
from __future__ import annotations
import json
from pathlib import Path

MODELS_DIR = Path("/Users/xing/Projects/行业与个股研究/01_半导体与电子/半导体设备与材料/models")
MODELS_DIR.mkdir(parents=True, exist_ok=True)


def calc_t5(price: float, shares_diluted_yi: float, cases: list[dict]) -> list[dict]:
    res = []
    for c in cases:
        term_mcap = c["np_2031"] * c["exit_pe"]
        term_ps = term_mcap / shares_diluted_yi
        irr = (term_ps / price) ** (1.0 / 5.0) - 1.0
        buy_12 = term_ps / (1.12 ** 5)
        buy_15 = term_ps / (1.15 ** 5)
        res.append({
            **c,
            "term_mcap_yi": round(term_mcap, 2),
            "term_ps": round(term_ps, 2),
            "irr_pct": round(irr * 100.0, 2),
            "buy_12": round(buy_12, 2),
            "buy_15": round(buy_15, 2),
        })
    return res


def run_dcf(rev0: float, grs: list[float], ems: list[float], cxs: list[float], da_p: float, nwc_p: float, tax: float, wacc: float, g: float, net_cash: float, shares: float) -> dict:
    rev = rev0
    pv_sum = 0.0
    last_fcff = 0.0
    for t, (gr, em, cx) in enumerate(zip(grs, ems, cxs), start=1):
        prev = rev
        rev = prev * (1.0 + gr)
        nopat = rev * em * (1.0 - tax)
        fcff = nopat + rev * da_p - rev * cx - (rev - prev) * nwc_p
        pv_sum += fcff / ((1.0 + wacc) ** t)
        last_fcff = fcff
    tv = last_fcff * (1.0 + g) / (wacc - g)
    ev = pv_sum + tv / ((1.0 + wacc) ** len(grs))
    eq = ev + net_cash
    return {"ev_yi": round(ev, 2), "eq_yi": round(eq, 2), "ps": round(eq / shares, 2)}


def model_zkfc() -> dict:
    # 1. 中科飞测 (688361.SH) - v2.0 PDF穿透版
    price, shares = 262.94, 3.520517
    mcap = price * shares  # 925.68 亿
    # 净现金：货币15.50 + 理财3.39 - (短借2.77 + 一年内3.13 + 长借2.77) = +10.22 亿
    net_cash = 15.5009 + 3.3851 - (2.7655 + 3.1293 + 2.7743)
    # 补丁1：WFE 量检测物理天花板 + 合同负债(14.30亿/+153%)18个月确收还原 + 新凯来双寡头去溢价
    # 中国大陆前道量检测市场约 400-450 亿元/年，新凯来全谱系入局后，中科飞测 2031E 合理终局市占率下修至 20%-25%（对应营收 85-105 亿）
    # 2027E 远期 P/S 锚：按买方校准 2027E 营收 44 亿 × 12x-15x PS（成熟期降维）= 528-660 亿（¥150-¥187）
    t5 = calc_t5(price, shares, [
        {"name": "保守终局", "desc": "新凯来挤压明场/暗场份额，2031E 营收 70 亿/净利率 20%", "rev_2031": 70.0, "np_2031": 14.0, "exit_pe": 25.0},
        {"name": "中性终局", "desc": "与新凯来形成双寡头，2031E 营收 95 亿/净利率 24%", "rev_2031": 95.0, "np_2031": 22.8, "exit_pe": 28.0},
        {"name": "乐观终局", "desc": "高端明场/套刻突破且份额超预期，2031E 营收 120 亿/净利率 27%", "rev_2031": 120.0, "np_2031": 32.4, "exit_pe": 30.0},
    ])
    # 去概念化底盘：成熟无图形/三维形貌/量测底盘 2027E 约 30 亿营收 × 稳态 22% 净利率 × 28x + 净现金 = ~195 亿（¥55.4）
    floor_eq = 30.0 * 0.22 * 28.0 + net_cash
    return {
        "code": "688361.SH", "name": "中科飞测", "version": "v2.0", "price": price, "shares_diluted_yi": round(shares, 4),
        "mcap_yi": round(mcap, 2), "net_cash_yi": round(net_cash, 2),
        "forward_ps_2027e_base_yi": round(44.0 * 14.0 + net_cash, 2),
        "forward_ps_2027e_base_ps": round((44.0 * 14.0 + net_cash) / shares, 2),
        "deconcept_floor_yi": round(floor_eq, 2), "deconcept_floor_ps": round(floor_eq / shares, 2),
        "implied_option_pct": round((mcap - floor_eq) / mcap * 100.0, 2),
        "t5_2031e": t5,
    }


def model_kema() -> dict:
    # 2. 珂玛科技 (301611.SZ) - v1.0
    # 股本完全稀释：当前 4.3600 亿股 + 7.10 亿珂玛转债潜在转股（按 ~65 元估算约 +0.11 亿股）+ 拟发行股份收购沈阳晶润（暂保守按 +5% 约 +0.22 亿股预留）≈ 4.69 亿股
    price, shares_cur, shares_dil = 64.18, 4.3600, 4.6900
    mcap_cur = price * shares_cur
    mcap_dil = price * shares_dil
    # 净现金：货币4.41 + 理财4.32 - (短借0.90 + 一年内0.52 + 长借1.57 + 应付债券7.10) = -1.36 亿（若转债转股则净现金 +5.74 亿）
    net_cash_ex_cb = 4.4114 + 4.3198 - (0.8982 + 0.5208 + 1.5680)
    # DCF (10年，以 2026E 营收 13.0 亿为起点，考虑毛利率由 58% 回归 44%-46% 新常态)
    dcf_base = run_dcf(13.0, [0.35, 0.30, 0.24, 0.18, 0.14, 0.10, 0.08, 0.07, 0.06, 0.05],
                       [0.24, 0.25, 0.26, 0.26, 0.26, 0.25, 0.25, 0.24, 0.24, 0.24],
                       [0.14, 0.12, 0.10, 0.09, 0.08, 0.07, 0.06, 0.06, 0.05, 0.05],
                       0.06, 0.25, 0.15, 0.09, 0.03, net_cash_ex_cb, shares_dil)
    # 去概念化底盘（剔除 12 寸 ESC 爆发与并购，按陶瓷加热器+结构件 2027E 3.2 亿扣非 × 28x + 净现金 = ~95.3 亿 / ¥20.3）
    floor_eq = 3.2 * 28.0 + net_cash_ex_cb
    t5 = calc_t5(price, shares_dil, [
        {"name": "保守终局", "desc": "陶瓷加热器价格战延续、12寸ESC放量慢，2031E 营收 28 亿/净利 5.6 亿", "rev_2031": 28.0, "np_2031": 5.6, "exit_pe": 22.0},
        {"name": "中性终局", "desc": "加热器稳健+12寸ESC与石英协同放量，2031E 营收 42 亿/净利 9.6 亿", "rev_2031": 42.0, "np_2031": 9.6, "exit_pe": 26.0},
        {"name": "乐观终局", "desc": "成为中国版NGK/日本特殊陶业，2031E 营收 56 亿/净利 14.0 亿", "rev_2031": 56.0, "np_2031": 14.0, "exit_pe": 28.0},
    ])
    return {
        "code": "301611.SZ", "name": "珂玛科技", "version": "v1.0", "price": price, "shares_diluted_yi": shares_dil,
        "mcap_yi": round(mcap_cur, 2), "mcap_diluted_yi": round(mcap_dil, 2), "net_cash_ex_cb_yi": round(net_cash_ex_cb, 2),
        "dcf_base": dcf_base, "deconcept_floor_yi": round(floor_eq, 2), "deconcept_floor_ps": round(floor_eq / shares_dil, 2),
        "implied_option_pct": round((mcap_dil - floor_eq) / mcap_dil * 100.0, 2),
        "lockup_warning": "2027-08-16 首发原股东解禁 2.894 亿股（占当前总股本 66.4%）",
        "t5_2031e": t5,
    }


def model_yingjie() -> dict:
    # 3. 英杰电气 (300820.SZ) - v1.0
    price, shares = 50.42, 2.222041
    mcap = price * shares  # 112.04 亿
    # 严口径净现金：货币6.99 + 理财9.11 - 0.046(一年内) = 16.05 亿（占市值 14.3%！）
    net_cash = 6.9932 + 9.1058 - 0.0457
    # 去光伏底盘减法题 + 2027E SOTP：
    #   传统工业/光伏/充电桩电源（假设光伏彻底出清后稳态 1.5 亿扣非 × 14x = 21.0 亿）
    #   + 半导体射频电源与电子材料电源（2027E 营收 7.5 亿 × 32% 净利率 = 2.4 亿 × 32x = 76.8 亿）
    #   + 严口径净现金 16.05 亿 = 113.85 亿（¥51.24）
    sotp_base_eq = 1.5 * 14.0 + 2.4 * 32.0 + net_cash
    sotp_bear_eq = 1.0 * 12.0 + 1.6 * 25.0 + net_cash
    sotp_bull_eq = 1.8 * 15.0 + 3.2 * 35.0 + net_cash
    # 纯传统底盘（不含射频电源高成长）= 21.0 + 16.05 = 37.05 亿 -> 隐含给半导体射频电源定价 = 112.04 - 37.05 = 75.0 亿
    floor_eq = 21.0 + net_cash
    dcf_base = run_dcf(15.5, [0.24, 0.20, 0.16, 0.14, 0.12, 0.09, 0.07, 0.06, 0.05, 0.04],
                       [0.21, 0.23, 0.24, 0.25, 0.25, 0.25, 0.24, 0.24, 0.24, 0.24],
                       [0.05, 0.05, 0.045, 0.045, 0.04, 0.04, 0.04, 0.035, 0.035, 0.035],
                       0.035, 0.22, 0.14, 0.085, 0.025, net_cash, shares)
    t5 = calc_t5(price, shares, [
        {"name": "保守终局", "desc": "光伏持续拖累+射频放量慢，2031E 营收 24 亿/扣非 4.8 亿", "rev_2031": 24.0, "np_2031": 4.8, "exit_pe": 20.0},
        {"name": "中性终局", "desc": "光伏企稳+射频电源国产替代至20%份额，2031E 营收 34 亿/扣非 8.2 亿", "rev_2031": 34.0, "np_2031": 8.2, "exit_pe": 24.0},
        {"name": "乐观终局", "desc": "对标AEIS成国产射频电源平台龙头，2031E 营收 45 亿/扣非 12.2 亿", "rev_2031": 45.0, "np_2031": 12.2, "exit_pe": 28.0},
    ])
    return {
        "code": "300820.SZ", "name": "英杰电气", "version": "v1.0", "price": price, "shares_diluted_yi": round(shares, 4),
        "mcap_yi": round(mcap, 2), "net_cash_yi": round(net_cash, 2),
        "sotp_2027e": {"bear_ps": round(sotp_bear_eq / shares, 2), "base_eq_yi": round(sotp_base_eq, 2), "base_ps": round(sotp_base_eq / shares, 2), "bull_ps": round(sotp_bull_eq / shares, 2)},
        "dcf_base": dcf_base, "deconcept_floor_yi": round(floor_eq, 2), "deconcept_floor_ps": round(floor_eq / shares, 2),
        "implied_rf_option_yi": round(mcap - floor_eq, 2),
        "t5_2031e": t5,
    }


def model_huafeng() -> dict:
    # 4. 华峰测控 (688200.SH) - v1.0
    # 完全稀释股本：当前 2.0112 亿股 + 6.90 亿应付债券（可转债，按转股价估算约 +0.032 亿股）≈ 2.043 亿股
    price, shares_cur, shares_dil = 220.74, 2.0112, 2.0430
    mcap_cur = price * shares_cur
    # 净现金（转债转股口径）：货币26.49 + 理财1.27 - 0.08(一年内) = +27.68 亿
    net_cash_ex_cb = 26.4925 + 1.2657 - 0.0775
    # 买方校准 2026E 扣非 7.2 亿（剔除 9M26 1.45 亿非经！），2027E 扣非 10.5 亿（略低于卖方 12.38 亿）
    # SOTP：模拟/数模测试机底盘 7.5 亿 × 28x + STS8600 SoC测试机 3.0 亿 × 36x + 净现金 27.68 亿 = 345.7 亿（¥169.2）
    sotp_base_eq = 7.5 * 28.0 + 3.0 * 36.0 + net_cash_ex_cb
    floor_eq = 7.5 * 26.0 + net_cash_ex_cb  # 纯模拟测试机底盘 222.7 亿（¥109.0）
    dcf_base = run_dcf(19.5, [0.35, 0.28, 0.22, 0.16, 0.12, 0.09, 0.08, 0.07, 0.06, 0.05],
                       [0.42, 0.43, 0.43, 0.43, 0.42, 0.42, 0.41, 0.41, 0.40, 0.40],
                       [0.05, 0.045, 0.04, 0.04, 0.035, 0.035, 0.035, 0.03, 0.03, 0.03],
                       0.03, 0.25, 0.12, 0.085, 0.03, net_cash_ex_cb, shares_dil)
    t5 = calc_t5(price, shares_dil, [
        {"name": "保守终局", "desc": "STS8600进展慢于预期，仅守模拟测试盘，2031E 营收 36 亿/扣非 13.0 亿", "rev_2031": 36.0, "np_2031": 13.0, "exit_pe": 24.0},
        {"name": "中性终局", "desc": "模拟稳健+STS8600在SoC/AI放量，2031E 营收 54 亿/扣非 20.5 亿", "rev_2031": 54.0, "np_2031": 20.5, "exit_pe": 26.0},
        {"name": "乐观终局", "desc": "成为中国版泰瑞达/爱德万，2031E 营收 72 亿/扣非 28.0 亿", "rev_2031": 72.0, "np_2031": 28.0, "exit_pe": 30.0},
    ])
    return {
        "code": "688200.SH", "name": "华峰测控", "version": "v1.0", "price": price, "shares_diluted_yi": shares_dil,
        "mcap_yi": round(mcap_cur, 2), "net_cash_ex_cb_yi": round(net_cash_ex_cb, 2),
        "sotp_2027e_base_yi": round(sotp_base_eq, 2), "sotp_2027e_base_ps": round(sotp_base_eq / shares_dil, 2),
        "dcf_base": dcf_base, "deconcept_floor_yi": round(floor_eq, 2), "deconcept_floor_ps": round(floor_eq / shares_dil, 2),
        "implied_soc_option_yi": round(mcap_cur - floor_eq, 2),
        "t5_2031e": t5,
    }


def model_changchuan() -> dict:
    # 5. 长川科技 (300604.SZ) - v1.0
    price, shares = 176.94, 6.489355
    mcap = price * shares  # 1,148.23 亿
    # 净现金：货币52.13 - (短借7.60 + 一年内5.13 + 长借15.81) = +23.59 亿
    net_cash = 52.1344 - (7.6011 + 5.1308 + 15.8120)
    # 补丁2+反高景气线性外推：
    #   卖方一致预期 2027E 37.43 亿 / 2028E 52.41 亿（高度线性外推！）
    #   买方去周期校准 + 扣回开发支出资本化（4.89 亿余额，假设年新增资本化净额 ~1.5 亿）：
    #   2027E 买方校准真实扣非 31.0 亿（测试机 23.0 亿 × 28x + 分选机/其他 8.0 亿 × 18x + 净现金 23.6 亿 = 811.6 亿 / ¥125.1）
    sotp_base_eq = 23.0 * 28.0 + 8.0 * 18.0 + net_cash
    floor_eq = 18.0 * 22.0 + net_cash  # 去封测高景气稳态底盘 ~419.6 亿（¥64.7）
    dcf_base = run_dcf(82.0, [0.30, 0.22, 0.16, 0.12, 0.10, 0.08, 0.07, 0.06, 0.05, 0.04],
                       [0.30, 0.30, 0.29, 0.28, 0.28, 0.27, 0.27, 0.26, 0.26, 0.26],
                       [0.08, 0.07, 0.06, 0.055, 0.05, 0.05, 0.045, 0.045, 0.04, 0.04],
                       0.04, 0.32, 0.13, 0.09, 0.03, net_cash, shares)
    t5 = calc_t5(price, shares, [
        {"name": "保守终局", "desc": "封测周期回落+61.8亿高存货计提跌价，2031E 营收 125 亿/扣非 27.5 亿", "rev_2031": 125.0, "np_2031": 27.5, "exit_pe": 20.0},
        {"name": "中性终局", "desc": "数字/存储测试机国产替代至主导，2031E 营收 185 亿/扣非 46.5 亿", "rev_2031": 185.0, "np_2031": 46.5, "exit_pe": 24.0},
        {"name": "乐观终局", "desc": "成为亚洲级ATE综合巨头，2031E 营收 240 亿/扣非 64.0 亿", "rev_2031": 240.0, "np_2031": 64.0, "exit_pe": 28.0},
    ])
    return {
        "code": "300604.SZ", "name": "长川科技", "version": "v1.0", "price": price, "shares_diluted_yi": round(shares, 4),
        "mcap_yi": round(mcap, 2), "net_cash_yi": round(net_cash, 2),
        "sotp_2027e_base_yi": round(sotp_base_eq, 2), "sotp_2027e_base_ps": round(sotp_base_eq / shares, 2),
        "dcf_base": dcf_base, "deconcept_floor_yi": round(floor_eq, 2), "deconcept_floor_ps": round(floor_eq / shares, 2),
        "t5_2031e": t5,
    }


def main():
    all_res = {
        "zkfc": model_zkfc(),
        "kema": model_kema(),
        "yingjie": model_yingjie(),
        "huafeng": model_huafeng(),
        "changchuan": model_changchuan(),
    }
    for k, v in all_res.items():
        (MODELS_DIR / f"{k}_valuation_results.json").write_text(json.dumps(v, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(all_res, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
