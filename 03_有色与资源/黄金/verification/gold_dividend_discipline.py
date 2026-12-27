#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
2027 A+H 黄金股深度研究 — 穿越周期分红纪律（2020–2025）与股权融资稀释审计脚本。
复用 data_utils.py 调用 Wind MCP，严禁编造数据，缺失年份显式标 UNVERIFIABLE。
"""

from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import data_utils as du  # noqa: E402

OUT_JSON = SCRIPT_DIR / "gold_dividend_discipline.json"


def main() -> None:
    run_ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    print(f"[{run_ts}] Pulling 2020-2025 Dividend Discipline & Equity Financing via Wind MCP...")

    queries = {
        "a_dps_payout_20_25": (
            "查询紫金矿业(601899.SH)、山东黄金(600547.SH)、赤峰黄金(600988.SH)、山金国际(000975.SZ)、"
            "中金黄金(600489.SH) 2020年、2021年、2022年、2023年、2024年、2025年各年度每股股利(税前)和现金分红比例(股利支付率)"
        ),
        "hk_zhaojin_div_20_25": (
            "查询招金矿业(01818.HK) 2020年、2021年、2022年、2023年、2024年、2025年各年度每股股利和股利支付率"
        ),
        "equity_financing_5y": (
            "查询紫金矿业(601899.SH)、山东黄金(600547.SH)、赤峰黄金(600988.SH)、山金国际(000975.SZ)、"
            "中金黄金(600489.SH) 2021年至2026年增发、配股、可转债等股权再融资募资总额"
        ),
    }

    res: Dict[str, Any] = {"run_timestamp": run_ts, "queries": {}}
    for tag, q in queries.items():
        r = du.query_wind_nl(tag, q, timeout=60, verbose=True)
        res["queries"][tag] = r
        print(f"  -> {tag}: ok={r.get('ok')} tables={len(r.get('tables') or [])} err={r.get('error')}")
        if not r.get("ok") and "WIND_CREDITS_EXHAUSTED" in str(r.get("error", "")):
            break

    OUT_JSON.write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n[DONE] Saved -> {OUT_JSON}")
    for tag, r in res["queries"].items():
        print(f"\n=== {tag} ===")
        for idx, tb in enumerate(r.get("tables") or []):
            print(f"  Table {idx} cols={tb['columns']}")
            for row in tb["rows"][:25]:
                print("   ", row)


if __name__ == "__main__":
    main()
