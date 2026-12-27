#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Pull Wind MCP raw data required for Chapter 5 full audit (5.1-5.6.4).
Saves raw JSON responses to verification/ch5_wind_raw_cache.json.
Never fabricates data; records ok/error for every query.
"""

import json
import sys
import time
from datetime import datetime
from pathlib import Path

BASE_DIR = Path("/Users/xing/Projects/04_非银金融")
LUCKY_DIR = Path("/Users/xing/Projects/Lucky")
OUT_JSON = BASE_DIR / "verification" / "ch5_wind_raw_cache.json"

if str(LUCKY_DIR) not in sys.path:
    sys.path.insert(0, str(LUCKY_DIR))

from wind_client import WindCreditsExhausted, call_wind  # noqa: E402


def _collect_tables(node, out):
    if isinstance(node, dict):
        if "columns" in node and "rows" in node:
            cols = [c["name"] if isinstance(c, dict) else str(c) for c in (node.get("columns") or [])]
            units = node.get("units") or []
            rows = node.get("rows") or []
            if cols and rows:
                out.append({"columns": cols, "units": units, "rows": rows})
        for v in node.values():
            _collect_tables(v, out)
    elif isinstance(node, list):
        for item in node:
            _collect_tables(item, out)


def safe_wind(cache, key, svc, tool, params, timeout=75, force=False):
    if not force and key in cache and cache[key].get("ok"):
        print(f"  [SKIP cached] {key}")
        return
    print(f"  [QUERY] {key} ...")
    t0 = time.time()
    try:
        resp = call_wind(svc, tool, params, timeout=timeout)
        tables = []
        _collect_tables(resp, tables)
        cache[key] = {
            "ok": True,
            "queried_at": datetime.now().isoformat(),
            "elapsed_sec": round(time.time() - t0, 2),
            "service": svc,
            "tool": tool,
            "params": params,
            "tables": tables,
            "raw_preview": json.dumps(resp, ensure_ascii=False)[:1500],
        }
        print(f"    -> ok, {len(tables)} tables, {cache[key]['elapsed_sec']}s")
    except WindCreditsExhausted as e:
        cache[key] = {"ok": False, "error": f"WIND_CREDITS_EXHAUSTED: {e}"}
        print(f"    -> CREDITS EXHAUSTED: {e}")
    except Exception as e:
        cache[key] = {"ok": False, "error": f"{type(e).__name__}: {e}"}
        print(f"    -> ERROR: {type(e).__name__}: {e}")


def main():
    cache = {}
    if OUT_JSON.exists():
        try:
            cache = json.loads(OUT_JSON.read_text(encoding="utf-8"))
        except Exception:
            cache = {}

    queries = [
        # --- 1. Fintech 9M26 & Annual financials (Module 1 & Module 4) ---
        (
            "fintech_9m26_financials",
            "general",
            "general_query_data",
            {
                "question": "查询同花顺(300033.SZ)、东方财富(300059.SZ)、恒生电子(600570.SH)、指南针(300803.SZ)2026年三季报(9M26)营业总收入、营业收入同比、归母净利润、归母净利润同比、以及2026Q3单季归母净利润"
            },
        ),
        (
            "fintech_annual_2021_2025",
            "general",
            "general_query_data",
            {
                "question": "查询同花顺(300033.SZ)、东方财富(300059.SZ)2021年至2025年各年年报的营业总收入、营业利润、归母净利润、销售毛利率"
            },
        ),
        (
            "fintech_contract_liab",
            "general",
            "general_query_data",
            {
                "question": "查询同花顺(300033.SZ)、东方财富(300059.SZ)、恒生电子(600570.SH)、指南针(300803.SZ)2025Q3、2025Q4、2026Q1、2026Q2、2026Q3的合同负债余额"
            },
        ),
        # --- 2. Fintech & ETF dual-date quotes, shares, mktcap, valuation ---
        (
            "fintech_quotes_1218_1221",
            "general",
            "general_query_data",
            {
                "question": "查询同花顺(300033.SZ)、东方财富(300059.SZ)、恒生电子(600570.SH)、指南针(300803.SZ)在2026年12月18日和2026年12月21日的收盘价、总股本、总市值、市净率PB(LF)、市盈率PE(TTM)、股息率(TTM)"
            },
        ),
        (
            "fintech_pe_percentiles",
            "general",
            "general_query_data",
            {
                "question": "查询同花顺(300033.SZ)、东方财富(300059.SZ)、恒生电子(600570.SH)、指南针(300803.SZ)截至2026年12月21日的PE(TTM)、近5年PE(TTM)分位数、2017年以来PE(TTM)分位数与中位数"
            },
        ),
        (
            "fintech_margin_ratio",
            "general",
            "general_query_data",
            {
                "question": "查询同花顺(300033.SZ)、东方财富(300059.SZ)截至2026年12月18日和12月21日的融资余额、融资余额占流通市值比例、以及近1年该比例分位数"
            },
        ),
        # --- 3. 159851 ETF 2026Q3 top 10 holdings ---
        (
            "etf_159851_holdings_26q3",
            "general",
            "general_query_data",
            {
                "question": "查询金融科技ETF(159851.SZ)2026年三季报(2026-09-30)前十大重仓股名称、代码及占基金资产净值比例，以及2026年12月18日和21日收盘价"
            },
        ),
        # --- 4. Core non-bank 12-18 & 12-21 shares/mktcap/PB ---
        (
            "core_nonbank_quotes_1221",
            "general",
            "general_query_data",
            {
                "question": "查询广发证券(000776.SZ)、华泰证券(601688.SH)、国泰海通(601211.SH)、中信证券(600030.SH)、中国人保(601319.SH)、中国平安(601318.SH)、中国太保(601601.SH)、新华保险(601336.SH)、中国人寿(601628.SH)在2026年12月18日和2026年12月21日的收盘价、总股本、总市值、PB(LF)"
            },
        ),
        # --- 5. Brokers 10Y PB percentile & risk metrics (Module 1 & 3) ---
        (
            "brokers_10y_pb_band",
            "general",
            "general_query_data",
            {
                "question": "查询广发证券(000776.SZ)、华泰证券(601688.SH)、国泰海通(601211.SH)、中信证券(600030.SH)、中国人保(601319.SH)、中国财险(2328.HK)近10年(2016年至2026年12月)市净率PB(LF)的最小值、最大值、中位数、25%分位、75%分位及当前值"
            },
        ),
        (
            "brokers_risk_metrics_26h1",
            "general",
            "general_query_data",
            {
                "question": "查询广发证券(000776.SZ)、华泰证券(601688.SH)、国泰海通(601211.SH)、中信证券(600030.SH)2026年中报或2025年报的风险覆盖率、资本杠杆率、信用减值损失"
            },
        ),
        (
            "brokers_credit_impairment_9m26",
            "general",
            "general_query_data",
            {
                "question": "查询广发证券(000776.SZ)、华泰证券(601688.SH)、国泰海通(601211.SH)、中信证券(600030.SH)2025年报和2026年三季报的营业利润、信用减值损失"
            },
        ),
        # --- 6. Insurers solvency, net inv yield, CSM (Module 3) ---
        (
            "insurers_solvency_26h1",
            "general",
            "general_query_data",
            {
                "question": "查询中国平安(601318.SH)、中国太保(601601.SH)、中国人保(601319.SH)、新华保险(601336.SH)、中国人寿(601628.SH)2026年中报的核心偿付能力充足率、综合偿付能力充足率、净投资收益率、总投资收益率"
            },
        ),
        (
            "insurers_csm_26h1",
            "general",
            "general_query_data",
            {
                "question": "查询中国平安(601318.SH)、中国太保(601601.SH)、新华保险(601336.SH)、中国人寿(601628.SH)2026年中报或2025年报的新业务合同服务边际(CSM)和CSM摊销金额"
            },
        ),
        # --- 7. Announcements / regulatory penalties / AI COR ---
        (
            "compass_csrc_warning_2611",
            "general",
            "general_query_data",
            {
                "question": "指南针(300803.SZ)2026年11月北京证监局警示函公告日期和7项违规要点"
            },
        ),
        (
            "nonbank_penalties_24_26",
            "general",
            "general_query_data",
            {
                "question": "广发证券 华泰证券 国泰海通 中信证券 中国平安 中国太保 中国人保 新华保险 中国人寿 同花顺 东方财富 恒生电子 2025年 2026年 证监局 警示函 暂停业务 监管处罚"
            },
        ),
        (
            "pc_ai_cor_disclosure",
            "general",
            "general_query_data",
            {
                "question": "中国人保 2328.HK 中国平安 2025年报 2026中报 AI智能核保 视觉定损 反欺诈 降低综合成本率COR 量化"
            },
        ),
    ]

    for key, svc, tool, params in queries:
        safe_wind(cache, key, svc, tool, params)
        # Incremental save after each query so partial progress is preserved
        OUT_JSON.write_text(json.dumps(cache, ensure_ascii=False, indent=2), encoding="utf-8")

    ok_cnt = sum(1 for v in cache.values() if isinstance(v, dict) and v.get("ok"))
    print(f"\nDone: {ok_cnt}/{len(cache)} Wind queries succeeded. Saved to {OUT_JSON}")


if __name__ == "__main__":
    main()
