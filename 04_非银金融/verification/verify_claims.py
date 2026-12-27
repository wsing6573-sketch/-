#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Non-bank Financial Deep Research Quantitative Claims Verification Script.
Priority:
  1. Reuse local MarketDataVault caches & 2026-12-15 five-insurer audit packets
  2. Fill remaining objective baselines via AKShare
  3. Explicitly mark unobtainable / forecast items as UNVERIFIABLE (never fabricate)
"""

import json
import os
import re
import traceback
from datetime import datetime
from pathlib import Path

import akshare as ak
import pandas as pd

SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPT_DIR.parent
VAULT_DIR = PROJECT_ROOT.parent / "MarketDataVault"
CLAIMS_PATH = SCRIPT_DIR / "claims.json"
OUT_JSON_PATH = SCRIPT_DIR / "verification_results.json"

REPORT_FX_HKDCNY = 0.8531


def safe_call(name, fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs), None
    except Exception as e:
        return None, f"{name} failed: {type(e).__name__}: {e}"


def load_local_vault():
    vault = {}
    dp_path = VAULT_DIR / "wind_vault" / "daily_prices.json"
    if dp_path.exists():
        vault["daily_prices"] = json.loads(dp_path.read_text(encoding="utf-8"))

    fu_path = VAULT_DIR / "wind_vault" / "fundamentals_220.json"
    if fu_path.exists():
        vault["fundamentals"] = json.loads(fu_path.read_text(encoding="utf-8"))

    fc_path = VAULT_DIR / "cache" / "wind_forward_consensus.json"
    if fc_path.exists():
        vault["consensus"] = json.loads(fc_path.read_text(encoding="utf-8"))

    # 2026-12-15 deep_audit insurer caches
    insurers = {}
    for code in ["601318", "601319", "601336", "601601", "601628"]:
        p = VAULT_DIR / "cache" / "deep_audit" / f"raw_2026-12-15_{code}_quality_fcf.json"
        if p.exists():
            insurers[code] = json.loads(p.read_text(encoding="utf-8"))
        vp = VAULT_DIR / "cache" / "deep_audit" / f"val_10y_{code}.json"
        if vp.exists():
            insurers.setdefault(code, {})["val_10y_file"] = json.loads(vp.read_text(encoding="utf-8"))
    vault["insurers_deep_audit"] = insurers

    cmp_md = VAULT_DIR / "reports" / "2026-12-15_ashare_insurers_compare.md"
    if cmp_md.exists():
        vault["insurers_compare_md"] = cmp_md.read_text(encoding="utf-8")

    return vault


def fetch_bond_yields():
    df, err = safe_call("bond_zh_us_rate", ak.bond_zh_us_rate, start_date="20250101")
    if df is None or df.empty:
        return {"error": err}
    df = df.copy()
    df["日期"] = pd.to_datetime(df["日期"])
    df = df.sort_values("日期")

    cn10_col = [c for c in df.columns if "中国国债收益率10年" in c][0]
    cn30_col = [c for c in df.columns if "中国国债收益率30年" in c][0]
    us10_col = [c for c in df.columns if "美国国债收益率10年" in c][0]

    def get_val(dt_str, col):
        sub = df[df["日期"] == pd.to_datetime(dt_str)][col].dropna()
        if not sub.empty:
            return float(sub.iloc[-1])
        # nearest prior
        sub2 = df[df["日期"] <= pd.to_datetime(dt_str)][[ "日期", col ]].dropna()
        if not sub2.empty:
            return (str(sub2.iloc[-1]["日期"].date()), float(sub2.iloc[-1][col]))
        return None

    df_2025 = df[(df["日期"] >= "2025-01-01") & (df["日期"] <= "2025-12-31")]
    df_26_11m = df[(df["日期"] >= "2026-01-01") & (df["日期"] <= "2026-11-30")]

    latest_cn10 = df[["日期", cn10_col]].dropna().iloc[-1]
    latest_cn30 = df[["日期", cn30_col]].dropna().iloc[-1]
    latest_us10 = df[["日期", us10_col]].dropna().iloc[-1]

    return {
        "cn10_2026_12_16": get_val("2026-12-16", cn10_col),
        "cn10_2026_12_01": get_val("2026-12-01", cn10_col),
        "cn10_2026_09_30": get_val("2026-09-30", cn10_col),
        "cn10_2025_mean": round(float(df_2025[cn10_col].dropna().mean()), 4),
        "cn10_2026_1_11m_mean": round(float(df_26_11m[cn10_col].dropna().mean()), 4),
        "cn10_latest": {"date": str(latest_cn10["日期"].date()), "val": float(latest_cn10[cn10_col])},
        "cn30_latest": {"date": str(latest_cn30["日期"].date()), "val": float(latest_cn30[cn30_col])},
        "us10_latest": {"date": str(latest_us10["日期"].date()), "val": float(latest_us10[us10_col])},
    }


def fetch_ashare_adt():
    # Try EastMoney first, then Sina/exchange fallback
    sh, err1 = safe_call("index_sh", ak.index_zh_a_hist, symbol="000001", period="daily", start_date="20250101", end_date="20261220")
    sz, err2 = safe_call("index_sz", ak.index_zh_a_hist, symbol="399001", period="daily", start_date="20250101", end_date="20261220")
    if sh is None or sz is None:
        # Fallback: stock_zh_index_daily_em (different host) or Tencent/Sina
        sh, err1 = safe_call("index_sh_em", ak.stock_zh_index_daily_em, symbol="sh000001")
        sz, err2 = safe_call("index_sz_em", ak.stock_zh_index_daily_em, symbol="sz399001")
    if sh is None or sz is None:
        # Fallback: Sina daily + SSE/SZSE summary for latest dates
        recent_ex = {}
        for dt_s in ["20261216", "20261217", "20261218"]:
            sse, _ = safe_call(f"sse_{dt_s}", ak.stock_sse_deal_daily, date=dt_s)
            szse, _ = safe_call(f"szse_{dt_s}", ak.stock_szse_summary, date=dt_s)
            sh_amt = None
            sz_amt = None
            if sse is not None and not sse.empty:
                sub = sse[sse.iloc[:, 0].astype(str).str.contains("成交金额", na=False)]
                if not sub.empty:
                    sh_amt = float(sub["股票"].iloc[0])
            if szse is not None and not szse.empty:
                sub = szse[szse.iloc[:, 0].astype(str).str.contains("股票", na=False)]
                if not sub.empty:
                    sz_amt = float(sub["成交金额"].iloc[0]) / 1e8
            if sh_amt is not None or sz_amt is not None:
                recent_ex[f"{dt_s[:4]}-{dt_s[4:6]}-{dt_s[6:]}"] = {
                    "sh_yi": round(sh_amt, 2) if sh_amt else None,
                    "sz_yi": round(sz_amt, 2) if sz_amt else None,
                    "total_yi": round((sh_amt or 0) + (sz_amt or 0), 2),
                }
        return {"error": f"{err1}; {err2}", "exchange_recent_daily_yi": recent_ex}

    date_col = "日期" if "日期" in sh.columns else "date"
    amt_col = "成交额" if "成交额" in sh.columns else "amount"
    sh = sh[[date_col, amt_col]].rename(columns={date_col: "日期", amt_col: "sh_amt"})
    sz = sz[[date_col, amt_col]].rename(columns={date_col: "日期", amt_col: "sz_amt"})
    m = pd.merge(sh, sz, on="日期", how="inner")
    m["日期"] = pd.to_datetime(m["日期"])
    m["total_yi"] = (m["sh_amt"].astype(float) + m["sz_amt"].astype(float)) / 1e8

    m_25h1 = m[(m["日期"] >= "2025-01-01") & (m["日期"] <= "2025-06-30")]
    m_26h1 = m[(m["日期"] >= "2026-01-01") & (m["日期"] <= "2026-06-30")]
    m_26ytd = m[(m["日期"] >= "2026-01-01") & (m["日期"] <= "2026-12-20")]

    adt_25h1 = float(m_25h1["total_yi"].mean())
    adt_26h1 = float(m_26h1["total_yi"].mean())
    adt_26ytd = float(m_26ytd["total_yi"].mean())
    yoy_26h1 = (adt_26h1 / adt_25h1 - 1) * 100 if adt_25h1 else None

    recent = {}
    for dt_s in ["2026-12-16", "2026-12-17", "2026-12-18"]:
        sub = m[m["日期"] == pd.to_datetime(dt_s)]
        if not sub.empty:
            recent[dt_s] = round(float(sub.iloc[0]["total_yi"]), 2)

    return {
        "adt_25h1_yi": round(adt_25h1, 2),
        "adt_26h1_yi": round(adt_26h1, 2),
        "adt_26h1_yoy_pct": round(yoy_26h1, 2) if yoy_26h1 is not None else None,
        "adt_26ytd_yi": round(adt_26ytd, 2),
        "adt_26ytd_days": int(len(m_26ytd)),
        "recent_daily_yi": recent,
        "implied_2027e_minus15pct_yi": round(adt_26ytd * 0.85, 2),
    }


def fetch_margin_balance():
    sh, err1 = safe_call("margin_sh", ak.macro_china_market_margin_sh)
    sz, err2 = safe_call("margin_sz", ak.macro_china_market_margin_sz)
    if sh is None or sz is None:
        return {"error": f"{err1}; {err2}"}
    sh = sh.copy()
    sz = sz.copy()
    sh["日期"] = pd.to_datetime(sh["日期"])
    sz["日期"] = pd.to_datetime(sz["日期"])
    m = pd.merge(
        sh[["日期", "融资余额", "融资融券余额"]].rename(columns={"融资余额": "sh_rz", "融资融券余额": "sh_tot"}),
        sz[["日期", "融资余额", "融资融券余额"]].rename(columns={"融资余额": "sz_rz", "融资融券余额": "sz_tot"}),
        on="日期",
        how="inner",
    )
    m["rz_yi"] = (m["sh_rz"].astype(float) + m["sz_rz"].astype(float)) / 1e8
    m["tot_yi"] = (m["sh_tot"].astype(float) + m["sz_tot"].astype(float)) / 1e8
    m = m.sort_values("日期")

    m_25h1 = m[(m["日期"] >= "2025-01-01") & (m["日期"] <= "2025-06-30")]
    m_26h1 = m[(m["日期"] >= "2026-01-01") & (m["日期"] <= "2026-06-30")]
    m_2606 = m[(m["日期"] >= "2026-06-01") & (m["日期"] <= "2026-06-30")]

    avg_25h1 = float(m_25h1["tot_yi"].mean()) if not m_25h1.empty else None
    avg_26h1 = float(m_26h1["tot_yi"].mean()) if not m_26h1.empty else None
    peak_2606 = float(m_2606["tot_yi"].max()) if not m_2606.empty else None
    latest = m.iloc[-1]

    recent = {}
    for dt_s in ["2026-12-16", "2026-12-17", "2026-12-18"]:
        sub = m[m["日期"] == pd.to_datetime(dt_s)]
        if not sub.empty:
            recent[dt_s] = {
                "rz_yi": round(float(sub.iloc[0]["rz_yi"]), 2),
                "tot_yi": round(float(sub.iloc[0]["tot_yi"]), 2),
            }

    return {
        "avg_26h1_tot_yi": round(avg_26h1, 2) if avg_26h1 else None,
        "avg_26h1_yoy_pct": round((avg_26h1 / avg_25h1 - 1) * 100, 2) if (avg_25h1 and avg_26h1) else None,
        "peak_2606_tot_yi": round(peak_2606, 2) if peak_2606 else None,
        "latest": {
            "date": str(latest["日期"].date()),
            "rz_yi": round(float(latest["rz_yi"]), 2),
            "tot_yi": round(float(latest["tot_yi"]), 2),
        },
        "recent": recent,
    }


def fetch_hk_indices_and_fx():
    res = {}
    # HSI (Sina primary, EM fallback)
    hsi, err = safe_call("hsi_sina", ak.stock_hk_index_daily_sina, symbol="HSI")
    if hsi is not None and not hsi.empty:
        hsi["date"] = pd.to_datetime(hsi["date"])
        hsi = hsi.sort_values("date")
        sub18 = hsi[hsi["date"] == pd.to_datetime("2026-12-18")]
        latest = sub18.iloc[-1] if not sub18.empty else hsi.iloc[-1]
        res["hsi"] = {"date": str(latest["date"].date()), "close": float(latest["close"]), "source": "AKShare Sina"}
    else:
        res["hsi_error"] = err

    # HSAHP (Sina primary)
    ah, err2 = safe_call("hsahp_sina", ak.stock_hk_index_daily_sina, symbol="HSAHP")
    if ah is not None and not ah.empty:
        ah["date"] = pd.to_datetime(ah["date"])
        ah = ah.sort_values("date")
        sub18 = ah[ah["date"] == pd.to_datetime("2026-12-18")]
        latest = sub18.iloc[-1] if not sub18.empty else ah.iloc[-1]
        res["hsahp"] = {"date": str(latest["date"].date()), "close": float(latest["close"]), "source": "AKShare Sina"}
    else:
        res["hsahp_error"] = err2

    # HKD/CNY FX rate
    fx_val = None
    fx_src = None
    fx_date = None
    df_fx, err3 = safe_call("boc_hkd", ak.currency_boc_sina, symbol="港币", start_date="20261201", end_date="20261220")
    if df_fx is not None and not df_fx.empty:
        col = [c for c in df_fx.columns if "折算" in c or "中间" in c]
        use_col = col[0] if col else df_fx.columns[-1]
        row = df_fx.dropna(subset=[use_col]).iloc[-1]
        raw = float(row[use_col])
        fx_val = raw / 100.0 if raw > 10 else raw
        fx_date = str(row["日期"])
        fx_src = f"AKShare currency_boc_sina ({use_col})"
    else:
        res["fx_boc_error"] = err3

    res["hkd_cny"] = {"rate": round(fx_val, 5) if fx_val else None, "date": fx_date, "source": fx_src}
    return res


def fetch_hk_stocks():
    hk_codes = {
        "02328": "中国财险",
        "02318": "中国平安H",
        "02601": "中国太保H",
        "02628": "中国人寿H",
        "01336": "新华保险H",
        "06030": "中信证券H",
        "02611": "国泰海通H",
        "01776": "广发证券H",
    }
    out = {}
    for code, name in hk_codes.items():
        df, err = safe_call(f"hk_sina_{code}", ak.stock_hk_daily, symbol=code, adjust="")
        if df is not None and not df.empty:
            df["date"] = pd.to_datetime(df["date"])
            df = df.sort_values("date")
            latest = df.iloc[-1]
            oct_end = df[df["date"] <= pd.to_datetime("2026-10-31")]
            oct_close = float(oct_end.iloc[-1]["close"]) if not oct_end.empty else None
            out[code] = {
                "name": name,
                "latest_date": str(latest["date"].date()),
                "latest_close": float(latest["close"]),
                "oct_end_close": oct_close,
                "source": "AKShare Sina",
            }
        else:
            out[code] = {"name": name, "error": err}
    return out


def fetch_eastmoney_and_reports():
    res = {}
    # 300059.SZ price history via Sina
    df, err = safe_call("300059_sina", ak.stock_zh_a_daily, symbol="sz300059", start_date="20261125", end_date="20261220", adjust="")
    if df is not None and not df.empty:
        df["date"] = pd.to_datetime(df["date"])
        df = df.sort_values("date")
        d17 = df[df["date"] == pd.to_datetime("2026-12-17")]
        latest = df.iloc[-1]
        res["300059_price"] = {
            "close_2026_12_17": float(d17.iloc[0]["close"]) if not d17.empty else None,
            "latest_date": str(latest["date"].date()),
            "latest_close": float(latest["close"]),
            "source": "AKShare Sina",
        }
    else:
        res["300059_price_error"] = err

    # 9M26 & 26H1 earnings reports via stock_yjbb_em
    for period, key in [("20260930", "yjbb_9m26"), ("20260630", "yjbb_26h1")]:
        df_y, err_y = safe_call(key, ak.stock_yjbb_em, date=period)
        if df_y is not None and not df_y.empty:
            targets = ["300059", "600030", "601211", "000776", "601688", "601318", "601319", "601601", "601628", "601336"]
            sub = df_y[df_y["股票代码"].isin(targets)]
            rec = {}
            for _, row in sub.iterrows():
                rec[row["股票代码"]] = {
                    "name": row.get("股票简称"),
                    "rev_yi": round(float(row["营业总收入-营业总收入"]) / 1e8, 2) if pd.notna(row.get("营业总收入-营业总收入")) else None,
                    "rev_yoy": round(float(row["营业总收入-同比增长"]), 2) if pd.notna(row.get("营业总收入-同比增长")) else None,
                    "np_yi": round(float(row["净利润-净利润"]) / 1e8, 2) if pd.notna(row.get("净利润-净利润")) else None,
                    "np_yoy": round(float(row["净利润-同比增长"]), 2) if pd.notna(row.get("净利润-同比增长")) else None,
                    "bvps": round(float(row["每股净资产"]), 4) if pd.notna(row.get("每股净资产")) else None,
                    "roe": round(float(row["净资产收益率"]), 2) if pd.notna(row.get("净资产收益率")) else None,
                }
            res[key] = rec

            # Broker industry aggregate from 9M26
            if period == "20260930" and "所处行业" in df_y.columns:
                brokers = df_y[df_y["所处行业"].astype(str).str.contains("证券", na=False)]
                res["brokers_9m26_agg"] = {
                    "count": int(len(brokers)),
                    "rev_sum_yi": round(float(brokers["营业总收入-营业总收入"].dropna().sum()) / 1e8, 2),
                    "np_sum_yi": round(float(brokers["净利润-净利润"].dropna().sum()) / 1e8, 2),
                }
        else:
            res[f"{key}_error"] = err_y

    # Also check 300059 valuation (PE/PB/MktCap) via stock_individual_info_em
    info, err_i = safe_call("300059_info", ak.stock_individual_info_em, symbol="300059")
    if info is not None and not info.empty:
        d_info = dict(zip(info["item"], info["value"]))
        res["300059_info"] = d_info
    else:
        res["300059_info_error"] = err_i

    return res


def compute_ah_premiums(vault, hk_stocks, actual_fx):
    dp = vault.get("daily_prices", {}).get("items", {})
    pairs = [
        ("中国人寿", "601628.SH", "02628", 84.6),
        ("新华保险", "601336.SH", "01336", 74.8),
        ("国泰海通", "601211.SH", "02611", 51.9),
        ("广发证券", "000776.SZ", "01776", 47.4),
        ("中信证券", "600030.SH", "06030", 45.2),
        ("中国平安", "601318.SH", "02318", 25.7),
        ("中国太保(补充)", "601601.SH", "02601", None),
    ]
    rows = []
    for name, a_code, h_code, claimed in pairs:
        a_close = dp.get(a_code, {}).get("close")
        h_close = hk_stocks.get(h_code, {}).get("latest_close")
        prem_report_fx = None
        prem_actual_fx = None
        if a_close and h_close:
            prem_report_fx = round((a_close / (h_close * REPORT_FX_HKDCNY) - 1) * 100, 2)
            if actual_fx:
                prem_actual_fx = round((a_close / (h_close * actual_fx) - 1) * 100, 2)
        rows.append({
            "name": name,
            "a_code": a_code,
            "h_code": h_code,
            "a_close_2026_12_18": a_close,
            "h_close_latest": h_close,
            "h_date": hk_stocks.get(h_code, {}).get("latest_date"),
            "claimed_premium_pct": claimed,
            "calc_premium_report_fx_08531_pct": prem_report_fx,
            "calc_premium_actual_fx_pct": prem_actual_fx,
            "diff_vs_actual_fx_pct": round(prem_actual_fx - claimed, 2) if (prem_actual_fx is not None and claimed is not None) else None,
        })
    return rows


def main():
    print(f"[{datetime.now().isoformat()}] Starting non-bank quantitative verification...")
    claims = json.loads(CLAIMS_PATH.read_text(encoding="utf-8"))
    vault = load_local_vault()

    print("  -> Fetching bond yields (CN 10Y/30Y, US 10Y)...")
    bonds = fetch_bond_yields()
    print("     bonds:", bonds)

    print("  -> Fetching A-share ADT (SH+SZ)...")
    adt = fetch_ashare_adt()
    print("     adt:", adt)

    print("  -> Fetching A-share margin balance...")
    margin = fetch_margin_balance()
    print("     margin:", margin)

    print("  -> Fetching HK indices (HSI, HSAHP) & HKD/CNY FX...")
    hk_idx = fetch_hk_indices_and_fx()
    print("     hk_idx:", hk_idx)

    print("  -> Fetching HK stock prices...")
    hk_stocks = fetch_hk_stocks()
    print("     hk_stocks:", {k: v.get("latest_close") for k, v in hk_stocks.items()})

    print("  -> Fetching East Money (300059) & 9M26/26H1 earnings reports...")
    em_rep = fetch_eastmoney_and_reports()
    print("     brokers_9m26_agg:", em_rep.get("brokers_9m26_agg"))
    print("     300059_price:", em_rep.get("300059_price"))

    actual_fx = hk_idx.get("hkd_cny", {}).get("rate")
    ah_premiums = compute_ah_premiums(vault, hk_stocks, actual_fx)

    # Extract 5 insurers 26H1 / 9M26 / implied 3Q26 sums from yjbb
    ins_codes = ["601318", "601319", "601601", "601628", "601336"]
    y9 = em_rep.get("yjbb_9m26", {})
    y6 = em_rep.get("yjbb_26h1", {})
    ins_profit_check = {}
    sum_26h1 = 0.0
    sum_9m26 = 0.0
    for c in ins_codes:
        np6 = y6.get(c, {}).get("np_yi")
        np9 = y9.get(c, {}).get("np_yi")
        q3 = round(np9 - np6, 2) if (np6 is not None and np9 is not None) else None
        if np6 is not None:
            sum_26h1 += np6
        if np9 is not None:
            sum_9m26 += np9
        ins_profit_check[c] = {"np_26h1_yi": np6, "np_9m26_yi": np9, "implied_q3_yi": q3}
    ins_profit_check["SUM_5"] = {
        "np_26h1_yi": round(sum_26h1, 2),
        "np_9m26_yi": round(sum_9m26, 2),
        "implied_q3_yi": round(sum_9m26 - sum_26h1, 2),
    }

    # Summarize local fundamentals for the 9 A-share targets
    local_fu = {}
    fu_items = vault.get("fundamentals", {}).get("items", {})
    dp_items = vault.get("daily_prices", {}).get("items", {})
    for code in ["601318.SH", "601319.SH", "601601.SH", "601628.SH", "601336.SH", "600030.SH", "601211.SH", "000776.SZ", "601688.SH"]:
        local_fu[code] = {
            "daily_price_2026_12_18": dp_items.get(code),
            "fundamentals_wind_2026_12_16": fu_items.get(code),
        }

    output = {
        "generated_at": datetime.now().isoformat(),
        "claims_count": len(claims),
        "bonds": bonds,
        "ashare_adt": adt,
        "margin": margin,
        "hk_indices_fx": hk_idx,
        "hk_stocks": hk_stocks,
        "ah_premiums_dual_fx": ah_premiums,
        "eastmoney_and_reports": em_rep,
        "insurers_5_profit_check": ins_profit_check,
        "local_vault_9_stocks": local_fu,
    }

    OUT_JSON_PATH.write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nSaved raw verification data to {OUT_JSON_PATH}")
    print("\n=== A/H Premium Dual-FX Summary ===")
    for r in ah_premiums:
        print(
            f"  {r['name']:10s} | A={r['a_close_2026_12_18']} | H={r['h_close_latest']} "
            f"| Claimed={r['claimed_premium_pct']}% | FX(0.8531)={r['calc_premium_report_fx_08531_pct']}% "
            f"| FX({actual_fx})={r['calc_premium_actual_fx_pct']}%"
        )
    print("\n=== 5 Insurers Profit Check (亿元) ===")
    for k, v in ins_profit_check.items():
        print(f"  {k}: {v}")


if __name__ == "__main__":
    main()
