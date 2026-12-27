#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
v2.1 Targeted Wind MCP Check:
  1. Ping An 26H1 EV -50bps sensitivity table (targeted announcement queries)
  2. Ping An 117.65亿 HKD zero-coupon CB (due 2030) conversion price & adjustment
  3. GTHT (601211.SH) merger lockup / 2027 restricted share unlock announcements
  4. Core targets 2025 annual report actual disclosure dates & 2025 FY dividend ex-dividend dates (for 2027H1 calendar reference)
"""

import json
import sys
from datetime import datetime
from pathlib import Path

BASE_DIR = Path("/Users/xing/Projects/04_非银金融")
LUCKY_DIR = Path("/Users/xing/Projects/Lucky")
OUT_JSON = BASE_DIR / "verification" / "v21_targeted_wind_results.json"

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
        return {"ok": True, "tables": tables, "raw": resp}
    except WindCreditsExhausted as e:
        return {"ok": False, "error": f"WIND_CREDITS_EXHAUSTED: {e}"}
    except Exception as e:
        return {"ok": False, "error": f"{type(e).__name__}: {e}"}


def main():
    print(f"[{datetime.now().isoformat()}] Running v2.1 Targeted Wind Check...")
    res = {"generated_at": datetime.now().isoformat()}

    print("  [1] Ping An 26H1 EV sensitivity (-50bps)...")
    res["pingan_ev_sens"] = safe_wind(
        "financial_docs",
        "get_company_announcements",
        {
            "query": "中国平安 601318 2026年半年度报告 敏感性 投资回报率 风险贴现率 50个基点 寿险及健康险业务内含价值",
            "top_k": 5,
        },
    )

    print("  [2] Ping An 117.65亿 HKD CB (2030) conversion price...")
    res["pingan_cb_11765"] = safe_wind(
        "financial_docs",
        "get_company_announcements",
        {
            "query": "中国平安 117.65亿港元 零息可转换债券 2030 初始转换价 调整转换价",
            "top_k": 5,
        },
    )

    print("  [3] GTHT 601211 merger lockup / 2027 unlock announcements...")
    res["gtht_lockup_ann"] = safe_wind(
        "financial_docs",
        "get_company_announcements",
        {
            "query": "国泰海通 601211 换股吸收合并 限售股 锁定期 36个月 12个月 上市流通",
            "top_k": 5,
        },
    )

    print("  [4] Core targets 2025 annual report disclosure date & 2025 FY final ex-dividend date...")
    res["calendar_dates"] = safe_wind(
        "general",
        "general_query_data",
        {
            "question": "查询广发证券(000776.SZ)、国泰海通(601211.SH)、中国平安(601318.SH)、中国人保(601319.SH)、新华保险(601336.SH)、华泰证券(601688.SH)、中信证券(600030.SH)的2025年年报实际披露日期，以及2025年度分红的除权除息日"
        },
    )

    OUT_JSON.write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Saved to {OUT_JSON}")

    for k in ["pingan_ev_sens", "pingan_cb_11765", "gtht_lockup_ann"]:
        print(f"\n=== {k} (ok={res[k].get('ok')}) ===")
        if not res[k].get("ok"):
            print("  ERROR:", res[k].get("error"))
            continue
        items = ((res[k].get("raw") or {}).get("data") or {}).get("items") or []
        print(f"  items={len(items)}")
        for i, it in enumerate(items):
            print(f"  [{i}] {it.get('title','')} | date={it.get('publish_time') or it.get('date','')} | {str(it.get('content',''))[:400]}")

    print(f"\n=== calendar_dates (ok={res['calendar_dates'].get('ok')}) ===")
    if not res["calendar_dates"].get("ok"):
        print("  ERROR:", res["calendar_dates"].get("error"))
    for tb in res["calendar_dates"].get("tables", []):
        print("  cols:", tb["columns"])
        for r in tb["rows"][:15]:
            print("   ", r)


if __name__ == "__main__":
    main()
