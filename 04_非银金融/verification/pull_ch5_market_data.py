#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Pull supplementary daily OHLCV (qfq), 10Y CGB yield series (2016-2026),
159851 ETF holdings cross-check, and 2016-2026 valuation history via AKShare
(strictly tagged source='AKShare' and NEVER disguised as Wind data).
"""

import json
import time
from datetime import datetime
from pathlib import Path

import akshare as ak
import pandas as pd

OUT_DIR = Path("/Users/xing/Projects/04_非银金融/verification/ch5_market_cache")
OUT_DIR.mkdir(parents=True, exist_ok=True)


def save_df(df: pd.DataFrame, name: str):
    path = OUT_DIR / f"{name}.csv"
    df.to_csv(path, index=False, encoding="utf-8-sig")
    print(f"  [SAVED] {path.name} ({len(df)} rows)")


def main():
    meta = {"generated_at": datetime.now().isoformat(), "source": "AKShare (public exchange/Eastmoney)", "items": {}}

    # 1. Stock daily qfq OHLCV (2016-01-01 to 2026-12-22)
    stocks = {
        "300033": "同花顺",
        "300059": "东方财富",
        "600570": "恒生电子",
        "300803": "指南针",
        "000776": "广发证券",
        "601211": "国泰海通",
        "601688": "华泰证券",
        "600030": "中信证券",
        "601318": "中国平安",
        "601319": "中国人保",
        "601601": "中国太保",
        "601336": "新华保险",
        "601628": "中国人寿",
    }
    for code, name in stocks.items():
        try:
            df = ak.stock_zh_a_hist(
                symbol=code, period="daily", start_date="20160101", end_date="20261222", adjust="qfq"
            )
            if df is not None and not df.empty:
                save_df(df, f"stock_qfq_{code}")
                meta["items"][f"stock_qfq_{code}"] = {"ok": True, "rows": len(df), "last_date": str(df.iloc[-1]["日期"])}
            else:
                meta["items"][f"stock_qfq_{code}"] = {"ok": False, "error": "EMPTY"}
        except Exception as e:
            print(f"  [ERR] {code} {name}: {e}")
            meta["items"][f"stock_qfq_{code}"] = {"ok": False, "error": str(e)}
        time.sleep(0.2)

    # 2. 159851 ETF daily qfq OHLCV
    try:
        df_etf = ak.fund_etf_hist_em(
            symbol="159851", period="daily", start_date="20210101", end_date="20261222", adjust="qfq"
        )
        if df_etf is not None and not df_etf.empty:
            save_df(df_etf, "etf_qfq_159851")
            meta["items"]["etf_qfq_159851"] = {"ok": True, "rows": len(df_etf), "last_date": str(df_etf.iloc[-1]["日期"])}
        else:
            meta["items"]["etf_qfq_159851"] = {"ok": False, "error": "EMPTY"}
    except Exception as e:
        print(f"  [ERR] 159851 ETF: {e}")
        meta["items"]["etf_qfq_159851"] = {"ok": False, "error": str(e)}

    # 3. 159851 ETF holdings (2026)
    try:
        df_hold = ak.fund_portfolio_hold_em(symbol="159851", date="2026")
        if df_hold is not None and not df_hold.empty:
            save_df(df_hold, "etf_holdings_159851_2026")
            meta["items"]["etf_holdings_159851_2026"] = {"ok": True, "rows": len(df_hold)}
        else:
            meta["items"]["etf_holdings_159851_2026"] = {"ok": False, "error": "EMPTY"}
    except Exception as e:
        print(f"  [ERR] 159851 holdings: {e}")
        meta["items"]["etf_holdings_159851_2026"] = {"ok": False, "error": str(e)}

    # 4. CSI 300 daily index & SH/SZ total turnover proxy
    for idx_code, idx_name in [("sh000300", "沪深300"), ("sh000001", "上证指数"), ("sz399001", "深证成指")]:
        try:
            df_idx = ak.stock_zh_index_daily_em(symbol=idx_code)
            if df_idx is not None and not df_idx.empty:
                df_idx = df_idx[df_idx["date"] >= "2016-01-01"].copy()
                save_df(df_idx, f"index_{idx_code}")
                meta["items"][f"index_{idx_code}"] = {"ok": True, "rows": len(df_idx), "last_date": str(df_idx.iloc[-1]["date"])}
        except Exception as e:
            print(f"  [ERR] {idx_code} {idx_name}: {e}")
            meta["items"][f"index_{idx_code}"] = {"ok": False, "error": str(e)}

    # 5. China 10Y CGB yield series (2016-2026)
    try:
        df_bond = ak.bond_zh_us_rate(start_date="20160101")
        if df_bond is not None and not df_bond.empty:
            save_df(df_bond, "bond_zh_us_rate_2016_2026")
            meta["items"]["bond_zh_us_rate_2016_2026"] = {
                "ok": True,
                "rows": len(df_bond),
                "last_date": str(df_bond.iloc[-1]["日期"]),
            }
    except Exception as e:
        print(f"  [ERR] bond_zh_us_rate: {e}")
        meta["items"]["bond_zh_us_rate_2016_2026"] = {"ok": False, "error": str(e)}

    # 6. Historical PE/PB for fintech & brokers (check Eastmoney valuation history)
    for code in ["300059", "300033", "600570", "300803"]:
        try:
            df_val = ak.stock_zh_valuation_baidu(symbol=code, indicator="市盈率(TTM)", period="全部")
            if df_val is not None and not df_val.empty:
                save_df(df_val, f"pe_ttm_baidu_{code}")
                meta["items"][f"pe_ttm_baidu_{code}"] = {"ok": True, "rows": len(df_val)}
        except Exception as e:
            print(f"  [ERR] pe_ttm_baidu {code}: {e}")
            meta["items"][f"pe_ttm_baidu_{code}"] = {"ok": False, "error": str(e)}
        time.sleep(0.15)

    (OUT_DIR / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print("Done saving market cache.")


if __name__ == "__main__":
    main()
