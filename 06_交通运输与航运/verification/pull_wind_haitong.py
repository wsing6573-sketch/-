#!/usr/bin/env python3
"""Pull verified Wind MCP data for 海通发展 (603162.SH), dry bulk peers, and BDI/BSI indices."""
import json
import os
import subprocess
from pathlib import Path

WIND_DIR = "/Users/xing/.gemini/config/skills/wind-mcp-skill"
OUT_DIR = Path("/Users/xing/Projects/行业与个股研究/06_交通运输与航运/verification/raw_wind")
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
    code = "603162.SH"
    call_wind("stock_get_realtime_analysis", {"windCode": code}, "haitong_realtime")
    call_wind("stock_get_technical_analysis", {"windCode": code}, "haitong_technical")
    call_wind("stock_get_company_valuation", {"windCode": code}, "haitong_valuation")
    call_wind("stock_get_company_earnings_estimate", {"windCode": code}, "haitong_consensus")
    call_wind("stock_get_company_profile", {"windCode": code}, "haitong_profile")

    periods_hist = "FY2021,FY2022,FY2023,FY2024,FY2025,H1FY2026,9MFY2026"
    periods_q = "Q1FY2025,Q2FY2025,Q3FY2025,Q4FY2025,Q1FY2026,Q2FY2026,Q3FY2026"
    call_wind("stock_get_company_finance_analysis", {"windCode": code, "reportPeriod": periods_hist}, "haitong_fin_annual")
    call_wind("stock_get_company_finance_analysis", {"windCode": code, "reportPeriod": periods_q}, "haitong_fin_quarterly")

    queries = [
        ("haitong_segments", "海通发展603162.SH 2024年、2025年、2026年中报主营业务分产品及分地区营业收入、收入占比、毛利率"),
        ("haitong_bs_detail", "海通发展603162.SH 2025年报及2026年三季报货币资金、交易性金融资产、应收账款、存货、合同负债、固定资产、在建工程、使用权资产、商誉、短期借款、长期借款、一年内到期的非流动负债、租赁负债、应付债券、总股本、资产负债率"),
        ("haitong_shareholders_div", "海通发展603162.SH 最新前十大股东及持股比例、2022至2026年分红率与每股股利、最新股权质押比例"),
        ("haitong_peers", "海通发展603162.SH、招商轮船601872.SH、中远海特600428.SH、太平洋航运2343.HK、宁波远洋601022.SH、国航远洋920571.BJ最新总市值、PE(TTM)、PB(LF)、2025年毛利率、2025年ROE、股息率"),
        ("bdi_bsi", "波罗的海干散货指数BDI、波罗的海超灵便型船运价指数BSI最新收盘价及2025年、2026年走势"),
    ]
    for save_name, q in queries:
        call_wind("general_query_data", {"question": q}, save_name)


if __name__ == "__main__":
    main()
