#!/usr/bin/env python3
"""
彤程新材 (603650.SH)、江丰电子 (300666.SZ)、兴福电子 (688545.SH)、菲利华 (300395.SZ)
统一定量客观估值与 2031E 5 年年化回报率 (IRR) 终极标尺模型（基准日：2026-12-25）
"""
from __future__ import annotations
import json
from pathlib import Path

OUT_PATH = Path("/Users/xing/Projects/行业与个股研究/01_半导体与电子/半导体设备与材料/models/four_peers_valuation_results.json")


def calc_endgame(mcap_yi: float, shares_yi: float, scenarios: list[tuple[str, float, float, float]]) -> list[dict]:
    out = []
    for name, rev31, nm31, pe_exit in scenarios:
        np31 = rev31 * nm31
        mv31 = np31 * pe_exit
        px31 = mv31 / shares_yi
        mult = mv31 / mcap_yi
        irr = (mult ** (1 / 5.0) - 1.0) * 100.0
        buy12 = px31 / (1.12 ** 5)
        buy15 = px31 / (1.15 ** 5)
        out.append({
            "scenario": name,
            "rev_2031": rev31,
            "nm_2031_pct": round(nm31 * 100, 1),
            "np_2031": round(np31, 2),
            "pe_exit": pe_exit,
            "mv_2031": round(mv31, 1),
            "px_2031": round(px31, 2),
            "mult_5y": round(mult, 2),
            "irr_5y_pct": round(irr, 1),
            "buy_max_12": round(buy12, 2),
            "buy_max_15": round(buy15, 2),
        })
    return out


def main():
    results = {}

    # 1. 彤程新材 (603650.SH)
    # 2026-12-25: 股价 48.80, 市值 322.3645 亿 -> 总股本 6.6058 亿股 (含2026港股/股权融资扩张后)
    # 资产负债表: 货币资金 35.70 亿 - (短借 20.89 + 长借 10.56 = 31.45 亿) = 净现金 +4.25 亿
    tc_shares = 322.3645 / 48.80
    tc_sotp = {
        # 2027E 分部：传统橡胶助剂扣非 ~2.4亿 * 11x = 26.4亿; 联营(中策橡胶)投资收益 ~3.8亿 * 10x = 38.0亿;
        # 电子材料(光刻胶) 2027E 营收 ~17亿, 净利 ~2.7亿 * 45x = 121.5亿 (PS ~7.1x); 生物降解(亏损) = 0; 净现金 +4.25亿
        "bear": {"rubber": 2.0 * 9, "assoc": 3.2 * 8, "elec": 2.0 * 35, "pbat": -2.0, "net_cash": 4.25},
        "base": {"rubber": 2.4 * 11, "assoc": 3.8 * 10, "elec": 2.7 * 45, "pbat": 0.0, "net_cash": 4.25},
        "bull": {"rubber": 2.8 * 13, "assoc": 4.3 * 12, "elec": 3.5 * 55, "pbat": 0.0, "net_cash": 4.25},
    }
    for k, v in tc_sotp.items():
        tot = sum(v.values())
        v["total_yi"] = round(tot, 2)
        v["per_share"] = round(tot / tc_shares, 2)

    results["603650.SH"] = {
        "name": "彤程新材",
        "price": 48.80,
        "shares_yi": round(tc_shares, 4),
        "mcap_yi": 322.36,
        "sotp": tc_sotp,
        "endgame_2031": calc_endgame(322.36, tc_shares, [
            ("保守终局（ArF放量慢/橡胶承压）", 62.0, 0.16, 18.0),
            ("中性终局（国内光刻胶龙头+稳态橡胶/联营）", 82.0, 0.19, 24.0),
            ("乐观终局（ArF高端光刻胶全面放量）", 105.0, 0.22, 28.0),
        ]),
    }

    # 2. 江丰电子 (300666.SZ)
    # 2026-12-25: 股价 199.19, 总股本 2.7597 亿股, 总市值 549.71 亿
    # 资产负债表: 货币资金 36.62 亿 - (短借 10.68 + 长借 18.74 = 29.42 亿) = 净现金 +7.20 亿
    jf_shares = 2.75971083
    jf_sotp = {
        # 2027E 主业扣非净利约 10.5 亿 (Wind 归母一致预期 12.34 亿含部分非经常性收益):
        # 超高纯靶材净利 ~7.2亿 * 30x = 216亿; 半导体零部件净利 ~3.3亿 * 38x = 125.4亿; 净现金 +7.2亿
        "bear": {"target": 6.0 * 24, "parts": 2.4 * 30, "net_cash": 7.20},
        "base": {"target": 7.2 * 30, "parts": 3.3 * 38, "net_cash": 7.20},
        "bull": {"target": 8.5 * 36, "parts": 4.5 * 45, "net_cash": 7.20},
    }
    for k, v in jf_sotp.items():
        tot = sum(v.values())
        v["total_yi"] = round(tot, 2)
        v["per_share"] = round(tot / jf_shares, 2)

    results["300666.SZ"] = {
        "name": "江丰电子",
        "price": 199.19,
        "shares_yi": round(jf_shares, 4),
        "mcap_yi": 549.71,
        "sotp": jf_sotp,
        "endgame_2031": calc_endgame(549.71, jf_shares, [
            ("保守终局（靶材竞争/零部件爬坡慢）", 120.0, 0.12, 22.0),
            ("中性终局（全球靶材前三+国产零部件放量）", 160.0, 0.145, 26.0),
            ("乐观终局（零部件利润率跃升+全球份额突破）", 205.0, 0.165, 30.0),
        ]),
    }

    # 3. 兴福电子 (688545.SH)
    # 2026-12-25: 股价 54.15, 总股本 3.6000 亿股, 总市值 194.94 亿
    # 资产负债表: 货币资金 4.97 亿 - (短借 0.02 + 长借 3.81 = 3.83 亿) = 净现金 +1.14 亿
    xf_shares = 3.6000
    xf_sotp = {
        # 2027E 归母净利一致预期 4.69 亿: 通用湿化学品 3.1亿 * 24x = 74.4亿; 功能型湿化学品 1.6亿 * 35x = 56.0亿; 净现金 +1.14亿
        "bear": {"general_wet": 2.4 * 18, "func_wet": 1.1 * 28, "net_cash": 1.14},
        "base": {"general_wet": 3.1 * 24, "func_wet": 1.6 * 35, "net_cash": 1.14},
        "bull": {"general_wet": 3.7 * 30, "func_wet": 2.2 * 42, "net_cash": 1.14},
    }
    for k, v in xf_sotp.items():
        tot = sum(v.values())
        v["total_yi"] = round(tot, 2)
        v["per_share"] = round(tot / xf_shares, 2)

    results["688545.SH"] = {
        "name": "兴福电子",
        "price": 54.15,
        "shares_yi": round(xf_shares, 4),
        "mcap_yi": 194.94,
        "sotp": xf_sotp,
        "endgame_2031": calc_endgame(194.94, xf_shares, [
            ("保守终局（大宗湿化学品价格承压）", 42.0, 0.14, 18.0),
            ("中性终局（电子级磷酸/硫酸龙头+功能液放量）", 58.0, 0.175, 22.0),
            ("乐观终局（先进制程全面替代+高端功能液爆发）", 75.0, 0.20, 26.0),
        ]),
    }

    # 4. 菲利华 (300395.SZ)
    # 2026-12-25: 股价 58.89, 总股本 5.2573 亿股, 总市值 309.60 亿
    # 资产负债表: 货币资金 11.58 亿 - (短借 1.20 + 长借 0.29 = 1.49 亿) = 净现金 +10.09 亿
    fl_shares = 5.25727082
    fl_sotp = {
        # 2027E 归母净利一致预期 10.45 亿: 半导体石英材料/器件 ~5.2亿 * 30x = 156亿;
        # 航空航天石英纤维+AI高端电子石英布 ~5.2亿 * 32x = 166.4亿; 净现金 +10.09亿
        "bear": {"semi_quartz": 4.2 * 24, "aero_ai_cloth": 3.8 * 24, "net_cash": 10.09},
        "base": {"semi_quartz": 5.2 * 30, "aero_ai_cloth": 5.2 * 32, "net_cash": 10.09},
        "bull": {"semi_quartz": 6.2 * 35, "aero_ai_cloth": 7.0 * 38, "net_cash": 10.09},
    }
    for k, v in fl_sotp.items():
        tot = sum(v.values())
        v["total_yi"] = round(tot, 2)
        v["per_share"] = round(tot / fl_shares, 2)

    results["300395.SZ"] = {
        "name": "菲利华",
        "price": 58.89,
        "shares_yi": round(fl_shares, 4),
        "mcap_yi": 309.60,
        "sotp": fl_sotp,
        "endgame_2031": calc_endgame(309.60, fl_shares, [
            ("保守终局（电子布竞争加剧/军工节奏波动）", 62.0, 0.22, 20.0),
            ("中性终局（半导体石英认证壁垒+AI石英布放量）", 85.0, 0.25, 25.0),
            ("乐观终局（AI高频高速石英布爆发+全球设备商扩容）", 115.0, 0.27, 28.0),
        ]),
    }

    with open(OUT_PATH, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)
    print(json.dumps(results, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
