#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Pull 2023-2025 actual cash dividend payout ratios & DPS from Wind MCP
and compute Conservative Forward Dividend Yields (FY27E Base & Stress)
for 4 core brokers + 5 core insurers.
"""

import json
import sys
from datetime import datetime
from pathlib import Path

BASE_DIR = Path("/Users/xing/Projects/04_非银金融")
LUCKY_DIR = Path("/Users/xing/Projects/Lucky")
OUT_JSON = BASE_DIR / "verification" / "forward_dividend_results.json"

if str(LUCKY_DIR) not in sys.path:
    sys.path.insert(0, str(LUCKY_DIR))

from wind_client import WindCreditsExhausted, call_wind  # noqa: E402


def _collect_tables(node, out):
    if isinstance(node, dict):
        if "columns" in node and "rows" in node:
            cols = [c["name"] if isinstance(c, dict) else str(c) for c in (node.get("columns") or [])]
            rows = node.get("rows") or []
            if cols and rows:
                out.append({"columns": cols, "rows": rows})
        for v in node.values():
            _collect_tables(v, out)
    elif isinstance(node, list):
        for item in node:
            _collect_tables(item, out)


def query_wind(tag, question):
    print(f"  [Wind] {tag}...")
    try:
        resp = call_wind("general", "general_query_data", {"question": question}, timeout=60)
        tables = []
        _collect_tables(resp, tables)
        return {"ok": True, "tables": tables, "preview": json.dumps(resp, ensure_ascii=False)[:500]}
    except WindCreditsExhausted as e:
        return {"ok": False, "error": f"WIND_CREDITS_EXHAUSTED: {e}", "tables": []}
    except Exception as e:
        return {"ok": False, "error": f"{type(e).__name__}: {e}", "tables": []}


def main():
    print(f"[{datetime.now().isoformat()}] Pulling 2023-2025 Payout Ratios & DPS via Wind API...")
    res = {}
    res["brokers_payout"] = query_wind(
        "brokers_payout",
        "查询中信证券(600030.SH)、国泰海通(601211.SH)、广发证券(000776.SZ)、华泰证券(601688.SH)2023年、2024年、2025年各年度现金分红比例(股利支付率)和每股股利(税前)",
    )
    res["insurers_payout"] = query_wind(
        "insurers_payout",
        "查询中国平安(601318.SH)、中国太保(601601.SH)、中国人保(601319.SH)、中国人寿(601628.SH)、新华保险(601336.SH)2023年、2024年、2025年各年度现金分红比例(股利支付率)和每股股利(税前)",
    )
    OUT_JSON.write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Saved raw Wind payout data to {OUT_JSON}")
    for k, v in res.items():
        print(f"\n=== {k} | ok={v['ok']} | tables={len(v['tables'])} ===")
        for idx, tb in enumerate(v["tables"]):
            print(f"  Table {idx} cols={tb['columns']}")
            for r in tb["rows"]:
                print("   ", r)


if __name__ == "__main__":
    main()
