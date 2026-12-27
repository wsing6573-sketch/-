#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
v2.0 Upgrade Supplement Audit:
  1. Wind API: GTHT (601211.SH) 2027 restricted share unlock schedule & Ping An (2318.HK/601318.SH) H-share CB conversion price/dilution
  2. Local kline_cache: Exact 2026-12-18 MA20/MA60/20D-Low levels for Execution Card
  3. Local kline_cache + Lucky/portfolio.yaml (read-only ticker codes only): 1Y return correlation check vs >0.65 constitution threshold
  4. A-share tax-free vs Southbound Connect (-20% dividend tax) net dividend yield table
"""

import json
import re
import sys
from datetime import datetime
from pathlib import Path

import pandas as pd
import yaml

BASE_DIR = Path("/Users/xing/Projects/04_非银金融")
VAULT_DIR = Path("/Users/xing/Projects/MarketDataVault")
LUCKY_DIR = Path("/Users/xing/Projects/Lucky")
OUT_JSON = BASE_DIR / "verification" / "v2_supplement_results.json"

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


def load_lucky_active_tickers():
    """Read-only extraction of active ticker codes & names from Lucky/portfolio.yaml (no position/balance amounts)."""
    pf_path = LUCKY_DIR / "portfolio.yaml"
    if not pf_path.exists():
        return []
    data = yaml.safe_load(pf_path.read_text(encoding="utf-8")) or {}
    out = []
    # Scan holdings / positions lists defensively
    for key in ["holdings", "positions", "core_holdings", "stocks"]:
        val = data.get(key)
        if isinstance(val, list):
            for item in val:
                if isinstance(item, dict):
                    code = str(item.get("code") or item.get("ticker") or item.get("symbol") or "").strip()
                    name = str(item.get("name") or "").strip()
                    shares = item.get("shares")
                    status = str(item.get("status") or "").lower()
                    if code and re.match(r"^\d{6}\.(SH|SZ)$", code):
                        if shares is not None and float(shares) <= 0:
                            continue
                        if status in ("closed", "sold", "inactive"):
                            continue
                        out.append((code, name))
    # Deduplicate
    seen = set()
    uniq = []
    for c, n in out:
        if c not in seen:
            seen.add(c)
            uniq.append((c, n))
    return uniq


def main():
    print(f"[{datetime.now().isoformat()}] Running v2.0 Supplement Audit...")
    res = {}

    # 1. Wind API: GTHT 2027 unlocks & Ping An H-share CB terms
    print("  [1] Wind API: GTHT (601211.SH) 2027 unlock schedule...")
    res["gtht_unlocks_2027"] = safe_wind(
        "general",
        "general_query_data",
        {"question": "查询国泰海通(601211.SH)2026年12月20日至2028年12月31日期间的限售股解禁计划、解禁日期、解禁数量及占总股本比例"},
    )

    print("  [2] Wind API: Ping An H-share CB terms (35亿USD & 117.65亿HKD)...")
    res["pingan_cb_ann"] = safe_wind(
        "financial_docs",
        "get_company_announcements",
        {"query": "中国平安 02318 可转换债券 转股价 117.65亿港元 35亿美元 稀释", "top_k": 3},
    )

    # 2. Local kline_cache: Execution Card technical levels (as of 2026-12-18)
    targets = [
        ("000776.SZ", "广发证券"),
        ("601211.SH", "国泰海通"),
        ("601318.SH", "中国平安"),
        ("601319.SH", "中国人保"),
        ("601688.SH", "华泰证券"),
        ("600030.SH", "中信证券"),
        ("601336.SH", "新华保险"),
    ]
    tech_card = {}
    ret_series = {}
    for code, name in targets:
        p = VAULT_DIR / "kline_cache" / f"{code}.csv"
        if p.exists():
            df = pd.read_csv(p)
            df["date"] = pd.to_datetime(df["date"])
            df = df.sort_values("date").reset_index(drop=True)
            close = float(df["close"].iloc[-1])
            ma20 = float(df["close"].tail(20).mean())
            ma60 = float(df["close"].tail(60).mean())
            low20 = float(df["low"].tail(20).min())
            dev20 = (close / ma20 - 1.0) * 100.0
            stop_ma20_break = round(ma20 * 0.985, 2)  # -1.5% effective break line
            tech_card[code] = {
                "name": name,
                "date": str(df["date"].iloc[-1].date()),
                "close": round(close, 2),
                "ma20": round(ma20, 2),
                "ma60": round(ma60, 2),
                "low20": round(low20, 2),
                "ma20_dev_pct": round(dev20, 2),
                "ma20_eff_break_px": stop_ma20_break,
            }
            ret_series[code] = df.set_index("date")["close"].pct_change().tail(250).rename(code)
    res["execution_tech_card"] = tech_card

    # 3. Correlation check vs Lucky active tickers (1Y daily returns, >0.65 threshold)
    lucky_tickers = load_lucky_active_tickers()
    corr_hits = {}
    lucky_rets = {}
    for code, name in lucky_tickers:
        p = VAULT_DIR / "kline_cache" / f"{code}.csv"
        if p.exists():
            df = pd.read_csv(p)
            df["date"] = pd.to_datetime(df["date"])
            df = df.sort_values("date")
            lucky_rets[f"{code}({name})"] = df.set_index("date")["close"].pct_change().tail(250)

    # Also include HS300 (000300.SH)
    p_hs = VAULT_DIR / "kline_cache" / "000300.SH.csv"
    if p_hs.exists():
        df_hs = pd.read_csv(p_hs)
        df_hs["date"] = pd.to_datetime(df_hs["date"])
        lucky_rets["000300.SH(沪深300)"] = df_hs.set_index("date")["close"].pct_change().tail(250)

    for nb_code, nb_name in targets[:4]:  # 4 core candidates: 广发, 国泰海通, 平安, 人保
        if nb_code not in ret_series:
            continue
        s_nb = ret_series[nb_code]
        corrs = []
        for l_label, s_l in lucky_rets.items():
            joined = pd.concat([s_nb, s_l], axis=1).dropna()
            if len(joined) >= 60:
                c_val = float(joined.iloc[:, 0].corr(joined.iloc[:, 1]))
                corrs.append((l_label, round(c_val, 3)))
        corrs.sort(key=lambda x: x[1], reverse=True)
        over_065 = [x for x in corrs if x[1] > 0.65]
        corr_hits[f"{nb_code}({nb_name})"] = {
            "over_065_count": len(over_065),
            "over_065_list": over_065,
            "top3_corr": corrs[:3],
        }
    res["lucky_correlation_check"] = {
        "lucky_active_count": len(lucky_tickers),
        "candidates": corr_hits,
    }

    # 4. A-share tax-free vs Southbound (-20% dividend tax) net dividend yield table
    ah_pairs = [
        ("中国平安", "601318.SH", "2318.HK", 4.97, 6.34, 26.46),
        ("中国太保", "601601.SH", "2601.HK", 4.75, 6.96, 39.60),
        ("国泰海通", "601211.SH", "2611.HK", 4.23, 6.63, 54.76),
        ("广发证券", "000776.SZ", "1776.HK", 3.93, 5.66, 45.90),
        ("华泰证券", "601688.SH", "6886.HK", 3.42, 4.89, 44.07),
        ("中信证券", "600030.SH", "6030.HK", 3.31, 4.25, 45.66),
        ("中国人寿", "601628.SH", "2628.HK", 2.75, 5.12, 83.12),
        ("新华保险", "601336.SH", "1336.HK", 5.40, 9.40, 77.87),
        ("中国财险(纯H)", "—", "2328.HK", None, 5.40, None),
    ]
    tax_rows = []
    for name, ac, hc, da, dh, prem in ah_pairs:
        dh_net = round(dh * 0.80, 2)
        net_adv = round(dh_net - da, 2) if da is not None else None
        tax_rows.append({
            "name": name,
            "a_code": ac,
            "h_code": hc,
            "a_div_taxfree": da,
            "h_div_gross": dh,
            "h_div_southbound_net_20pct_tax": dh_net,
            "h_net_minus_a_pct": net_adv,
            "ah_premium_pct": prem,
        })
    res["southbound_after_tax_div"] = tax_rows

    OUT_JSON.write_text(json.dumps(res, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nSaved to {OUT_JSON}")

    print("\n=== [1] GTHT 2027 Unlocks ===")
    for tb in res["gtht_unlocks_2027"].get("tables", []):
        print("  cols:", tb["columns"])
        for r in tb["rows"][:10]:
            print("   ", r)

    print("\n=== [2] Ping An CB Announcements ===")
    items = ((res["pingan_cb_ann"].get("raw") or {}).get("data") or {}).get("items") or []
    for idx, it in enumerate(items):
        print(f"  [{idx}] {it.get('title','')} | {it.get('content','')[:320]}")

    print("\n=== [3] Execution Card Tech Levels ===")
    for k, v in tech_card.items():
        print(" ", k, v)

    print("\n=== [4] Lucky Correlation Check (>0.65) ===")
    print("  lucky_active_count:", len(lucky_tickers))
    for k, v in corr_hits.items():
        print(" ", k, v)

    print("\n=== [5] Southbound After-Tax Dividend Table ===")
    for r in tax_rows:
        print(" ", r)


if __name__ == "__main__":
    main()
