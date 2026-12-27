#!/usr/bin/env python3
"""
鼎龙股份 (300054.SZ) "一业务一模型" 分部估值模型 v2.0 (SOTP v2.0)

核心设计原则（2026-12-22 基准）：
  1. 严格按各业务生命周期、资本密度、可预测性与可比锚匹配专属模型：
     - 1. CMP 抛光垫：10年三阶段 DCF（高粘性现金牛、Opex复购、高ROE）
     - 2. CMP 抛光液 & 清洗液：2027E PE / PEG（对标安集科技 688019.SH：35.1x）
     - 3. 显示 OLED 材料：跨周期标准化 PE（对标莱特/奥来德/八亿时空：22.2x-23.6x）
     - 4. 高端晶圆光刻胶 (KrF/ArF) + 先进封装胶：rNPV 概率加权终局利润折现
     - 5. 锂电功能辅材（皓飞新材 70%）：周期中性 PE（对标天赐/新宙邦/回天/天奈：7.8x-17.4x，严格70%归母权益）
     - 6. 传统打印耗材上游 + 联营股权：上游低倍数 PE + 联营账面净资产 (PB = 1.0x)
  2. 资产负债表桥接（严禁重复扣减）：
     - 因皓飞新材已严格按 70% 归母权益估值，桥接端不再重复扣除皓飞少数股东权益
     - 股本统一采用完全稀释股本（基础 9.5489亿 + 鼎龙转债 123255 潜在 0.3205亿 = 9.8693亿股）
     - 负债端剔除应付债券（鼎龙转债 9.16亿），避免重复扣除
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, Any

# ==============================================================================
# 0. 基础事实锚（2026-12-22 Wind API + 2026Q3 官方 PDF 实测）
# ==============================================================================
PRICE_NOW = 58.75                  # 2026-12-22 收盘价 (元/股)
SHARES_BASIC = 9.54887254          # 基础总股本 (亿股)
CB_REMAINING_YI = 9.0949           # 鼎龙转债剩余面值 (亿元)
CB_CONV_PRICE = 28.38              # 鼎龙转债转股价 (元/股)
SHARES_CB_NEW = CB_REMAINING_YI / CB_CONV_PRICE  # 潜在转股股数 (亿股) = 0.320469
SHARES_DILUTED = SHARES_BASIC + SHARES_CB_NEW    # 完全稀释股本 (亿股) = 9.869341
MCAP_BASIC = PRICE_NOW * SHARES_BASIC            # 560.97 亿
MCAP_DILUTED = PRICE_NOW * SHARES_DILUTED        # 579.82 亿

# 资产负债表净现金桥接 (亿元, 2026Q3 末 PDF 实测口径)
BROAD_CASH = 14.40                 # 货币资金 13.22 + 交易性金融资产/理财估算 1.18 (与外部模型一致)
DEBT_EX_CB = 14.74                 # 短期借款 1.74 + 一年内到期非流动负债 6.28 + 长期借款 6.72 (不含转债 9.16)
NET_CASH_BRIDGE = BROAD_CASH - DEBT_EX_CB  # -0.34 亿元


# ==============================================================================
# 1. 模型一：CMP 抛光垫 10年三阶段 DCF (2027E-2036E)
# ==============================================================================
def calc_cmp_pad_dcf(
    rev_2026e: float,
    g_stage1: list[float],   # 2027-2031E 营收增速 (5年)
    g_stage2: list[float],   # 2032-2036E 营收增速 (5年)
    ebit_margin_start: float,
    ebit_margin_end: float,
    tax_rate: float,
    da_pct: float,
    capex_pct_start: float,
    capex_pct_end: float,
    nwc_pct_of_drev: float,
    wacc: float,
    term_g: float,
) -> Dict[str, float]:
    rev = rev_2026e
    growths = g_stage1 + g_stage2
    n = len(growths)
    pv_fcff = 0.0
    last_fcff = 0.0
    for t, g in enumerate(growths, start=1):
        prev_rev = rev
        rev = rev * (1.0 + g)
        frac = (t - 1) / (n - 1)
        ebit_m = ebit_margin_start + (ebit_margin_end - ebit_margin_start) * frac
        capex_p = capex_pct_start + (capex_pct_end - capex_pct_start) * frac
        nopat = rev * ebit_m * (1.0 - tax_rate)
        da = rev * da_pct
        capex = rev * capex_p
        dnwc = (rev - prev_rev) * nwc_pct_of_drev
        fcff = nopat + da - capex - dnwc
        pv_fcff += fcff / ((1.0 + wacc) ** t)
        last_fcff = fcff

    tv = last_fcff * (1.0 + term_g) / (wacc - term_g)
    pv_tv = tv / ((1.0 + wacc) ** n)
    return {
        "rev_2031e": rev_2026e * (1 + g_stage1[0]) * (1 + g_stage1[1]) * (1 + g_stage1[2]) * (1 + g_stage1[3]) * (1 + g_stage1[4]),
        "rev_2036e": rev,
        "pv_fcff": pv_fcff,
        "pv_tv": pv_tv,
        "ev": pv_fcff + pv_tv,
    }


# ==============================================================================
# 2. 模型四：高端光刻胶 (KrF / ArF) + 先进封装胶 rNPV 概率加权终局利润折现
# ==============================================================================
def calc_rnpv_option(
    rev_target: float,      # 目标年 (如 2030E/2031E) 满产情景营收 (亿元)
    net_margin: float,      # 稳态净利率
    exit_pe: float,         # 稳态 PE
    pos: float,             # 商业化放量成功概率 (PoS)
    years: float,           # 折现年数
    discount_rate: float,   # 折现率 (高于成熟业务，反映验证不确定性)
) -> float:
    terminal_val = rev_target * net_margin * exit_pe
    return terminal_val * pos / ((1.0 + discount_rate) ** years)


# ==============================================================================
# 3. 三情景完整 SOTP 汇总
# ==============================================================================
def run_scenario(name: str, cfg: Dict[str, Any]) -> Dict[str, Any]:
    # 1) CMP 抛光垫 (DCF) — 9M26 实测 11.36亿 (+42.93%)，2026E 估算约 15.6亿
    pad = calc_cmp_pad_dcf(**cfg["pad_dcf"])
    val_pad = pad["ev"]

    # 2) CMP 抛光液 & 清洗液 (2027E PE) — 对标安集科技 35.1x (Wind实测)
    val_slurry = cfg["slurry_np27"] * cfg["slurry_pe"]

    # 3) 显示 OLED 材料 (跨周期标准化 PE) — 对标莱特23.6x / 奥来德22.6x / 八亿时空22.2x
    val_oled = cfg["oled_norm_np"] * cfg["oled_pe"]

    # 4) 光刻胶 (KrF + ArF) + 先进封装胶 (rNPV)
    val_krf = calc_rnpv_option(**cfg["krf_rnpv"])
    val_arf = calc_rnpv_option(**cfg["arf_rnpv"])
    val_advpkg = calc_rnpv_option(**cfg["advpkg_rnpv"])
    val_pr_total = val_krf + val_arf + val_advpkg - cfg["pr_drag_pv"]

    # 5) 锂电辅材皓飞新材 70% 归母权益 (周期中性 PE，对标天赐7.8x/新宙邦13.7x/回天14.6x/天奈17.4x)
    haofei_attr_np27 = cfg["haofei_100_np27"] * 0.70
    val_haofei_70 = haofei_attr_np27 * cfg["haofei_pe"]

    # 6) 传统打印耗材上游 (低PE) + 出表联营股权 (PB = 1.0x 账面价值 6.92亿，打折计入)
    val_trad_upstream = cfg["trad_upstream_np27"] * cfg["trad_pe"]
    val_associates = cfg["associates_bv"] * cfg["associates_pb"]

    # 企业/业务分部合计 + 资产负债表净现金桥接 (不再重复扣少数股东权益)
    sum_segments = (
        val_pad
        + val_slurry
        + val_oled
        + val_pr_total
        + val_haofei_70
        + val_trad_upstream
        + val_associates
    )
    eq_val = sum_segments + NET_CASH_BRIDGE
    per_share = eq_val / SHARES_DILUTED
    upside = (per_share / PRICE_NOW - 1.0) * 100.0

    return {
        "scenario": name,
        "pad_dcf": val_pad,
        "pad_detail": pad,
        "slurry_pe_val": val_slurry,
        "oled_pe_val": val_oled,
        "krf_rnpv": val_krf,
        "arf_rnpv": val_arf,
        "advpkg_rnpv": val_advpkg,
        "pr_drag_pv": -cfg["pr_drag_pv"],
        "pr_total": val_pr_total,
        "haofei_attr_np27": haofei_attr_np27,
        "haofei_70_val": val_haofei_70,
        "trad_upstream_val": val_trad_upstream,
        "associates_val": val_associates,
        "sum_segments": sum_segments,
        "net_cash_bridge": NET_CASH_BRIDGE,
        "equity_value": eq_val,
        "per_share_diluted": per_share,
        "upside_vs_now_pct": upside,
    }


SCENARIOS: Dict[str, Dict[str, Any]] = {
    "Bear (悲观)": {
        "pad_dcf": dict(
            rev_2026e=15.3,
            g_stage1=[0.18, 0.14, 0.11, 0.08, 0.06],
            g_stage2=[0.05, 0.04, 0.035, 0.03, 0.025],
            ebit_margin_start=0.40, ebit_margin_end=0.38,
            tax_rate=0.15, da_pct=0.05,
            capex_pct_start=0.10, capex_pct_end=0.05,
            nwc_pct_of_drev=0.12, wacc=0.095, term_g=0.025,
        ),
        "slurry_np27": 1.60, "slurry_pe": 28.0,
        "oled_norm_np": 1.60, "oled_pe": 20.0,
        "krf_rnpv": dict(rev_target=4.0, net_margin=0.22, exit_pe=25.0, pos=0.55, years=4.0, discount_rate=0.13),
        "arf_rnpv": dict(rev_target=3.0, net_margin=0.25, exit_pe=28.0, pos=0.20, years=5.0, discount_rate=0.14),
        "advpkg_rnpv": dict(rev_target=2.5, net_margin=0.20, exit_pe=25.0, pos=0.45, years=4.0, discount_rate=0.12),
        "pr_drag_pv": 4.0,
        "haofei_100_np27": 1.30, "haofei_pe": 10.0,
        "trad_upstream_np27": 1.20, "trad_pe": 8.0,
        "associates_bv": 6.92, "associates_pb": 0.8,
    },
    "Base (基准)": {
        "pad_dcf": dict(
            rev_2026e=15.6,
            g_stage1=[0.24, 0.20, 0.16, 0.13, 0.10],
            g_stage2=[0.08, 0.06, 0.05, 0.04, 0.03],
            ebit_margin_start=0.43, ebit_margin_end=0.45,
            tax_rate=0.15, da_pct=0.05,
            capex_pct_start=0.09, capex_pct_end=0.045,
            nwc_pct_of_drev=0.12, wacc=0.085, term_g=0.030,
        ),
        "slurry_np27": 2.10, "slurry_pe": 36.0,     # 锚定安集 35.1x，考虑自产粒子>80%与+64%高增
        "oled_norm_np": 2.00, "oled_pe": 24.0,      # 锚定莱特23.6x/奥来德22.6x/八亿22.2x
        "krf_rnpv": dict(rev_target=7.5, net_margin=0.26, exit_pe=28.0, pos=0.70, years=4.0, discount_rate=0.12),
        "arf_rnpv": dict(rev_target=6.0, net_margin=0.28, exit_pe=30.0, pos=0.40, years=5.0, discount_rate=0.13),
        "advpkg_rnpv": dict(rev_target=4.5, net_margin=0.24, exit_pe=26.0, pos=0.65, years=4.0, discount_rate=0.11),
        "pr_drag_pv": 3.0,                          # 300吨产线早期折旧与未分摊研发拖拽现值
        "haofei_100_np27": 1.80, "haofei_pe": 14.0, # 锚定天赐7.8x/新宙邦13.7x/回天14.6x/天奈17.4x
        "trad_upstream_np27": 1.30, "trad_pe": 10.0,
        "associates_bv": 6.92, "associates_pb": 1.0,
    },
    "Bull (乐观)": {
        "pad_dcf": dict(
            rev_2026e=15.9,
            g_stage1=[0.28, 0.24, 0.20, 0.16, 0.13],
            g_stage2=[0.10, 0.08, 0.06, 0.05, 0.035],
            ebit_margin_start=0.45, ebit_margin_end=0.48,
            tax_rate=0.15, da_pct=0.05,
            capex_pct_start=0.08, capex_pct_end=0.04,
            nwc_pct_of_drev=0.12, wacc=0.080, term_g=0.032,
        ),
        "slurry_np27": 2.60, "slurry_pe": 42.0,
        "oled_norm_np": 2.40, "oled_pe": 28.0,
        "krf_rnpv": dict(rev_target=11.0, net_margin=0.28, exit_pe=30.0, pos=0.85, years=4.0, discount_rate=0.11),
        "arf_rnpv": dict(rev_target=10.0, net_margin=0.30, exit_pe=32.0, pos=0.60, years=5.0, discount_rate=0.12),
        "advpkg_rnpv": dict(rev_target=7.0, net_margin=0.26, exit_pe=28.0, pos=0.80, years=4.0, discount_rate=0.10),
        "pr_drag_pv": 2.0,
        "haofei_100_np27": 2.20, "haofei_pe": 18.0,
        "trad_upstream_np27": 1.40, "trad_pe": 12.0,
        "associates_bv": 6.92, "associates_pb": 1.2,
    },
}


def main() -> None:
    print(f"=== 鼎龙股份 (300054.SZ) 一业务一模型 SOTP v2.0 ===")
    print(f"基准日: 2026-12-22 | 收盘价: {PRICE_NOW:.2f} 元 | 基础股本: {SHARES_BASIC:.4f} 亿 | 稀释股本: {SHARES_DILUTED:.4f} 亿")
    print(f"基础市值: {MCAP_BASIC:.2f} 亿 | 稀释市值: {MCAP_DILUTED:.2f} 亿 | 净现金桥接(不含转债): {NET_CASH_BRIDGE:.2f} 亿\n")

    results = {}
    for name, cfg in SCENARIOS.items():
        r = run_scenario(name, cfg)
        results[name] = r
        print(f"--- {name} ---")
        print(f"  1. CMP 抛光垫 (DCF)            : {r['pad_dcf']:7.2f} 亿  (2031E营收 {r['pad_detail']['rev_2031e']:.1f}亿 / 2036E {r['pad_detail']['rev_2036e']:.1f}亿)")
        print(f"  2. CMP 抛光液/清洗液 (PE)      : {r['slurry_pe_val']:7.2f} 亿")
        print(f"  3. 显示 OLED 材料 (标准化PE)   : {r['oled_pe_val']:7.2f} 亿")
        print(f"  4. 光刻胶+先进封装 (rNPV净值)  : {r['pr_total']:7.2f} 亿  (KrF {r['krf_rnpv']:.1f} + ArF {r['arf_rnpv']:.1f} + 封装 {r['advpkg_rnpv']:.1f} - 爬坡折旧拖拽 {-r['pr_drag_pv']:.1f})")
        print(f"  5. 皓飞新材 70% (周期PE)       : {r['haofei_70_val']:7.2f} 亿  (70%归母净利 {r['haofei_attr_np27']:.2f}亿)")
        print(f"  6. 传统上游(低PE)+联营(PB)     : {r['trad_upstream_val'] + r['associates_val']:7.2f} 亿  (上游 {r['trad_upstream_val']:.1f} + 联营 {r['associates_val']:.1f})")
        print(f"  业务合计                       : {r['sum_segments']:7.2f} 亿")
        print(f"  + 净现金桥接 (不含转债)        : {r['net_cash_bridge']:7.2f} 亿")
        print(f"  = 归母股权价值                 : {r['equity_value']:7.2f} 亿  => 稀释每股: ¥{r['per_share_diluted']:.2f} ({r['upside_vs_now_pct']:+.1f}% vs 现价)")
        print()

    # 敏感性矩阵：CMP抛光垫 WACC vs 永续增长率 g（其他分部固定Base）
    base_res = results["Base (基准)"]
    other_sum = base_res["equity_value"] - base_res["pad_dcf"]
    print("=== 敏感性矩阵 A：稀释每股价值 (元/股) — CMP抛光垫 WACC vs 永续 g ===")
    waccs = [0.075, 0.080, 0.085, 0.090, 0.095]
    tgs = [0.025, 0.030, 0.035]
    print("WACC \\ g   | " + " | ".join(f"{g*100:5.1f}%" for g in tgs))
    for w in waccs:
        vals = []
        for g in tgs:
            p = dict(SCENARIOS["Base (基准)"]["pad_dcf"])
            p["wacc"] = w
            p["term_g"] = g
            eq = other_sum + calc_cmp_pad_dcf(**p)["ev"]
            vals.append(f"¥{eq/SHARES_DILUTED:5.2f}")
        print(f"  {w*100:4.1f}%    | " + " | ".join(vals))

    # 隐含市场定价反推
    mature_ex_pr = base_res["equity_value"] - base_res["pr_total"]
    implied_pr = MCAP_DILUTED - mature_ex_pr
    print(f"\n=== 隐含预期反推（Base 情景下） ===")
    print(f"剔除光刻胶+先进封装后的成熟/核心业务价值: {mature_ex_pr:.2f} 亿 (¥{mature_ex_pr/SHARES_DILUTED:.2f}/股)")
    print(f"当前稀释市值 {MCAP_DILUTED:.2f} 亿 隐含市场给光刻胶+先进封装定价: {implied_pr:.2f} 亿 (vs rNPV基准 {base_res['pr_total']:.2f} 亿)")

    out_path = Path("/Users/xing/Projects/行业与个股研究/01_半导体与电子/半导体设备与材料/models/dinglong_sotp_v2_results.json")
    out_path.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n结果已落盘至: {out_path}")


if __name__ == "__main__":
    main()
