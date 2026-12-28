#!/usr/bin/env python3
"""Pull full Wind MCP institutional dataset for 时代电气 (688187.SH / 3898.HK) and rail/power-semi peers."""
import json
import os
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

WIND_DIR = "/Users/xing/.gemini/config/skills/wind-mcp-skill"
OUT_DIR = Path("/Users/xing/Projects/行业与个股研究/05_高端装备与机械/verification/shidai_raw_wind")
OUT_DIR.mkdir(parents=True, exist_ok=True)


def call_wind(tool_name: str, payload: dict, save_name: str) -> str:
    out_path = OUT_DIR / f"{save_name}.json"
    if out_path.exists() and out_path.stat().st_size > 200:
        return f"[SKIP] {save_name}"
    env = os.environ.copy()
    env["WIND_SKILL_AUTO_UPDATE"] = "0"
    cmd = ["node", "scripts/cli.mjs", "call", tool_name, json.dumps(payload, ensure_ascii=False)]
    proc = subprocess.run(cmd, cwd=WIND_DIR, env=env, capture_output=True, text=True)
    if proc.returncode != 0 or not proc.stdout.strip():
        return f"[ERR] {save_name}: {proc.stderr[:200] or proc.stdout[:200]}"
    try:
        data = json.loads(proc.stdout)
        out_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        return f"[OK] {save_name} ({len(proc.stdout)}B)"
    except Exception:
        out_path.write_text(proc.stdout, encoding="utf-8")
        return f"[RAW] {save_name} ({len(proc.stdout)}B)"


def main():
    code = "688187.SH"
    name = "时代电气"
    periods_hist = "FY2020,FY2021,FY2022,FY2023,FY2024,FY2025,H1FY2026,9MFY2026"
    jobs = [
        ("securities_entities_lookup", {"keyword": "时代电气"}, "lookup_shidai"),
        ("stock_get_realtime_analysis", {"windCode": code}, "shidai_realtime_a"),
        ("stock_get_technical_analysis", {"windCode": code}, "shidai_technical_a"),
        ("stock_get_company_valuation", {"windCode": code}, "shidai_valuation_a"),
        ("stock_get_company_earnings_estimate", {"windCode": code}, "shidai_consensus_a"),
        ("stock_get_company_profile", {"windCode": code}, "shidai_profile_a"),
        ("stock_get_company_finance_analysis", {"windCode": code, "reportPeriod": periods_hist}, "shidai_fin"),
        ("stock_get_realtime_analysis", {"windCode": "3898.HK"}, "shidai_realtime_h"),
        ("stock_get_company_valuation", {"windCode": "3898.HK"}, "shidai_valuation_h"),
        ("general_query_data", {"question": f"{name}{code} 2022年报、2023年报、2024年报、2025年报、2026年中报主营业务分产品营业收入、营业成本、收入占比、毛利率"}, "shidai_segments"),
        ("general_query_data", {"question": f"{name}{code} 2024年报、2025年报、2026年中报、2026年三季报货币资金、交易性金融资产、应收账款、应收票据、存货、合同负债、固定资产、在建工程、商誉、开发支出、短期借款、长期借款、一年内到期的非流动负债、应付债券、租赁负债、归属于母公司股东的权益、少数股东权益、总股本"}, "shidai_bs"),
        ("general_query_data", {"question": f"{name}{code} 2021年报至2025年报及2026年中报、2026年三季报销售商品提供劳务收到的现金、信用减值损失、资产减值损失、研发费用、研发投入合计、其他收益、归母净利润、扣非归母净利润、经营活动现金流净额、购建固定资产无形资产和其他长期资产支付的现金、加权ROE、少数股东损益"}, "shidai_cf_quality"),
        ("general_query_data", {"question": f"{name}{code} 最新前十大股东及持股比例、实际控制人、最新质押比例、A股与H股股本结构、未来24个月限售股解禁明细"}, "shidai_holders"),
        ("general_query_data", {"question": f"{name}{code} 2020年至2025年历年每股现金股利、现金分红总额、年度股本回购金额"}, "shidai_div"),
        ("general_query_data", {"question": "中国中车601766.SH、中国通号688009.SH、思维列控603508.SH、时代电气688187.SH、斯达半导603290.SH、士兰微600460.SH、宏微科技688711.SH、扬杰科技300373.SZ、汇川技术300124.SZ 最新总市值、PE(TTM)、PB(LF)、PS(TTM)、2026年预测归母净利润、2027年预测归母净利润、2025年毛利率、2025年ROE、股息率"}, "peers_rail_semi"),
        ("general_query_data", {"question": "HKDCNY.EX 最新汇率、USDCNY.EX 最新汇率"}, "fx_rates"),
    ]
    with ThreadPoolExecutor(max_workers=2) as ex:
        futs = []
        for t, p, s in jobs:
            futs.append(ex.submit(call_wind, t, p, s))
            time.sleep(0.35)
        for fut in as_completed(futs):
            print(fut.result(), flush=True)


if __name__ == "__main__":
    main()
