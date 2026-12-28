#!/usr/bin/env python3
"""Pull verified Wind data for 电科蓝天, AVAV.O, KTOS.O, USDCNY.EX, and 688297.SH 中无人机 detail."""
import json
import os
import subprocess
from pathlib import Path

WIND_DIR = "/Users/xing/.gemini/config/skills/wind-mcp-skill"
OUT_DIR = Path("/Users/xing/Projects/行业与个股研究/07_国防军工与航空航天/verification/raw_wind")

def call(tool, payload):
    env = os.environ.copy()
    env["WIND_SKILL_AUTO_UPDATE"] = "0"
    p = subprocess.run(["node", "scripts/cli.mjs", "call", tool, json.dumps(payload, ensure_ascii=False)], cwd=WIND_DIR, env=env, capture_output=True, text=True)
    return json.loads(p.stdout) if p.returncode == 0 and p.stdout.strip() else {"err": p.stderr[:200] or p.stdout[:200]}

res = {}
for kw in ["电科蓝天", "AeroVironment", "Kratos"]:
    res[f"lookup_{kw}"] = call("securities_entities_lookup", {"keyword": kw})
print(json.dumps(res, ensure_ascii=False, indent=2))

# Once checked, also pull exact FX & key overseas drone comps using exact codes if lookup matches
dk_list = res["lookup_电科蓝天"].get("list", [])
if dk_list:
    dk_code = dk_list[0]["windCode"]
    (OUT_DIR / "dianke_realtime.json").write_text(json.dumps(call("stock_get_realtime_analysis", {"windCode": dk_code}), ensure_ascii=False, indent=2), encoding="utf-8")
    (OUT_DIR / "dianke_profile.json").write_text(json.dumps(call("stock_get_company_profile", {"windCode": dk_code}), ensure_ascii=False, indent=2), encoding="utf-8")

fx = call("general_query_data", {"question": "USDCNY.EX 最新汇率"})
(OUT_DIR / "fx_usdcny.json").write_text(json.dumps(fx, ensure_ascii=False, indent=2), encoding="utf-8")

# Pull AVAV.O and KTOS.O valuations carefully after checking lookup
ov = {}
for name_key, expected_prefix in [("AeroVironment", "AVAV"), ("Kratos", "KTOS")]:
    matches = [x for x in res[f"lookup_{name_key}"].get("list", []) if x.get("windCode", "").startswith(expected_prefix)]
    if matches:
        c = matches[0]["windCode"]
        ov[c] = {
            "realtime": call("stock_get_realtime_analysis", {"windCode": c}),
            "valuation": call("stock_get_company_valuation", {"windCode": c}),
            "consensus": call("stock_get_company_earnings_estimate", {"windCode": c}),
        }
(OUT_DIR / "peers_overseas.json").write_text(json.dumps(ov, ensure_ascii=False, indent=2), encoding="utf-8")
print("DONE_SUPP", list(ov.keys()))
