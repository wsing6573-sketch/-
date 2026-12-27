#!/usr/bin/env python3
"""
鼎龙股份（300054.SZ）全历史估值回测、海外材料巨头10年对标及国内材料同业横评
数据来源：Wind Alice MCP API（自动翻页、断点续传、复用本地缓存、缺失值留空不填0）
基准截止日：2026-12-25
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import os
import subprocess
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

VERIF_DIR = Path("/Users/xing/Projects/行业与个股研究/01_半导体与电子/半导体设备与材料/verification")
WIND_CLI = "/Users/xing/.gemini/config/skills/wind-mcp-skill/scripts/cli.mjs"
CACHE_PATH = VERIF_DIR / "wind_dinglong_full_cache.json"
EXCEL_PATH = VERIF_DIR / "dinglong_valuation_master.xlsx"
MD_PATH = VERIF_DIR / "dinglong_wind_verification_summary.md"

END_DATE = "2026-12-25"
OVERSEAS_END_DATE = "2026-12-24"

OVERSEAS_PEERS = [
    ("ENTG.O", "Entegris", "USD"),
    ("Q.N", "Qnity Electronics", "USD"),
    ("4186.T", "东京应化", "JPY"),
    ("4063.T", "信越化学", "JPY"),
]

ASHARE_PEERS = [
    ("300054.SZ", "鼎龙股份"),
    ("688019.SH", "安集科技"),
    ("603650.SH", "彤程新材"),
    ("002409.SZ", "雅克科技"),
    ("300666.SZ", "江丰电子"),
    ("688150.SH", "莱特光电"),
]


def load_cache() -> Dict[str, Any]:
    if CACHE_PATH.exists():
        try:
            with open(CACHE_PATH, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception as e:
            print(f"[WARN] Failed to load cache ({e}), starting fresh.")
    return {
        "meta": {"created_at": dt.datetime.now().isoformat(), "end_date": END_DATE},
        "module1_daily_chunks": {},
        "module1_cb": None,
        "module1_lockup": None,
        "module2_annual": {},
        "module2_quarterly": {},
        "module3_fx": None,
        "module3_overseas_snapshot": {},
        "module3_overseas_financials": {},
        "module3_overseas_pe_chunks": {},
        "module4_ashare_snapshot": {},
        "module4_ashare_financials": {},
        "module4_ashare_drawdown": {},
        "module4_ashare_pe_history": {},
    }


def save_cache(cache: Dict[str, Any]) -> None:
    cache["meta"]["updated_at"] = dt.datetime.now().isoformat()
    tmp_path = CACHE_PATH.with_suffix(".json.tmp")
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(cache, f, ensure_ascii=False, indent=2)
    os.replace(tmp_path, CACHE_PATH)


def wind_call(tool_name: str, params: Dict[str, Any], retries: int = 2, sleep_sec: float = 1.5, timeout_sec: int = 75) -> Dict[str, Any]:
    cmd = ["node", WIND_CLI, "call", tool_name, json.dumps(params, ensure_ascii=False)]
    env = os.environ.copy()
    env["WIND_SKILL_AUTO_UPDATE"] = "0"
    last_err = None
    for attempt in range(1, retries + 1):
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout_sec, env=env)
            stdout = (proc.stdout or "").strip()
            if proc.returncode == 0:
                if not stdout:
                    return {"data": {"data": []}, "error": None, "note": "empty_stdout"}
                data = json.loads(stdout)
                return data
            last_err = f"rc={proc.returncode} stdout={stdout[:400]} stderr={proc.stderr[:400]}"
        except Exception as e:
            last_err = repr(e)
        print(f"[RETRY {attempt}/{retries}] {tool_name} failed: {last_err}")
        time.sleep(sleep_sec * attempt)
    raise RuntimeError(f"Wind call failed after {retries} attempts: {tool_name} {params} -> {last_err}")


def extract_tables(resp: Dict[str, Any]) -> List[Dict[str, Any]]:
    if not isinstance(resp, dict):
        return []
    inner = resp.get("data")
    if isinstance(inner, dict):
        tables = inner.get("data")
        if isinstance(tables, list):
            return tables
    return []


def table_to_dicts(table: Dict[str, Any]) -> List[Dict[str, Any]]:
    cols = [c.get("name", f"col_{i}") for i, c in enumerate(table.get("columns", []))]
    out = []
    for row in table.get("rows", []):
        out.append({cols[i]: (row[i] if i < len(row) else None) for i in range(len(cols))})
    return out


def to_float(val: Any) -> Optional[float]:
    if val is None or val == "" or (isinstance(val, str) and val.strip() in {"-", "--", "N/A", "null", "None", "nan", "NaN"}):
        return None
    try:
        v = float(val)
        if math.isnan(v) or math.isinf(v):
            return None
        return v
    except Exception:
        return None


def norm_date(val: Any) -> Optional[str]:
    if val is None:
        return None
    s = str(val).strip()
    if len(s) >= 10 and s[4] == "-" and s[7] == "-":
        return s[:10]
    if len(s) == 8 and s.isdigit():
        return f"{s[:4]}-{s[4:6]}-{s[6:8]}"
    return s


def pick_col(row: Dict[str, Any], keywords: List[str], exclude: Optional[List[str]] = None) -> Any:
    exclude = exclude or []
    for k, v in row.items():
        if all(kw in k for kw in keywords) and not any(ex in k for ex in exclude):
            return v
    return None


def make_date_chunks(start_str: str, end_str: str, days_per_chunk: int = 120) -> List[Tuple[str, str]]:
    start = dt.date.fromisoformat(start_str)
    end = dt.date.fromisoformat(end_str)
    chunks = []
    cur = start
    while cur <= end:
        nxt = min(cur + dt.timedelta(days=days_per_chunk - 1), end)
        chunks.append((cur.isoformat(), nxt.isoformat()))
        cur = nxt + dt.timedelta(days=1)
    return chunks


# ==============================================================================
# Module 1: 鼎龙股份全历史日频与估值回测 (2017-01-01 ~ 2026-12-25)
# ==============================================================================
def fetch_module1(cache: Dict[str, Any]) -> None:
    print("\n=== Module 1: Fetching 300054.SZ daily series (2017-01-01 ~ 2026-12-25) ===")
    chunks = make_date_chunks("2017-01-01", END_DATE, days_per_chunk=120)
    queue = list(chunks)
    while queue:
        s_date, e_date = queue.pop(0)
        key = f"{s_date}_{e_date}"
        if key in cache["module1_daily_chunks"]:
            continue
        q = (
            f"鼎龙股份(300054.SZ) {s_date}至{e_date} "
            "每日收盘价(前复权)、成交量、总股本、总市值、"
            "市盈率PE(TTM)、市销率PS(TTM)、市净率PB(LF)、"
            "一致预测净利润FY1、一致预测净利润FY2"
        )
        print(f"  [Fetch] {s_date} ~ {e_date} ...")
        resp = wind_call("general_query_data", {"question": q})
        tables = extract_tables(resp)
        rows = table_to_dicts(tables[0]) if tables else []
        print(f"    -> got {len(rows)} rows")
        # If hit 100-row cap, split into two sub-chunks
        if len(rows) >= 100:
            s_dt = dt.date.fromisoformat(s_date)
            e_dt = dt.date.fromisoformat(e_date)
            if (e_dt - s_dt).days > 10:
                mid = s_dt + dt.timedelta(days=(e_dt - s_dt).days // 2)
                print(f"    -> hit 100 rows limit, splitting at {mid}")
                queue.insert(0, ((mid + dt.timedelta(days=1)).isoformat(), e_date))
                queue.insert(0, (s_date, mid.isoformat()))
                continue
        cache["module1_daily_chunks"][key] = {
            "start": s_date,
            "end": e_date,
            "row_count": len(rows),
            "rows": rows,
        }
        save_cache(cache)
        time.sleep(0.4)

    # 123255.SZ 鼎龙转债 2026-12-25 快照
    if not cache.get("module1_cb"):
        print("  [Fetch] 123255.SZ convertible bond analytics ...")
        cb_query = wind_call("general_query_data", {
            "question": f"鼎龙转债(123255.SZ) {END_DATE} 收盘价、转股价格、转股价值、转股溢价率、剩余规模"
        })
        cb_latest = None
        try:
            cb_latest = wind_call("bond_get_convertible_analytics", {"windCode": "123255.SZ"}, retries=1)
        except Exception as e:
            print(f"    [WARN] bond_get_convertible_analytics skipped: {e}")
        cache["module1_cb"] = {"query": cb_query, "latest": cb_latest}
        save_cache(cache)

    # 300054.SZ 未来6个月限售解禁日历
    if not cache.get("module1_lockup"):
        print("  [Fetch] 300054.SZ lockup release calendar (next 6 months) ...")
        try:
            lockup = wind_call("general_query_data", {
                "question": "鼎龙股份(300054.SZ) 2026-12-25至2027-06-30 限售股解禁"
            })
        except Exception as e:
            lockup = {"data": {"data": []}, "error": str(e)}
        cache["module1_lockup"] = lockup
        save_cache(cache)


def parse_daily_df(cache: Dict[str, Any]) -> pd.DataFrame:
    records_by_date: Dict[str, Dict[str, Any]] = {}
    for key, chunk in cache.get("module1_daily_chunks", {}).items():
        for r in chunk.get("rows", []):
            d = norm_date(r.get("日期") or pick_col(r, ["日期"]))
            if not d:
                continue
            close = to_float(pick_col(r, ["收盘价"], ["复权方式"]))
            vol = to_float(pick_col(r, ["成交量"]))
            shares = to_float(pick_col(r, ["总股本"]))
            mkt_cap = to_float(pick_col(r, ["总市值"], ["币种"]))
            pe_ttm = to_float(pick_col(r, ["市盈率"]))
            ps_ttm = to_float(pick_col(r, ["市销率"]))
            pb_lf = to_float(pick_col(r, ["市净率"]))
            fy1 = to_float(pick_col(r, ["FY1"]))
            fy2 = to_float(pick_col(r, ["FY2"]))
            # Detect unit if needed (general_query_data returns 亿元 for mkt_cap & FY1/FY2)
            rec = {
                "date": d,
                "close_qfq": close,
                "volume": vol,
                "total_shares": shares,
                "mkt_cap_yi": mkt_cap,
                "pe_ttm": pe_ttm,
                "ps_ttm": ps_ttm,
                "pb_lf": pb_lf,
                "west_np_fy1_yi": fy1,
                "west_np_fy2_yi": fy2,
            }
            if d not in records_by_date:
                records_by_date[d] = rec
            else:
                # Merge non-null values
                for k, v in rec.items():
                    if records_by_date[d].get(k) is None and v is not None:
                        records_by_date[d][k] = v

    df = pd.DataFrame(sorted(records_by_date.values(), key=lambda x: x["date"]))
    if df.empty:
        return df
    df = df[(df["date"] >= "2017-01-01") & (df["date"] <= END_DATE)].reset_index(drop=True)
    # Convert numeric cols
    for c in ["close_qfq", "volume", "total_shares", "mkt_cap_yi", "pe_ttm", "ps_ttm", "pb_lf", "west_np_fy1_yi", "west_np_fy2_yi"]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df["estpe_FY1"] = np.where((df["west_np_fy1_yi"] > 0) & df["mkt_cap_yi"].notna(), df["mkt_cap_yi"] / df["west_np_fy1_yi"], np.nan)
    df["estpe_FY2"] = np.where((df["west_np_fy2_yi"] > 0) & df["mkt_cap_yi"].notna(), df["mkt_cap_yi"] / df["west_np_fy2_yi"], np.nan)
    df["ma20"] = df["close_qfq"].rolling(20, min_periods=20).mean()
    df["ma60"] = df["close_qfq"].rolling(60, min_periods=60).mean()
    df["vol_ma5"] = df["volume"].rolling(5, min_periods=5).mean()
    return df


# ==============================================================================
# Module 2: 鼎龙股份全周期年度/季度质量底表 (2018–2026Q3)
# ==============================================================================
def fetch_module2(cache: Dict[str, Any]) -> None:
    print("\n=== Module 2: Fetching 300054.SZ annual/quarterly quality metrics (2018-2026Q3) ===")
    if not cache["module2_annual"].get("core"):
        print("  [Fetch] Annual 2018-2025 core + 2026Q1-Q3 + 2026Q3 ...")
        resp1 = wind_call("general_query_data", {
            "question": "鼎龙股份(300054.SZ) 2018年到2025年各年年报 营业总收入、营业收入同比增长率、销售毛利率、销售净利率、扣除非经常性损益后的净利润、研发费用、研发费用率、经营活动产生的现金流量净额、购建固定资产无形资产和其他长期资产支付的现金、投入资本回报率ROIC、存货周转天数"
        })
        cache["module2_annual"]["core"] = resp1
        save_cache(cache)

    if not cache["module2_annual"].get("2026_ytd_q3"):
        print("  [Fetch] 2026Q1-Q3 & 2026Q3 single quarter ...")
        resp2 = wind_call("general_query_data", {
            "question": "鼎龙股份(300054.SZ) 2026年三季报及2026Q3单季 营业总收入、营业收入同比增长率、销售毛利率、销售净利率、扣除非经常性损益后的净利润、研发费用、经营活动产生的现金流量净额、购建固定资产无形资产和其他长期资产支付的现金、投入资本回报率ROIC、存货周转天数"
        })
        cache["module2_annual"]["2026_ytd_q3"] = resp2
        save_cache(cache)

    if not cache["module2_quarterly"].get("rev_2018_2022"):
        print("  [Fetch] Quarterly revenue 2018Q1-2022Q4 ...")
        resp_q1 = wind_call("general_query_data", {
            "question": "鼎龙股份(300054.SZ) 2018Q1至2022Q4 每个单季度的营业总收入和单季营收环比增长率"
        })
        cache["module2_quarterly"]["rev_2018_2022"] = resp_q1
        save_cache(cache)

    if not cache["module2_quarterly"].get("rev_2023_2026"):
        print("  [Fetch] Quarterly revenue 2023Q1-2026Q3 ...")
        resp_q2 = wind_call("general_query_data", {
            "question": "鼎龙股份(300054.SZ) 2023Q1至2026Q3 每个单季度的营业总收入和单季营收环比增长率"
        })
        cache["module2_quarterly"]["rev_2023_2026"] = resp_q2
        save_cache(cache)


# ==============================================================================
# Module 3: 海外半导体材料平台巨头 10 年坐标系 (2016–2026-12-24)
# ==============================================================================
def fetch_module3(cache: Dict[str, Any]) -> None:
    print("\n=== Module 3: Fetching Overseas 4 peers (2016-2026-12-24) ===")
    if not cache.get("module3_fx"):
        print("  [Fetch] FX rates (USDCNY, JPYCNY) ...")
        try:
            fx = wind_call("general_query_data", {
                "question": "美元兑人民币中间价、100日元兑人民币中间价 2026-12-24"
            })
        except Exception as e:
            fx = {"error": str(e)}
        cache["module3_fx"] = fx
        save_cache(cache)

    for code, name, curr in OVERSEAS_PEERS:
        if code not in cache["module3_overseas_snapshot"]:
            print(f"  [Fetch] Snapshot {code} ({name}) ...")
            try:
                snap = wind_call("general_query_data", {
                    "question": f"{code} {OVERSEAS_END_DATE} 收盘价、总市值、市盈率PE(TTM)、EV/EBITDA、交易币种"
                })
            except Exception as e:
                snap = {"error": str(e)}
            cache["module3_overseas_snapshot"][code] = snap
            save_cache(cache)
            time.sleep(0.3)

        if code not in cache["module3_overseas_financials"]:
            print(f"  [Fetch] 10Y financials {code} ({name}) ...")
            try:
                fin = wind_call("general_query_data", {
                    "question": f"{code} 2016年到2025年各财年 营业总收入、销售毛利率、研发费用、研发费用率、经营活动现金流净额、资本支出CapEx、自由现金流FCF、投入资本回报率ROIC"
                })
            except Exception as e:
                fin = {"error": str(e)}
            cache["module3_overseas_financials"][code] = fin
            save_cache(cache)
            time.sleep(0.3)

        if code not in cache["module3_overseas_pe_chunks"]:
            print(f"  [Fetch] 10Y quarterly PE_TTM {code} ({name}) ...")
            res = {}
            try:
                res["annual_end"] = wind_call("general_query_data", {
                    "question": f"{code} 2016年到2026年各年末及2026-12-24 市盈率PE(TTM)"
                })
            except Exception as e:
                res["annual_end"] = {"error": str(e)}
            try:
                res["val_tool"] = wind_call("stock_get_company_valuation", {"windCode": code}, retries=1, timeout_sec=45)
            except Exception as e:
                res["val_tool"] = {"error": str(e)}
            cache["module3_overseas_pe_chunks"][code] = res
            save_cache(cache)
            time.sleep(0.3)


# ==============================================================================
# Module 4: 国内半导体材料 6 雄全周期横评 (2023–2026Q3 + 2026-12-25 快照)
# ==============================================================================
def fetch_module4(cache: Dict[str, Any]) -> None:
    print("\n=== Module 4: Fetching A-share 6 peers (2023-2026Q3 + 2026-12-25) ===")
    codes = [c for c, _ in ASHARE_PEERS]
    codes_str = ",".join(codes)

    if not cache["module4_ashare_snapshot"].get("batch"):
        print("  [Fetch] Batch valuation snapshot 2026-12-25 ...")
        try:
            snap = wind_call("general_query_data", {
                "question": f"{codes_str} 2026-12-25 收盘价(前复权)、总市值、市盈率PE(TTM)、2027E一致预测净利润、最新市盈率在过去5年的分位数"
            })
        except Exception as e:
            snap = {"error": str(e)}
        cache["module4_ashare_snapshot"]["batch"] = snap
        save_cache(cache)

    for code, name in ASHARE_PEERS:
        if code not in cache["module4_ashare_financials"]:
            print(f"  [Fetch] Financials 2023-2026Q3 for {code} ({name}) ...")
            try:
                fin = wind_call("general_query_data", {
                    "question": f"{code} 2023年年报、2024年年报、2025年年报、2026年三季报 营业总收入、营业收入同比增长率、销售毛利率、销售净利率、扣除非经常性损益后的净利润、研发费用、研发费用率、存货周转天数、经营活动产生的现金流量净额、商誉、归属于母公司股东权益合计"
                })
            except Exception as e:
                fin = {"error": str(e)}
            cache["module4_ashare_financials"][code] = fin
            save_cache(cache)
            time.sleep(0.3)

        if code not in cache["module4_ashare_pe_history"]:
            print(f"  [Fetch] 5Y PE_TTM & estpe_FY2 + 1Y drawdown for {code} ({name}) ...")
            entry = {}
            try:
                entry["estpe_hist"] = wind_call("general_query_data", {
                    "question": f"{code} 2022年到2026年每季度末 总市值、市盈率PE(TTM)、一致预测净利润FY2"
                })
            except Exception as e:
                entry["estpe_hist"] = {"error": str(e)}
            try:
                entry["dd_1y"] = wind_call("general_query_data", {
                    "question": f"{code} 2025-12-25至2026-12-25 区间最高价、区间最低价、最大回撤"
                })
            except Exception as e:
                entry["dd_1y"] = {"error": str(e)}
            cache["module4_ashare_pe_history"][code] = entry
            save_cache(cache)
            time.sleep(0.3)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--step", choices=["m1", "m2", "m3", "m4", "all", "build"], default="all")
    args = parser.parse_args()

    cache = load_cache()
    if args.step in ("m1", "all"):
        fetch_module1(cache)
    if args.step in ("m2", "all"):
        fetch_module2(cache)
    if args.step in ("m3", "all"):
        fetch_module3(cache)
    if args.step in ("m4", "all"):
        fetch_module4(cache)
    print(f"\n[DONE] step={args.step}, cache saved at {CACHE_PATH}")


if __name__ == "__main__":
    main()
