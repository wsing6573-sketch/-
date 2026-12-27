#!/usr/bin/env python3
"""Pull full Wind MCP data for the user's Top 5 semiconductor equipment & components targets."""
import json
import os
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

WIND_DIR = "/Users/xing/.gemini/config/skills/wind-mcp-skill"
OUT_DIR = Path("/Users/xing/Projects/行业与个股研究/01_半导体与电子/半导体设备与材料/verification/top5_wind")
OUT_DIR.mkdir(parents=True, exist_ok=True)


def call_wind(tool_name: str, payload: dict, save_name: str):
    out_path = OUT_DIR / f"{save_name}.json"
    if out_path.exists() and out_path.stat().st_size > 200:
        return f"[SKIP] {save_name}"
    env = os.environ.copy()
    env["WIND_SKILL_AUTO_UPDATE"] = "0"
    cmd = ["node", "scripts/cli.mjs", "call", tool_name, json.dumps(payload, ensure_ascii=False)]
    proc = subprocess.run(cmd, cwd=WIND_DIR, env=env, capture_output=True, text=True)
    if proc.returncode != 0 or not proc.stdout.strip():
        return f"[ERR] {save_name}: {proc.stderr[:120] or proc.stdout[:120]}"
    try:
        data = json.loads(proc.stdout)
        out_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        return f"[OK] {save_name} ({len(proc.stdout)}B)"
    except Exception:
        out_path.write_text(proc.stdout, encoding="utf-8")
        return f"[RAW] {save_name} ({len(proc.stdout)}B)"


def main():
    targets = [
        ("688361.SH", "zkfc", "中科飞测"),
        ("301611.SZ", "kema", "珂玛科技"),
        ("300820.SZ", "yingjie", "英杰电气"),
        ("688200.SH", "huafeng", "华峰测控"),
        ("300604.SZ", "changchuan", "长川科技"),
    ]
    periods_hist = "FY2021,FY2022,FY2023,FY2024,FY2025,H1FY2026,9MFY2026"
    jobs = []
    for code, pref, name in targets:
        jobs.append(("stock_get_realtime_analysis", {"windCode": code}, f"{pref}_realtime"))
        jobs.append(("stock_get_technical_analysis", {"windCode": code}, f"{pref}_technical"))
        jobs.append(("stock_get_company_valuation", {"windCode": code}, f"{pref}_valuation"))
        jobs.append(("stock_get_company_earnings_estimate", {"windCode": code}, f"{pref}_consensus"))
        jobs.append(("stock_get_company_profile", {"windCode": code}, f"{pref}_profile"))
        jobs.append(("stock_get_company_finance_analysis", {"windCode": code, "reportPeriod": periods_hist}, f"{pref}_fin"))
        jobs.append(("general_query_data", {"question": f"{name}{code} 2024年、2025年、2026年中报主营业务分产品营业收入、收入占比、毛利率"}, f"{pref}_segments"))
        jobs.append(("general_query_data", {"question": f"{name}{code} 2025年报及2026年三季报货币资金、交易性金融资产、应收账款、存货、合同负债、固定资产、在建工程、商誉、开发支出、短期借款、长期借款、一年内到期的非流动负债、应付债券、总股本"}, f"{pref}_bs"))
        jobs.append(("general_query_data", {"question": f"{name}{code} 最新前十大股东及持股比例、最新质押比例、未来24个月限售股解禁明细"}, f"{pref}_holders"))

    # Run with 2 worker threads + polite pacing to respect Wind QPS limits
    with ThreadPoolExecutor(max_workers=2) as ex:
        futs = []
        for t, p, s in jobs:
            futs.append(ex.submit(call_wind, t, p, s))
            time.sleep(0.35)
        for fut in as_completed(futs):
            print(fut.result(), flush=True)


if __name__ == "__main__":
    main()
