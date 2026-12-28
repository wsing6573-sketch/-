#!/usr/bin/env python3
"""Pull missing balance-sheet cash/CD lines, cashflow bridge, ON.O, and EURCNY.EX."""
import json
import os
import subprocess
from pathlib import Path

WIND_DIR = "/Users/xing/.gemini/config/skills/wind-mcp-skill"
OUT_DIR = Path("/Users/xing/Projects/行业与个股研究/05_高端装备与机械/verification/shidai_raw_wind")


def call(tool, payload):
    env = os.environ.copy()
    env["WIND_SKILL_AUTO_UPDATE"] = "0"
    p = subprocess.run(
        ["node", "scripts/cli.mjs", "call", tool, json.dumps(payload, ensure_ascii=False)],
        cwd=WIND_DIR,
        env=env,
        capture_output=True,
        text=True,
    )
    if p.returncode != 0 or not p.stdout.strip():
        return {"err": p.stderr[:300] or p.stdout[:300]}
    try:
        return json.loads(p.stdout)
    except Exception:
        return {"raw": p.stdout[:2000]}


jobs = {
    "shidai_bs_extra": (
        "general_query_data",
        {
            "question": (
                "时代电气688187.SH 2024年报、2025年报、2026年中报、2026年三季报 "
                "一年内到期的非流动资产、其他流动资产、其他非流动资产、债权投资、其他债权投资、"
                "应收款项融资、预付款项、固定资产、在建工程、无形资产、预计负债、"
                "应付账款、应付票据、资产总计、负债合计"
            )
        },
    ),
    "shidai_cf_bridge": (
        "general_query_data",
        {
            "question": (
                "时代电气688187.SH 2024年报、2025年报、2026年中报、2026年三季报 "
                "投资活动现金流净额、筹资活动现金流净额、投资支付的现金、收回投资收到的现金、"
                "分配股利利润或偿付利息支付的现金、支付其他与筹资活动有关的现金"
            )
        },
    ),
    "on_semi_lookup": ("securities_entities_lookup", {"keyword": "ON Semiconductor"}),
    "on_o_rt": ("stock_get_realtime_analysis", {"windCode": "ON.O"}),
    "on_o_val": ("stock_get_company_valuation", {"windCode": "ON.O"}),
    "on_o_est": ("stock_get_company_earnings_estimate", {"windCode": "ON.O"}),
    "fx_eur": ("general_query_data", {"question": "EURCNY.EX 欧元兑人民币最新汇率"}),
    "shidai_h_div": ("general_query_data", {"question": "时代电气688187.SH 2026年中报、2026年三季报 每股股利、现金分红总额"}),
}

for name, (tool, payload) in jobs.items():
    res = call(tool, payload)
    (OUT_DIR / f"{name}.json").write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    ok = "err" not in res and "raw" not in res
    print(f"[{'OK' if ok else 'WARN'}] {name} ({len(json.dumps(res, ensure_ascii=False))}B)")
