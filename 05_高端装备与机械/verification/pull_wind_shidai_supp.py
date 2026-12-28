#!/usr/bin/env python3
"""Pull Wind official data for global power-semi benchmarks (IFX, ON, STM)."""
import json
import os
import subprocess
from pathlib import Path

WIND_DIR = "/Users/xing/.gemini/config/skills/wind-mcp-skill"
OUT_DIR = Path("/Users/xing/Projects/行业与个股研究/05_高端装备与机械/verification/shidai_raw_wind")

def call(tool, payload):
    env = os.environ.copy()
    env["WIND_SKILL_AUTO_UPDATE"] = "0"
    p = subprocess.run(["node", "scripts/cli.mjs", "call", tool, json.dumps(payload, ensure_ascii=False)], cwd=WIND_DIR, env=env, capture_output=True, text=True)
    return json.loads(p.stdout) if p.returncode == 0 and p.stdout.strip() else {"err": p.stderr[:200] or p.stdout[:200]}

out = {}
for kw, expect in [("英飞凌", "IFX"), ("安森美", "ON"), ("意法半导体", "STM")]:
    lk = call("securities_entities_lookup", {"keyword": kw})
    out[f"lookup_{kw}"] = lk
    matches = [x for x in lk.get("list", []) if expect in x.get("windCode", "")]
    if matches:
        c = matches[0]["windCode"]
        out[c] = {
            "realtime": call("stock_get_realtime_analysis", {"windCode": c}),
            "valuation": call("stock_get_company_valuation", {"windCode": c}),
            "consensus": call("stock_get_company_earnings_estimate", {"windCode": c}),
        }
(OUT_DIR / "peers_power_semi_overseas.json").write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
# Retry dividend history cleanly
div_res = call("general_query_data", {"question": "时代电气688187.SH 2021年、2022年、2023年、2024年、2025年每股股利、分红率、派息总额"})
(OUT_DIR / "shidai_div_retry.json").write_text(json.dumps(div_res, ensure_ascii=False, indent=2), encoding="utf-8")
print("DONE_OV:", [k for k in out if not k.startswith("lookup_")])
