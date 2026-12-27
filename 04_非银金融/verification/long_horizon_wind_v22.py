#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Non-Bank Research 2027 — v2.2 Long-Horizon Wind Financial & Macro Pull (2016–2025)
Pulls:
  1. 4 Major Brokers 10Y Annual ROE & Perpetual Bonds (Other Equity Instruments) (2016–2025)
  2. P&C Insurers (PICC/Ping An/CPIC) 10Y COR & Disaster Year Benchmarks (2016–2025)
  3. 10Y China 10Y CGB Yield historical annual/episode anchor check (2016–2026)
"""

import json
import sys
from datetime import datetime
from pathlib import Path

BASE_DIR = Path("/Users/xing/Projects/04_非银金融")
LUCKY_DIR = Path("/Users/xing/Projects/Lucky")
OUT_JSON = BASE_DIR / "verification" / "long_horizon_wind_v22_results.json"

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


def safe_wind(svc, tool, params, timeout=65):
    try:
        resp = call_wind(svc, tool, params, timeout=timeout)
        tables = []
        _collect_tables(resp, tables)
        return {"ok": True, "tables": tables, "raw_preview": json.dumps(resp, ensure_ascii=False)[:800]}
    except WindCreditsExhausted as e:
        return {"ok": False, "error": f"WIND_CREDITS_EXHAUSTED: {e}"}
    except Exception as e:
        return {"ok": False, "error": f"{type(e).__name__}: {e}"}


def main():
    print(f"[{datetime.now().isoformat()}] Running v2.2 Long-Horizon Wind Pull...")
    res = {"generated_at": datetime.now().isoformat()}

    print("  [1] 4 Brokers 10Y Annual ROE (2016–2025)...")
    res["brokers_10y_roe"] = safe_wind(
        "general",
        "general_query_data",
        {"question": "查询广发证券(000776.SZ)、国泰海通(601211.SH)、华泰证券(601688.SH)、中信证券(600030.SH)2016年至2025年各年年报的加权平均净资产收益率ROE"},
    )

    print("  [2] 4 Brokers 2018–2025 Other Equity Instruments (Perpetual Bonds) & Equity...")
    res["brokers_perpetual_history"] = safe_wind(
        "general",
        "general_query_data",
        {"question": "查询广发证券(000776.SZ)、国泰海通(601211.SH)、华泰证券(601688.SH)、中信证券(600030.SH)2018年至2025年各年年报的归属于母公司股东权益合计和其他权益工具(永续债)"},
    )

    print("  [3] PICC / Ping An / CPIC P&C 2016–2025 COR (incl. 2021 Henan flood & 2023 typhoon)...")
    res["pc_10y_cor"] = safe_wind(
        "general",
        "general_query_data",
        {"question": "查询中国财险(2328.HK)、中国人保(601319.SH)财险、中国平安(601318.SH)产险、中国太保(601601.SH)产险2016年至2025年历年综合成本率COR"},
    )

    OUT_JSON.write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Saved to {OUT_JSON}")

    for k in ["brokers_10y_roe", "brokers_perpetual_history", "pc_10y_cor"]:
        print(f"\n=== {k} (ok={res[k].get('ok')}, tables={len(res[k].get('tables', []))}) ===")
        if not res[k].get("ok"):
            print("  ERROR:", res[k].get("error"))
        for idx, tb in enumerate(res[k].get("tables", [])):
            print(f"  Table {idx} cols={tb['columns']}")
            for r in tb["rows"][:15]:
                print("   ", r)


if __name__ == "__main__":
    main()
