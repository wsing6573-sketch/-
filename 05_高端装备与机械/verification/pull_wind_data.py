#!/usr/bin/env python3
"""Pull verified Wind MCP data for 思维列控 (603508.SH) and 潍柴动力 (000338.SZ / 2338.HK)."""
import json
import os
import subprocess
from pathlib import Path

WIND_DIR = "/Users/xing/.gemini/config/skills/wind-mcp-skill"
OUT_DIR = Path("/Users/xing/Projects/行业与个股研究/05_高端装备与机械/verification/raw_wind")
OUT_DIR.mkdir(parents=True, exist_ok=True)


def call_wind(tool_name: str, payload: dict, save_name: str):
    env = os.environ.copy()
    env["WIND_SKILL_AUTO_UPDATE"] = "0"
    cmd = ["node", "scripts/cli.mjs", "call", tool_name, json.dumps(payload, ensure_ascii=False)]
    proc = subprocess.run(cmd, cwd=WIND_DIR, env=env, capture_output=True, text=True)
    out_path = OUT_DIR / f"{save_name}.json"
    if proc.returncode != 0:
        print(f"[ERROR] {save_name}: {proc.stderr or proc.stdout}")
        out_path.write_text(json.dumps({"ok": False, "stdout": proc.stdout, "stderr": proc.stderr}, ensure_ascii=False, indent=2), encoding="utf-8")
        return False
    try:
        data = json.loads(proc.stdout)
        out_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"[OK] {save_name} ({len(proc.stdout)} bytes)")
        return True
    except Exception:
        out_path.write_text(proc.stdout, encoding="utf-8")
        print(f"[OK-RAW] {save_name} ({len(proc.stdout)} bytes)")
        return True


def main():
    targets = [
        ("603508.SH", "siwei"),
        ("000338.SZ", "weichai_a"),
        ("2338.HK", "weichai_h"),
    ]
    for code, prefix in targets:
        call_wind("stock_get_realtime_analysis", {"windCode": code}, f"{prefix}_realtime")
        call_wind("stock_get_technical_analysis", {"windCode": code}, f"{prefix}_technical")
        call_wind("stock_get_company_valuation", {"windCode": code}, f"{prefix}_valuation")
        call_wind("stock_get_company_earnings_estimate", {"windCode": code}, f"{prefix}_consensus")
        call_wind("stock_get_company_profile", {"windCode": code}, f"{prefix}_profile")

    # Multi-period financial statements for A-share primary listings
    periods_hist = "FY2021,FY2022,FY2023,FY2024,FY2025,H1FY2026,9MFY2026"
    periods_q = "Q1FY2025,Q2FY2025,Q3FY2025,Q4FY2025,Q1FY2026,Q2FY2026,Q3FY2026"
    for code, prefix in [("603508.SH", "siwei"), ("000338.SZ", "weichai_a")]:
        call_wind("stock_get_company_finance_analysis", {"windCode": code, "reportPeriod": periods_hist}, f"{prefix}_fin_annual")
        call_wind("stock_get_company_finance_analysis", {"windCode": code, "reportPeriod": periods_q}, f"{prefix}_fin_quarterly")

    # Targeted general_query_data for segments, balance sheet details, dividends, shareholders, unlocks, pledges
    queries = [
        ("siwei_segments", "思维列控603508.SH 2024年、2025年、2026年中报主营业务分产品营业收入、收入占比、毛利率"),
        ("siwei_bs_detail", "思维列控603508.SH 2025年报及2026年三季报货币资金、交易性金融资产、应收账款、存货、合同负债、固定资产、在建工程、商誉、开发支出、短期借款、长期借款、一年内到期的非流动负债、应付债券、总股本、资产负债率"),
        ("siwei_shareholders_div", "思维列控603508.SH 最新前十大股东及持股比例、2021至2025年分红率与每股股利、最新股权质押比例、未来12个月限售股解禁明细"),
        ("siwei_peers", "思维列控、中国通号、时代电气、交控科技、辉煌科技、神州高铁最新总市值、PE(TTM)、PB(LF)、2025年毛利率、2025年ROE、股息率"),
        ("weichai_segments", "潍柴动力000338.SZ 2024年、2025年、2026年中报主营业务分产品及分地区营业收入、收入占比、毛利率"),
        ("weichai_bs_detail", "潍柴动力000338.SZ 2025年报及2026年三季报货币资金、交易性金融资产、应收账款、存货、合同负债、固定资产、在建工程、商誉、无形资产、开发支出、短期借款、长期借款、一年内到期的非流动负债、应付债券、少数股东权益、总股本、A股股本、H股股本"),
        ("weichai_shareholders_div", "潍柴动力000338.SZ 最新前十大股东及持股比例、2021至2026年中期分红率与每股股利、最新股权质押比例、未来12个月限售股解禁明细"),
        ("weichai_peers", "潍柴动力000338.SZ、潍柴动力2338.HK、中国重汽000951.SZ、中国重汽3808.HK、玉柴国际CYD.N、康明斯CMI.N、科泰电源300153.SZ最新总市值、PE(TTM)、PB(LF)、2025年毛利率、2025年ROE、股息率"),
    ]
    for save_name, q in queries:
        call_wind("general_query_data", {"question": q}, save_name)


if __name__ == "__main__":
    main()
