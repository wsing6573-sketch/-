#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Supplement Wind API Pull:
  1. 5 Insurers FY26E/FY27E consensus BVPS & 2026-12-18 Wind A+H total market cap
  2. 4 Life Insurers 2026H1 semi-annual report EV sensitivity (-50bps) via get_company_announcements
  3. 5 Insurers FY26E/FY27E consensus NBV check
"""

import json
import sys
from datetime import datetime
from pathlib import Path

BASE_DIR = Path("/Users/xing/Projects/04_非银金融")
LUCKY_DIR = Path("/Users/xing/Projects/Lucky")
OUT_JSON = BASE_DIR / "verification" / "wind_supplement_results.json"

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


def safe_wind(svc, tool, params, timeout=60):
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
    print(f"[{datetime.now().isoformat()}] Starting Wind API Supplement Pull...")
    res = {}

    # 1. Insurers FY26E/FY27E BVPS + 2026-12-18 Total Market Cap
    print("  [1] Querying 5 Insurers FY26E/FY27E BVPS & 2026-12-18 Total Market Cap...")
    res["insurers_bvps_mktcap"] = safe_wind(
        "general",
        "general_query_data",
        {
            "question": "查询中国平安(601318.SH)、中国太保(601601.SH)、中国人保(601319.SH)、中国人寿(601628.SH)、新华保险(601336.SH)截至2026年12月18日的总市值，以及2026年和2027年预测每股净资产平均值(BVPS)"
        },
    )

    # 2. 4 Life Insurers 2026H1 EV sensitivity (-50bps) from announcements
    ins_ann = {}
    for code, name in [
        ("601318", "中国平安"),
        ("601601", "中国太保"),
        ("601628", "中国人寿"),
        ("601336", "新华保险"),
    ]:
        print(f"  [2] Querying {name} ({code}) 2026H1 announcement EV sensitivity...")
        ins_ann[code] = safe_wind(
            "financial_docs",
            "get_company_announcements",
            {
                "query": f"{name} {code} 2026年半年度报告 内含价值 敏感性分析 投资收益率 50个基点",
                "top_k": 3,
            },
            timeout=65,
        )
    res["insurers_26h1_ev_sensitivity_ann"] = ins_ann

    # 3. Also try 2025 annual report EV sensitivity as fallback reference if 2026H1 didn't disclose sensitivity
    ins_ann_25 = {}
    for code, name in [
        ("601318", "中国平安"),
        ("601601", "中国太保"),
        ("601628", "中国人寿"),
        ("601336", "新华保险"),
    ]:
        print(f"  [3] Querying {name} ({code}) 2025 annual report EV sensitivity...")
        ins_ann_25[code] = safe_wind(
            "financial_docs",
            "get_company_announcements",
            {
                "query": f"{name} {code} 2025年年度报告 内含价值 敏感性分析 投资收益率 50个基点",
                "top_k": 2,
            },
            timeout=65,
        )
    res["insurers_25fy_ev_sensitivity_ann"] = ins_ann_25

    OUT_JSON.write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nSaved to {OUT_JSON}")

    print("\n=== [1] Insurers BVPS & MktCap ===")
    for tb in res["insurers_bvps_mktcap"].get("tables", []):
        print("  cols:", tb["columns"])
        for row in tb["rows"]:
            print("   ", row)

    print("\n=== [2] & [3] Announcements preview ===")
    for grp_key in ["insurers_26h1_ev_sensitivity_ann", "insurers_25fy_ev_sensitivity_ann"]:
        print(f"\n--- {grp_key} ---")
        for code, obj in res[grp_key].items():
            raw_s = json.dumps(obj.get("raw", {}), ensure_ascii=False)
            print(f"  {code}: ok={obj.get('ok')} len={len(raw_s)} preview={raw_s[:300]}")


if __name__ == "__main__":
    main()
