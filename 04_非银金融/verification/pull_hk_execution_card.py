#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Pull 60-trading-day HKEX daily OHLCV for 6 core Southbound Connect H-shares via Wind MCP
to build the HKEX Live Execution Card (Close, MA20, MA60, 20D Low, Break Line, +15% TP Alert).
"""

import json
import sys
from datetime import datetime
from pathlib import Path

BASE_DIR = Path("/Users/xing/Projects/04_非银金融")
LUCKY_DIR = Path("/Users/xing/Projects/Lucky")
OUT_JSON = BASE_DIR / "verification" / "hk_execution_card_wind_results.json"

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


def safe_wind(question: str):
    try:
        resp = call_wind("general", "general_query_data", {"question": question}, timeout=65)
        tables = []
        _collect_tables(resp, tables)
        return {"ok": True, "tables": tables}
    except WindCreditsExhausted as e:
        return {"ok": False, "error": f"WIND_CREDITS_EXHAUSTED: {e}"}
    except Exception as e:
        return {"ok": False, "error": f"{type(e).__name__}: {e}"}


def main():
    print(f"[{datetime.now().isoformat()}] Pulling H-share 60D MA20/MA60/Low20 via Wind MCP...")
    res = {"generated_at": datetime.now().isoformat()}
    res["hk_ma_query"] = safe_wind(
        "查询国泰海通(2611.HK)、中国太保(2601.HK)、中国财险(2328.HK)、广发证券(1776.HK)、中信证券(6030.HK)、中国平安(2318.HK)截至2026年12月18日的收盘价、20日均线MA20、60日均线MA60和近20日最低价"
    )
    res["hk_daily_60d"] = safe_wind(
        "查询国泰海通(2611.HK)、中国太保(2601.HK)、中国财险(2328.HK)、广发证券(1776.HK)、中信证券(6030.HK)、中国平安(2318.HK)2026年9月15日至2026年12月18日的日收盘价和日最低价"
    )
    OUT_JSON.write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Saved to {OUT_JSON}")
    for k in ["hk_ma_query", "hk_daily_60d"]:
        print(f"\n=== {k}: ok={res[k].get('ok')}, tables={len(res[k].get('tables', []))} ===")
        if not res[k].get("ok"):
            print("  ERR:", res[k].get("error"))
        for i, tb in enumerate(res[k].get("tables", [])):
            print(f"  Table {i} cols={tb['columns']} rows={len(tb['rows'])}")
            for r in tb["rows"][:10]:
                print("   ", r)


if __name__ == "__main__":
    main()
