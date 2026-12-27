#!/usr/bin/env python3
"""Pull Wind MCP quantitative screening data for 18 A-share semiconductor equipment & components companies."""
import json
import os
import subprocess
from pathlib import Path

WIND_DIR = "/Users/xing/.gemini/config/skills/wind-mcp-skill"
OUT_DIR = Path("/Users/xing/Projects/行业与个股研究/01_半导体与电子/半导体设备与材料/verification/equip_screen")
OUT_DIR.mkdir(parents=True, exist_ok=True)


def call_wind(tool_name: str, payload: dict, save_name: str):
    env = os.environ.copy()
    env["WIND_SKILL_AUTO_UPDATE"] = "0"
    cmd = ["node", "scripts/cli.mjs", "call", tool_name, json.dumps(payload, ensure_ascii=False)]
    proc = subprocess.run(cmd, cwd=WIND_DIR, env=env, capture_output=True, text=True)
    out_path = OUT_DIR / f"{save_name}.json"
    if proc.returncode != 0 or not proc.stdout.strip():
        print(f"[ERROR] {save_name}: rc={proc.returncode} {proc.stderr[:200] or proc.stdout[:200]}")
        return False
    try:
        data = json.loads(proc.stdout)
        out_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"[OK] {save_name} ({len(proc.stdout)} bytes)")
        return True
    except Exception as e:
        out_path.write_text(proc.stdout, encoding="utf-8")
        print(f"[WARN] {save_name}: {e} ({len(proc.stdout)} bytes)")
        return False


def main():
    equip_list = "北方华创002371.SZ、中微公司688012.SH、拓荆科技688072.SH、盛美上海688082.SH、华海清科688120.SH、芯源微688037.SH、中科飞测688361.SH、长川科技300604.SZ、华峰测控688200.SH、精测电子300567.SZ"
    comp_list = "富创精密688409.SH、珂玛科技301611.SZ、先锋精科688605.SH、新莱应材300260.SZ、正帆科技688596.SH、英杰电气300820.SZ、茂莱光学688502.SH、微导纳米688147.SH"

    queries = [
        ("equip_val", f"{equip_list}最新收盘价、总市值、PE(TTM)、PB(LF)、PS(TTM)、2026年预测PE、2027年预测PE、年初至今涨跌幅"),
        ("equip_fin_a", f"{equip_list}2026年三季报营业收入、营收同比、扣非归母净利润、扣非归母净利润同比、销售毛利率"),
        ("equip_fin_b", f"{equip_list}2026年三季报经营活动现金流净额、合同负债、商誉、资产负债率、2025年报ROE"),
        ("comp_val", f"{comp_list}最新收盘价、总市值、PE(TTM)、PB(LF)、PS(TTM)、2026年预测PE、2027年预测PE、年初至今涨跌幅"),
        ("comp_fin_a", f"{comp_list}2026年三季报营业收入、营收同比、扣非归母净利润、扣非归母净利润同比、销售毛利率"),
        ("comp_fin_b", f"{comp_list}2026年三季报经营活动现金流净额、合同负债、商誉、资产负债率、2025年报ROE"),
    ]
    for name, q in queries:
        if (OUT_DIR / f"{name}.json").exists() and (OUT_DIR / f"{name}.json").stat().st_size > 200:
            print(f"[SKIP] {name} already exists")
            continue
        call_wind("general_query_data", {"question": q}, name)


if __name__ == "__main__":
    main()
