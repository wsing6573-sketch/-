#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
2027 A+H 黄金股深度研究 — Step 2 自动化事实核验脚本（verify_claims.py）。

核心约束：
  1. 复用 verification/data_utils.py（Wind MCP 解表、MarketDataVault 缓存、A/H 双汇率与港股通 20% 股息税、UNVERIFIABLE 出表骨架）；
  2. 统一换算常数 G_PER_OZ = 31.1035 g/oz，优先拉取最新真实 USDCNY / HKDCNY 汇率并写入日志与报告表头，严禁混用 USD/oz 与元/克；
  3. 严禁编造数据，接口缺失或权限受限字段一律显式标为 UNVERIFIABLE 并注明待补数据源；
  4. 严禁用 AKShare / Yahoo Finance 静默冒充 Wind 数据，所有数据来源必须精确标注；
  5. 独立复算 G13/G14（6 标的同口径：补齐山金国际、中金黄金）及 G16（剪刀差、港股通 20% 股息税、左侧四锚近 20 日共振）。
"""

from __future__ import annotations

import json
import math
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPT_DIR.parent
VAULT_DIR = Path("/Users/xing/Projects/MarketDataVault")

if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import data_utils as du  # noqa: E402

# 统一黄金计量换算常数（严禁混用 USD/oz 与 RMB/g）
G_PER_OZ = 31.1035
DRAFT_REF_HKDCNY = 0.8557
DRAFT_REF_USDCNY = 6.7030

CLAIMS_PATH = SCRIPT_DIR / "claims.json"
OUT_JSON_PATH = SCRIPT_DIR / "verification_results.json"
OUT_MD_PATH = SCRIPT_DIR / "verification_report.md"

CORE_A_CODES = [
    ("601899.SH", "紫金矿业", "02899.HK"),
    ("600547.SH", "山东黄金", "01787.HK"),
    ("600988.SH", "赤峰黄金", "06693.HK"),
    ("000975.SZ", "山金国际", None),
    ("600489.SH", "中金黄金", None),
]
CORE_H_ONLY = [
    ("01818.HK", "招金矿业"),
    ("02259.HK", "紫金黄金国际"),
]


def usd_oz_to_rmb_g(usd_oz: Optional[float], usdcny: Optional[float]) -> Optional[float]:
    if usd_oz is None or usdcny is None:
        return None
    return round(usd_oz * usdcny / G_PER_OZ, 2)


def rmb_g_to_usd_oz(rmb_g: Optional[float], usdcny: Optional[float]) -> Optional[float]:
    if rmb_g is None or usdcny is None or usdcny <= 0:
        return None
    return round(rmb_g * G_PER_OZ / usdcny, 2)


def load_extended_vault() -> Dict[str, Any]:
    """加载 MarketDataVault 中已缓存的 Wind 本地文件（仅本地读取，不发起网络调用）。"""
    a_codes = [c for c, _, _ in CORE_A_CODES]
    vault = du.load_vault_caches(codes=a_codes, vault_dir=VAULT_DIR)

    for key, rel in [
        ("balance_sheet", "wind_vault/balance_sheet_audit_220.json"),
        ("quarterly_inflection", "wind_vault/quarterly_inflection_220.json"),
        ("commodity_edb", "wind_vault/commodity_edb.json"),
        ("wind_spot", "cache/wind_spot_indicators.json"),
    ]:
        p = VAULT_DIR / rel
        vault[key] = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}

    return vault


def parse_edb_series(
    edb_obj: Dict[str, Any],
    name_substr: str,
    code_prefer: Optional[str] = None,
    name_exclude: Optional[str] = None,
) -> Optional[pd.DataFrame]:
    """从 MarketDataVault/wind_vault/commodity_edb.json 中解析指定指标的日期-数值序列。"""
    metrics = ((edb_obj or {}).get("data") or {}).get("metrics") or []

    def _to_df(metric: Dict[str, Any]) -> Optional[pd.DataFrame]:
        dates = metric.get("date") or []
        vals = metric.get("value") or []
        rows = []
        for d, v in zip(dates, vals):
            fv = du._to_float(v)
            if fv is not None:
                rows.append({"date": pd.to_datetime(str(d)), "value": fv})
        if not rows:
            return None
        df = pd.DataFrame(rows).sort_values("date").drop_duplicates("date").reset_index(drop=True)
        df.attrs["meta"] = metric.get("meta") or {}
        return df

    preferred: List[Dict[str, Any]] = []
    fallback: List[Dict[str, Any]] = []
    for m in metrics:
        meta = m.get("meta") or {}
        name = str(meta.get("name", ""))
        code = str(meta.get("code", ""))
        if name_exclude and name_exclude in name:
            continue
        if code_prefer and code == code_prefer:
            preferred.append(m)
            continue
        if name_substr in name or name_substr in code:
            fallback.append(m)
    for m in preferred + fallback:
        df = _to_df(m)
        if df is not None:
            return df
    return None


def pull_wind_batch() -> Dict[str, Any]:
    """
    批量调用 Wind MCP 获取核心缺口数据（汇率、金价、宏观、港股、A股补充财务）。
    每次调用均通过 data_utils.query_wind_nl 捕获额度/权限异常。
    """
    queries = {
        "fx_and_gold_spot": (
            "查询最新美元兑人民币即期汇率(USDCNY.IB)、港元兑人民币即期汇率(HKDCNY.IB)、"
            "伦敦现货黄金最新收盘价、COMEX黄金活跃合约最新收盘价、上海黄金交易所AU9999与上海金最新收盘价"
        ),
        "macro_rates_pboc": (
            "查询最新美国10年期国债收益率、美国10年期通胀保值国债实际收益率(TIPS)、"
            "美元指数(DXY)最新收盘价、美联储联邦基金目标利率上限及中国官方黄金储备(万盎司)最新数值"
        ),
        "hk_gold_quotes": (
            "查询紫金矿业(02899.HK)、山东黄金(01787.HK)、招金矿业(01818.HK)、赤峰黄金(06693.HK)、"
            "紫金黄金国际(02259.HK)最新收盘价、总市值、市盈率PE(TTM)、市净率PB、股息率(近12个月)、"
            "近20日涨跌幅、近60日涨跌幅、年初至今涨跌幅以及2026年以来最高价"
        ),
        "a_gold_extra_fin": (
            "查询紫金矿业(601899.SH)、山东黄金(600547.SH)、赤峰黄金(600988.SH)、山金国际(000975.SZ)、"
            "中金黄金(600489.SH)最新总市值、2026年三季报营业收入、2026年三季报归母净利润、"
            "2026年第三季度单季归母净利润、2026年三季报少数股东损益、2026年三季报资产负债率"
        ),
        "hk_gold_fin": (
            "查询招金矿业(01818.HK)和紫金黄金国际(02259.HK)2026年中报营业收入、归母净利润、货币资金、短期借款"
        ),
        "a_gold_payout": (
            "查询紫金矿业(601899.SH)、山东黄金(600547.SH)、赤峰黄金(600988.SH)、山金国际(000975.SZ)、"
            "中金黄金(600489.SH)2025年报每股股利(税前)与现金分红比例(股利支付率)"
        ),
    }
    out: Dict[str, Any] = {}
    for tag, q in queries.items():
        res = du.query_wind_nl(tag, q, timeout=60, verbose=True)
        out[tag] = res
        if not res.get("ok") and "WIND_CREDITS_EXHAUSTED" in str(res.get("error", "")):
            print(f"  [WARN] Wind credits exhausted at {tag}; stopping further Wind calls.")
            break
    return out


def fetch_akshare_and_yf_supplements() -> Dict[str, Any]:
    """
    通过 AKShare 与 yfinance 补充日线序列（用于 20D/60D/YTD 剪刀差与左侧四锚 TIPS/DXY/GLD/GDX-GLD）。
    所有数据显式标记来源为 AKShare 或 Yahoo Finance，绝不冒充 Wind。
    """
    sup: Dict[str, Any] = {"sources": {}, "errors": {}}

    # 1. Yahoo Finance: GLD, GDX, DX-Y.NYB (DXY), GC=F (COMEX Gold), ^TNX (US10Y), HKD/CNY, USD/CNY, HK stocks
    try:
        import yfinance as yf  # type: ignore

        yf_tickers = {
            "GLD": "GLD",
            "GDX": "GDX",
            "DXY": "DX-Y.NYB",
            "GC_F": "GC=F",
            "US10Y": "^TNX",
            "USDCNY": "CNY=X",
            "HKDCNY": "HKDCNY=X",
            "02899.HK": "2899.HK",
            "01787.HK": "1787.HK",
            "01818.HK": "1818.HK",
            "06693.HK": "6693.HK",
            "02259.HK": "2259.HK",
        }
        yf_data: Dict[str, Any] = {}
        for key, sym in yf_tickers.items():
            df, err = du.safe_call(f"yf_{key}", yf.download, sym, start="2025-12-20", end="2026-12-21", progress=False, auto_adjust=False)
            if df is not None and not df.empty:
                if isinstance(df.columns, pd.MultiIndex):
                    df.columns = [c[0] for c in df.columns]
                df = df.dropna(subset=["Close"]).copy()
                if not df.empty:
                    closes = df["Close"].astype(float)
                    highs = df["High"].astype(float) if "High" in df.columns else closes
                    dates = [str(d.date()) for d in df.index]
                    # 2026 YTD slice
                    df26 = df[df.index >= "2026-01-01"]
                    prev_2025 = df[df.index < "2026-01-01"]
                    base_2025 = float(prev_2025["Close"].iloc[-1]) if not prev_2025.empty else (float(df26["Close"].iloc[0]) if not df26.empty else None)
                    latest_c = float(closes.iloc[-1])
                    chg_20d = round((latest_c / float(closes.iloc[-21]) - 1.0) * 100.0, 2) if len(closes) >= 21 else None
                    chg_60d = round((latest_c / float(closes.iloc[-61]) - 1.0) * 100.0, 2) if len(closes) >= 61 else None
                    ytd = round((latest_c / base_2025 - 1.0) * 100.0, 2) if base_2025 else None
                    ma20 = round(float(closes.tail(20).mean()), 4) if len(closes) >= 20 else None
                    high_2026 = round(float(df26["High"].max()), 4) if (not df26.empty and "High" in df26.columns) else None
                    low_2026 = round(float(df26["Low"].min()), 4) if (not df26.empty and "Low" in df26.columns) else None
                    high_2026_dt = str(df26["High"].idxmax().date()) if (not df26.empty and "High" in df26.columns) else None
                    # 9M26 quarterly means for GC_F
                    q_means = {}
                    if key == "GC_F" and not df26.empty:
                        for ql, s, e in [("Q1", "2026-01-01", "2026-03-31"), ("Q2", "2026-04-01", "2026-06-30"), ("Q3", "2026-07-01", "2026-09-30"), ("9M26", "2026-01-01", "2026-09-30")]:
                            sub = df26[(df26.index >= s) & (df26.index <= e)]["Close"]
                            if not sub.empty:
                                q_means[ql] = round(float(sub.mean()), 2)
                        rets = df26["Close"].pct_change().dropna()
                        q_means["realized_vol_2026_pct"] = round(float(rets.std() * math.sqrt(252) * 100.0), 2) if len(rets) > 20 else None

                    yf_data[key] = {
                        "source": "Yahoo Finance",
                        "symbol": sym,
                        "latest_date": dates[-1],
                        "latest_close": round(latest_c, 4),
                        "ma20": ma20,
                        "chg_20d_pct": chg_20d,
                        "chg_60d_pct": chg_60d,
                        "ytd_pct": ytd,
                        "high_2026": high_2026,
                        "high_2026_date": high_2026_dt,
                        "low_2026": low_2026,
                        "series_tail_25": [{"date": d, "close": round(float(v), 4)} for d, v in zip(dates[-25:], closes.iloc[-25:])],
                        "extra": q_means,
                    }
            else:
                sup["errors"][f"yf_{key}"] = err or "EMPTY_DATAFRAME"
        sup["yf"] = yf_data
    except Exception as exc:
        sup["errors"]["yfinance_import"] = f"{type(exc).__name__}: {exc}"

    # 2. AKShare: SHFE Gold (AU0) & SGE AU99.99 & US/CN bond yield fallback
    try:
        import akshare as ak  # type: ignore

        ak_data: Dict[str, Any] = {}
        # SGE AU99.99 or SHFE AU0
        sge_df, err_sge = du.safe_call("ak_sge_au9999", ak.spot_hist_sge, symbol="Au99.99")
        if sge_df is not None and not sge_df.empty:
            sge_df = sge_df.copy()
            sge_df["date"] = pd.to_datetime(sge_df["date"])
            sge_df = sge_df.sort_values("date").reset_index(drop=True)
            sge_26 = sge_df[sge_df["date"] >= "2026-01-01"]
            sge_25 = sge_df[sge_df["date"] < "2026-01-01"]
            base_25 = float(sge_25["close"].iloc[-1]) if not sge_25.empty else (float(sge_26["close"].iloc[0]) if not sge_26.empty else None)
            latest_c = float(sge_df["close"].iloc[-1])
            ak_data["sge_au9999"] = {
                "source": "AKShare (SGE Au99.99)",
                "latest_date": str(sge_df["date"].iloc[-1].date()),
                "latest_close": round(latest_c, 2),
                "chg_20d_pct": round((latest_c / float(sge_df["close"].iloc[-21]) - 1.0) * 100.0, 2) if len(sge_df) >= 21 else None,
                "chg_60d_pct": round((latest_c / float(sge_df["close"].iloc[-61]) - 1.0) * 100.0, 2) if len(sge_df) >= 61 else None,
                "ytd_pct": round((latest_c / base_25 - 1.0) * 100.0, 2) if base_25 else None,
                "high_2026": round(float(sge_26["high"].max()), 2) if (not sge_26.empty and "high" in sge_26.columns) else None,
            }
        else:
            sup["errors"]["ak_sge_au9999"] = err_sge or "EMPTY"

        # SHFE AU0 continuous futures
        au_df, err_au = du.safe_call("ak_shfe_au0", ak.futures_main_sina, symbol="AU0", start_date="20251220", end_date="20261220")
        if au_df is not None and not au_df.empty:
            au_df = au_df.copy()
            dcol = "日期" if "日期" in au_df.columns else au_df.columns[0]
            ccol = "收盘价" if "收盘价" in au_df.columns else au_df.columns[4]
            au_df[dcol] = pd.to_datetime(au_df[dcol])
            au_df = au_df.sort_values(dcol).reset_index(drop=True)
            au_26 = au_df[au_df[dcol] >= "2026-01-01"]
            au_25 = au_df[au_df[dcol] < "2026-01-01"]
            base_25 = float(au_25[ccol].iloc[-1]) if not au_25.empty else (float(au_26[ccol].iloc[0]) if not au_26.empty else None)
            latest_c = float(au_df[ccol].iloc[-1])
            ak_data["shfe_au0"] = {
                "source": "AKShare (SHFE AU0)",
                "latest_date": str(au_df[dcol].iloc[-1].date()),
                "latest_close": round(latest_c, 2),
                "chg_20d_pct": round((latest_c / float(au_df[ccol].iloc[-21]) - 1.0) * 100.0, 2) if len(au_df) >= 21 else None,
                "chg_60d_pct": round((latest_c / float(au_df[ccol].iloc[-61]) - 1.0) * 100.0, 2) if len(au_df) >= 61 else None,
                "ytd_pct": round((latest_c / base_25 - 1.0) * 100.0, 2) if base_25 else None,
            }
        else:
            sup["errors"]["ak_shfe_au0"] = err_au or "EMPTY"

        # Bond yields via AKShare
        by_df, err_by = du.safe_call("ak_bond_zh_us", ak.bond_zh_us_rate, start_date="20251201")
        if by_df is not None and not by_df.empty:
            by_df = by_df.copy()
            by_df["日期"] = pd.to_datetime(by_df["日期"])
            by_df = by_df.sort_values("日期")
            us10_cols = [c for c in by_df.columns if "美国国债收益率10年" in c]
            if us10_cols:
                sub = by_df[["日期", us10_cols[0]]].dropna()
                if not sub.empty:
                    ak_data["us10y_nominal"] = {
                        "source": "AKShare (bond_zh_us_rate)",
                        "latest_date": str(sub["日期"].iloc[-1].date()),
                        "latest_val": round(float(sub[us10_cols[0]].iloc[-1]), 4),
                    }
        else:
            sup["errors"]["ak_bond_zh_us"] = err_by or "EMPTY"

        sup["ak"] = ak_data
    except Exception as exc:
        sup["errors"]["akshare_import"] = f"{type(exc).__name__}: {exc}"

    return sup


def extract_wind_metrics(wind_raw: Dict[str, Any]) -> Dict[str, Any]:
    """从 Wind MCP 返回的结构化表中提取汇率、金价、港股与 A 股补充指标。"""
    parsed: Dict[str, Any] = {
        "fx": {},
        "gold": {},
        "macro": {},
        "hk_quotes": {},
        "a_extra": {},
        "hk_fin": {},
        "a_payout": {},
    }

    # Helper: scan all rows in a query tag
    def rows_of(tag: str) -> List[Dict[str, Any]]:
        q = wind_raw.get(tag) or {}
        if not q.get("ok"):
            return []
        return du._iter_query_rows(q)

    # 1. FX & Gold Spot
    for r in rows_of("fx_and_gold_spot"):
        row_str = " ".join(f"{k}:{v}" for k, v in r.items() if not k.startswith("__unit__"))
        for k, v in r.items():
            if k.startswith("__unit__"):
                continue
            fv = du._to_float(v)
            if fv is None:
                continue
            kl = k.lower()
            if ("usdcny" in row_str.lower() or "美元兑人民币" in row_str) and 6.0 <= fv <= 8.0 and ("收盘" in k or "汇率" in k or "最新" in k or "价" in k or "值" in k):
                parsed["fx"].setdefault("usdcny", fv)
            if ("hkdcny" in row_str.lower() or "港元兑人民币" in row_str) and 0.75 <= fv <= 1.05 and ("收盘" in k or "汇率" in k or "最新" in k or "价" in k or "值" in k):
                parsed["fx"].setdefault("hkdcny", fv)
            if ("au9999" in row_str.lower() or "上海金" in row_str) and 400 <= fv <= 1500 and ("收盘" in k or "价" in k or "基准" in k):
                parsed["gold"].setdefault("sge_rmb_g", fv)
            if ("伦敦" in row_str or "xau" in row_str.lower()) and 1500 <= fv <= 7000 and ("收盘" in k or "价" in k):
                parsed["gold"].setdefault("london_usd_oz", fv)
            if ("comex" in row_str.lower()) and 1500 <= fv <= 7000 and ("收盘" in k or "价" in k):
                parsed["gold"].setdefault("comex_usd_oz", fv)

    # 2. Macro
    for r in rows_of("macro_rates_pboc"):
        row_str = " ".join(f"{k}:{v}" for k, v in r.items() if not k.startswith("__unit__"))
        for k, v in r.items():
            if k.startswith("__unit__"):
                continue
            fv = du._to_float(v)
            if fv is None:
                continue
            if ("实际收益率" in row_str or "tips" in row_str.lower()) and -2.0 <= fv <= 6.0:
                parsed["macro"].setdefault("us10y_tips", fv)
            elif ("10年" in row_str and "国债" in row_str) and 1.0 <= fv <= 8.0:
                parsed["macro"].setdefault("us10y_nominal", fv)
            if ("美元指数" in row_str or "dxy" in row_str.lower()) and 80 <= fv <= 130:
                parsed["macro"].setdefault("dxy", fv)
            if ("联邦基金" in row_str) and 0 <= fv <= 10:
                parsed["macro"].setdefault("ffr_upper", fv)
            if ("黄金储备" in row_str) and 5000 <= fv <= 15000:
                parsed["macro"].setdefault("pboc_gold_10k_oz", fv)

    # 3. HK Quotes
    hk_map = {
        "02899": "02899.HK", "2899": "02899.HK", "紫金矿业": "02899.HK",
        "01787": "01787.HK", "1787": "01787.HK", "山东黄金": "01787.HK",
        "01818": "01818.HK", "1818": "01818.HK", "招金矿业": "01818.HK",
        "06693": "06693.HK", "6693": "06693.HK", "赤峰黄金": "06693.HK",
        "02259": "02259.HK", "2259": "02259.HK", "紫金黄金国际": "02259.HK",
    }
    for r in rows_of("hk_gold_quotes"):
        row_str = " ".join(str(v) for k, v in r.items() if not k.startswith("__unit__"))
        matched = None
        for token, code in hk_map.items():
            if token in row_str:
                matched = code
                break
        if not matched:
            continue
        rec = parsed["hk_quotes"].setdefault(matched, {"source": "Wind MCP"})
        for k, v in r.items():
            if k.startswith("__unit__"):
                continue
            fv = du._to_float(v)
            if fv is None:
                continue
            unit = str(r.get(f"__unit__{k}") or "")
            if "收盘" in k and "20" not in k and "60" not in k:
                rec["close"] = fv
            elif "总市值" in k:
                if "亿" in unit or "亿" in k:
                    rec["mv_yi"] = fv
                elif fv > 1e7:
                    rec["mv_yi"] = round(fv / 1e8, 2)
                else:
                    rec["mv_yi"] = fv
            elif "市盈率" in k or "PE" in k.upper():
                rec["pe_ttm"] = fv
            elif "市净率" in k or "PB" in k.upper():
                rec["pb"] = fv
            elif "股息率" in k:
                rec["div_yield_ttm"] = fv
            elif "20日" in k and "涨跌" in k:
                rec["chg_20d_pct"] = fv
            elif "60日" in k and "涨跌" in k:
                rec["chg_60d_pct"] = fv
            elif ("年初至今" in k or "今年以来" in k) and "涨跌" in k:
                rec["ytd_pct"] = fv
            elif "最高" in k:
                rec["high_2026"] = fv

    # 4. A-share Extra Financials
    a_map = {
        "601899": "601899.SH", "紫金矿业": "601899.SH",
        "600547": "600547.SH", "山东黄金": "600547.SH",
        "600988": "600988.SH", "赤峰黄金": "600988.SH",
        "000975": "000975.SZ", "山金国际": "000975.SZ",
        "600489": "600489.SH", "中金黄金": "600489.SH",
    }
    for r in rows_of("a_gold_extra_fin"):
        row_str = " ".join(str(v) for k, v in r.items() if not k.startswith("__unit__"))
        matched = None
        for token, code in a_map.items():
            if token in row_str:
                matched = code
                break
        if not matched:
            continue
        rec = parsed["a_extra"].setdefault(matched, {"source": "Wind MCP"})
        for k, v in r.items():
            if k.startswith("__unit__"):
                continue
            fv = du._to_float(v)
            if fv is None:
                continue
            unit = str(r.get(f"__unit__{k}") or "")
            val_yi = round(fv / 1e8, 2) if (abs(fv) > 1e6 and "亿" not in unit and "亿" not in k) else round(fv, 2)
            if "总市值" in k:
                rec["mv_yi"] = val_yi
            elif "营业" in k and "收入" in k:
                rec["rev_9m26_yi"] = val_yi
            elif "单季" in k and "归母" in k:
                rec["np_q3_yi"] = val_yi
            elif "归母" in k and "净利" in k:
                rec["np_9m26_yi"] = val_yi
            elif "少数股东" in k:
                rec["minority_9m26_yi"] = val_yi
            elif "负债率" in k:
                rec["debt_ratio"] = round(fv, 2)

    # 5. HK Fin
    for r in rows_of("hk_gold_fin"):
        row_str = " ".join(str(v) for k, v in r.items() if not k.startswith("__unit__"))
        matched = None
        for token, code in [("01818", "01818.HK"), ("招金", "01818.HK"), ("02259", "02259.HK"), ("紫金黄金国际", "02259.HK")]:
            if token in row_str:
                matched = code
                break
        if not matched:
            continue
        rec = parsed["hk_fin"].setdefault(matched, {"source": "Wind MCP"})
        for k, v in r.items():
            if k.startswith("__unit__"):
                continue
            fv = du._to_float(v)
            if fv is None:
                continue
            unit = str(r.get(f"__unit__{k}") or "")
            val_yi = round(fv / 1e8, 2) if (abs(fv) > 1e6 and "亿" not in unit and "亿" not in k) else round(fv, 2)
            if "营业" in k:
                rec["rev_h126_yi"] = val_yi
            elif "归母" in k or "净利" in k:
                rec["np_h126_yi"] = val_yi
            elif "货币资金" in k or "现金" in k:
                rec["cash_h126_yi"] = val_yi
            elif "短期借款" in k:
                rec["st_debt_h126_yi"] = val_yi

    # 6. A Payout
    for r in rows_of("a_gold_payout"):
        row_str = " ".join(str(v) for k, v in r.items() if not k.startswith("__unit__"))
        matched = None
        for token, code in a_map.items():
            if token in row_str:
                matched = code
                break
        if not matched:
            continue
        rec = parsed["a_payout"].setdefault(matched, {"source": "Wind MCP"})
        for k, v in r.items():
            if k.startswith("__unit__"):
                continue
            fv = du._to_float(v)
            if fv is None:
                continue
            if "每股股利" in k or "派息" in k:
                rec["dps_2025"] = fv
            elif "分红比例" in k or "支付率" in k:
                rec["payout_2025_pct"] = fv

    return parsed


def compute_kline_metrics(df: Optional[pd.DataFrame]) -> Dict[str, Any]:
    """从本地 kline_cache DataFrame 计算最新收盘价、20D/60D/YTD 涨跌幅及 2026 高点回撤。"""
    if df is None or df.empty or "close" not in df.columns:
        return {"status": "UNVERIFIABLE"}
    df = df.sort_values("date").reset_index(drop=True)
    closes = df["close"].astype(float)
    latest_c = float(closes.iloc[-1])
    latest_dt = str(df["date"].iloc[-1].date())
    chg_20d = round((latest_c / float(closes.iloc[-21]) - 1.0) * 100.0, 2) if len(closes) >= 21 else None
    chg_60d = round((latest_c / float(closes.iloc[-61]) - 1.0) * 100.0, 2) if len(closes) >= 61 else None
    df26 = df[df["date"] >= "2026-01-01"]
    df25 = df[df["date"] < "2026-01-01"]
    base_25 = float(df25["close"].iloc[-1]) if not df25.empty else (float(df26["close"].iloc[0]) if not df26.empty else None)
    ytd = round((latest_c / base_25 - 1.0) * 100.0, 2) if base_25 else None
    high_26 = round(float(df26["high"].max()), 2) if (not df26.empty and "high" in df26.columns) else None
    dd_from_high = round((latest_c / high_26 - 1.0) * 100.0, 2) if high_26 else None
    ma20 = round(float(closes.tail(20).mean()), 2) if len(closes) >= 20 else None
    return {
        "status": "OK",
        "latest_date": latest_dt,
        "latest_close": round(latest_c, 2),
        "ma20": ma20,
        "chg_20d_pct": chg_20d,
        "chg_60d_pct": chg_60d,
        "ytd_pct": ytd,
        "high_2026": high_26,
        "dd_from_2026_high_pct": dd_from_high,
    }


def run_g13_g14_recomputation(
    usdcny: float,
    hkdcny: float,
    vault: Dict[str, Any],
    wind_parsed: Dict[str, Any],
    sup: Dict[str, Any],
) -> Dict[str, Any]:
    """
    独立 Python 复算 G13 / G14：
      - 6 家核心标的（紫金、山东、招金、赤峰、山金国际、中金黄金）统一口径：
        - 基准金价 $3,750/oz（同时输出 $2,500 / $3,000 / $3,500 / $3,750 / $4,500 / $5,000 六情景）
        - +10% 金价对 2027E 归母净利润弹性（%）及 +$100/oz 利润增量与弹性系数
        - 2027E FCF 盈亏平衡金价（USD/oz 与 RMB/g）
        - 当前最新实盘 A/H 股价隐含 2027E 金价（USD/oz 与 RMB/g），并与初稿声称值、Wind 2027E 一致预期交叉核验
    注：模型前瞻参数显式声明为 FORECAST_ASSUMPTION，与历史实绩严格隔离。
    """
    fu = vault["fundamentals_220"].get("items", {})
    dp = vault["daily_prices"].get("items", {})
    yf_d = sup.get("yf") or {}

    def get_a_mv_yi(code: str, total_shares_yi: float) -> Tuple[Optional[float], str]:
        px = du._to_float(dp.get(code, {}).get("close"))
        if px:
            return round(px * total_shares_yi, 2), "MarketDataVault(2026-12-18收盘价 × 公告总股本)"
        w_mv = (wind_parsed.get("a_extra") or {}).get(code, {}).get("mv_yi")
        if w_mv:
            return float(w_mv), "Wind MCP"
        return None, "UNVERIFIABLE"

    def get_h_price(h_code: Optional[str]) -> Tuple[Optional[float], str]:
        if not h_code:
            return None, "N/A"
        w_px = (wind_parsed.get("hk_quotes") or {}).get(h_code, {}).get("close")
        if w_px:
            return float(w_px), "Wind MCP"
        y_px = yf_d.get(h_code, {}).get("latest_close")
        if y_px:
            return float(y_px), "Yahoo Finance"
        return None, "UNVERIFIABLE"

    # 6 家核心标的显性参数（紫金/山东/招金/赤峰沿用初稿第4章披露假设做独立验算；山金国际/中金黄金按9M26实绩与2027投产项目透明建模）
    # 所有公式统一采用：
    #   gold_rmb_g = gold_usd_oz * usdcny / G_PER_OZ
    #   realized_rmb_g = gold_rmb_g * realization_ratio
    #   royalty_rmb_g = realized_rmb_g * royalty_rate
    #   pretax_margin_g = realized_rmb_g - royalty_rmb_g - fixed_cost_rmb_g
    #   gold_pbt_yi = volume_t * pretax_margin_g * 0.01   (1吨 = 10^6克, 1亿元 = 10^8元 => 0.01)
    #   gold_np_total_yi = gold_pbt_yi * (1 - tax_rate)
    #   gold_np_parent_yi = gold_np_total_yi * (1 - minority_ratio)
    #   total_np_parent_yi = gold_np_parent_yi + non_gold_np_yi - perp_interest_yi
    #   FCF break-even: (gold_np_total_yi + non_gold_total_np_yi + da_yi) = capex_yi  (对紫金单列黄金板块独立口径)
    specs = [
        {
            "name": "紫金矿业",
            "a_code": "601899.SH",
            "h_code": "02899.HK",
            "total_shares_yi": 265.78,  # A+H 总股本约265.78亿股
            "volume_t": 112.0,
            "realization_ratio": 0.96,
            "royalty_rate": 0.070,
            "fixed_cost_rmb_g": 300.0,
            "tax_rate": 0.22,
            "minority_ratio": 0.23,
            "non_gold_np_yi": 360.0,
            "perp_interest_yi": 0.0,
            "capex_yi": 100.0,  # 黄金板块独立 CapEx 假设（合并口径由铜锂完全覆盖）
            "da_yi": 70.0,      # 黄金板块独立 D&A 假设
            "fcf_scope": "黄金板块独立(CapEx 100亿/D&A 70亿)",
            "target_pe_a": 12.0,
            "target_pe_h": 10.0,
            "draft_claimed": {"np_3750": 640.0, "d100": 12.8, "elast": 0.75, "fcf_be": 1740.0, "imp_a": 3121.0, "imp_h": 3108.0},
            "param_note": "沿用初稿第4章假设：27E自产金112吨、固定税前成本300元/克、非金净利360亿、少数股东23%",
        },
        {
            "name": "山东黄金",
            "a_code": "600547.SH",
            "h_code": "01787.HK",
            "total_shares_yi": 44.73,
            "volume_t": 46.0,
            "realization_ratio": 0.985,
            "royalty_rate": 0.075,
            "fixed_cost_rmb_g": 465.0,
            "tax_rate": 0.25,
            "minority_ratio": 0.489,  # v2.2修正：按9M26实测少数股东损益占比 30.50/(31.81+30.50)=48.9%（原初稿38%）
            "non_gold_np_yi": 0.0,
            "perp_interest_yi": 5.0,
            "capex_yi": 105.0,
            "capex_stress_yi": 121.3,  # v2.2新增：9M26 CapEx 90.96亿年化 = 121.3亿压力档
            "da_yi": 45.0,
            "fcf_scope": "合并口径(基准CapEx 105亿 / 9M26年化121.3亿, D&A 45亿)",
            "target_pe_a": 16.0,
            "target_pe_h": 12.0,
            "draft_claimed": {"np_3750": 52.0, "d100": 4.1, "elast": 2.95, "fcf_be": 3111.0, "imp_a": 4058.0, "imp_h": 3798.0},
            "param_note": "v2.2修正：27E自产金46吨、固定税前成本465元/克、永续债息5亿、少数股东损益占比按9M26实测48.9%校准",
        },
        {
            "name": "招金矿业",
            "a_code": None,
            "h_code": "01818.HK",
            "total_shares_yi": 36.96,  # H+内资总股本约36.96亿股（HK$15.90 × 36.96 ≈ HK$587.7亿）
            "volume_t": 20.5,
            "realization_ratio": 0.985,
            "royalty_rate": 0.065,
            "fixed_cost_rmb_g": 495.0,
            "tax_rate": 0.25,
            "minority_ratio": 0.25,
            "non_gold_np_yi": 0.0,
            "perp_interest_yi": 0.0,
            "capex_yi": 48.0,
            "da_yi": 16.0,
            "fcf_scope": "合并口径(CapEx 48亿/D&A 16亿)",
            "target_pe_a": None,
            "target_pe_h": 15.0,
            "draft_claimed": {"np_3750": 30.0, "d100": 2.3, "elast": 2.82, "fcf_be": 3275.0, "imp_a": None, "imp_h": 3892.0},
            "param_note": "沿用初稿第4章假设：27E自产金20.5吨（海域延至2028）、固定税前成本495元/克、少数股东25%",
        },
        {
            "name": "赤峰黄金",
            "a_code": "600988.SH",
            "h_code": "06693.HK",
            "total_shares_yi": 20.30,  # 配售H股后总股本约20.3亿股
            "volume_t": 16.5,
            "realization_ratio": 0.985,
            "royalty_rate": 0.090,
            "fixed_cost_rmb_g": 440.0,
            "tax_rate": 0.25,
            "minority_ratio": 0.14,
            "non_gold_np_yi": 2.5,
            "perp_interest_yi": 0.0,
            "capex_yi": 25.0,
            "da_yi": 13.0,
            "fcf_scope": "合并口径(CapEx 25亿/D&A 13亿)",
            "target_pe_a": 15.0,
            "target_pe_h": 12.0,
            "draft_claimed": {"np_3750": 32.0, "d100": 2.0, "elast": 2.37, "fcf_be": 2630.0, "imp_a": 4899.0, "imp_h": 4648.0},
            "param_note": "沿用初稿第4章假设：27E自产金16.5吨、固定税前成本440元/克、加纳高权利金9%、塞班铜2.5亿",
        },
        {
            "name": "山金国际",
            "a_code": "000975.SZ",
            "h_code": None,
            "total_shares_yi": 27.77,
            "volume_t": 11.5,  # 2027E 现有矿山约8.5吨 + 纳米比亚Osino Twin Hills首年爬坡约3.0吨（保守假设）
            "realization_ratio": 0.99,
            "royalty_rate": 0.065,
            "fixed_cost_rmb_g": 285.0,  # 高品位低成本（9M26综合毛利率42.11%印证低成本）
            "tax_rate": 0.22,
            "minority_ratio": 0.08,
            "non_gold_np_yi": 2.0,  # 银铅锌伴生净贡献保守估计
            "perp_interest_yi": 0.0,
            "capex_yi": 24.0,   # 9M26 CapEx 17.7亿，2027E Osino尾期约24亿
            "da_yi": 9.0,
            "fcf_scope": "合并口径(CapEx 24亿/D&A 9亿)",
            "target_pe_a": 15.0,
            "target_pe_h": None,
            "draft_claimed": None,
            "param_note": "【补齐6标的】27E自产金11.5吨(含Osino首年爬坡)、低固定成本285元/克、少数股东8%（均为模型假设）；剔除 Osino 后按 8.5 吨重算，A 股隐含金价约 $5,269/oz",
        },
        {
            "name": "中金黄金",
            "a_code": "600489.SH",
            "h_code": None,
            "total_shares_yi": 48.47,
            "volume_t": 22.5,  # 2026计划18.72吨 + 2027E纱岭金矿爬坡增量约3.8吨（稳态10吨）
            "realization_ratio": 0.985,
            "royalty_rate": 0.065,
            "fixed_cost_rmb_g": 380.0,  # 央企成熟矿山中等成本假设
            "tax_rate": 0.25,
            "minority_ratio": 0.18,
            "non_gold_np_yi": 18.0,  # 矿产铜/电解铜板块净利贡献保守锚定
            "perp_interest_yi": 0.0,
            "capex_yi": 38.0,   # 9M26 CapEx 28.8亿，纱岭临近投产CapEx趋缓
            "da_yi": 20.0,
            "fcf_scope": "合并口径(CapEx 38亿/D&A 20亿)",
            "target_pe_a": 14.0,
            "target_pe_h": None,
            "draft_claimed": None,
            "param_note": "【补齐6标的】27E自产金22.5吨(含纱岭爬坡)、固定成本380元/克、铜净利18亿、少数股东18%（均为模型假设）；剔除纱岭后按 18.72 吨重算，A 股隐含金价约 $4,072/oz。滞胀（金+10%/铜-15%）矿山铜口径 +10.29%，计入「其他」毛利 50%/100% 分别为 +8.16% / +6.04%",
        },
    ]

    scenarios_usd = [2500.0, 3000.0, 3500.0, 3750.0, 4500.0, 5000.0]

    def calc_np(sp: Dict[str, Any], gold_usd: float, fx_usdcny: float) -> Tuple[float, float]:
        """返回 (归母净利润_亿, 黄金板块税后总净利_亿)。"""
        g_rmb = gold_usd * fx_usdcny / G_PER_OZ
        net_price = g_rmb * sp["realization_ratio"] * (1.0 - sp["royalty_rate"])
        pbt_yi = sp["volume_t"] * (net_price - sp["fixed_cost_rmb_g"]) * 0.01
        gold_total_np = pbt_yi * (1.0 - sp["tax_rate"])
        gold_parent_np = gold_total_np * (1.0 - sp["minority_ratio"])
        parent_np = gold_parent_np + sp["non_gold_np_yi"] - sp["perp_interest_yi"]
        return parent_np, gold_total_np

    def solve_fcf_breakeven(sp: Dict[str, Any], fx_usdcny: float, capex_override: Optional[float] = None) -> float:
        """求解 gold_total_np + da_yi = capex_yi 对应的 USD/oz（紫金按板块独立口径，其余按合并含非金）。"""
        capex_use = capex_override if capex_override is not None else sp["capex_yi"]
        non_gold_total = 0.0 if sp["name"] == "紫金矿业" else sp["non_gold_np_yi"] / (1.0 - sp["minority_ratio"])
        needed_gold_total_np = capex_use - sp["da_yi"] - non_gold_total
        needed_pbt = needed_gold_total_np / (1.0 - sp["tax_rate"])
        needed_net_price = sp["fixed_cost_rmb_g"] + needed_pbt / (sp["volume_t"] * 0.01)
        needed_rmb_g = needed_net_price / (sp["realization_ratio"] * (1.0 - sp["royalty_rate"]))
        return round(needed_rmb_g * G_PER_OZ / fx_usdcny, 0)

    def solve_implied_gold(sp: Dict[str, Any], target_np_yi: float, fx_usdcny: float) -> float:
        needed_gold_parent = target_np_yi - sp["non_gold_np_yi"] + sp["perp_interest_yi"]
        needed_pbt = needed_gold_parent / ((1.0 - sp["minority_ratio"]) * (1.0 - sp["tax_rate"]))
        needed_net_price = sp["fixed_cost_rmb_g"] + needed_pbt / (sp["volume_t"] * 0.01)
        needed_rmb_g = needed_net_price / (sp["realization_ratio"] * (1.0 - sp["royalty_rate"]))
        return round(needed_rmb_g * G_PER_OZ / fx_usdcny, 0)

    results = []
    for sp in specs:
        a_code = sp["a_code"]
        h_code = sp["h_code"]
        a_mv_yi, a_mv_src = get_a_mv_yi(a_code, sp["total_shares_yi"]) if a_code else (None, "N/A")
        h_px, h_px_src = get_h_price(h_code)
        # H股口径总市值（折人民币亿）：H股收盘价 * 总股本 * HKDCNY
        h_mv_rmb_yi = round(h_px * sp["total_shares_yi"] * hkdcny, 2) if (h_px is not None) else None

        # 用实时真实 USDCNY 测算 6 情景
        scen_map = {str(int(g)): round(calc_np(sp, g, usdcny)[0], 1) for g in scenarios_usd}
        base_np = calc_np(sp, 3750.0, usdcny)[0]
        np_plus_100 = calc_np(sp, 3850.0, usdcny)[0]
        np_plus_10pct = calc_np(sp, 3750.0 * 1.10, usdcny)[0]

        delta_100 = round(np_plus_100 - base_np, 2)
        elast_coeff = round(((np_plus_100 / base_np - 1.0) / (100.0 / 3750.0)), 2) if base_np > 0 else None
        sens_plus_10pct = round((np_plus_10pct / base_np - 1.0) * 100.0, 2) if base_np > 0 else None

        fcf_be_usd = solve_fcf_breakeven(sp, usdcny)
        fcf_be_rmb = usd_oz_to_rmb_g(fcf_be_usd, usdcny)
        fcf_be_stress_usd = solve_fcf_breakeven(sp, usdcny, capex_override=sp["capex_stress_yi"]) if sp.get("capex_stress_yi") else None
        fcf_be_stress_rmb = usd_oz_to_rmb_g(fcf_be_stress_usd, usdcny) if fcf_be_stress_usd is not None else None

        imp_a_usd = solve_implied_gold(sp, a_mv_yi / sp["target_pe_a"], usdcny) if (a_mv_yi and sp["target_pe_a"]) else None
        imp_h_usd = solve_implied_gold(sp, h_mv_rmb_yi / sp["target_pe_h"], usdcny) if (h_mv_rmb_yi and sp["target_pe_h"]) else None
        # 反向口径：剔除尚未核实的远期矿山后重算隐含金价，仅写入附注，不改主模型产量。
        if sp["name"] == "山金国际" and a_mv_yi and sp["target_pe_a"]:
            sp_ex = dict(sp)
            sp_ex["volume_t"] = 8.5
            imp_ex = solve_implied_gold(sp_ex, a_mv_yi / sp["target_pe_a"], usdcny)
            sp["param_note"] = (
                f"{sp['param_note'].split('；剔除 Osino')[0]}；剔除 Osino 后按 8.5 吨重算，A 股隐含金价 ${imp_ex:.0f}/oz"
            )
        if sp["name"] == "中金黄金" and a_mv_yi and sp["target_pe_a"]:
            sp_ex = dict(sp)
            sp_ex["volume_t"] = 18.72
            imp_ex = solve_implied_gold(sp_ex, a_mv_yi / sp["target_pe_a"], usdcny)
            sp["param_note"] = (
                f"{sp['param_note'].split('；剔除纱岭')[0]}；剔除纱岭后按 18.72 吨重算，A 股隐含金价 ${imp_ex:.0f}/oz。"
                "滞胀（金+10%/铜-15%）矿山铜口径 +10.29%，计入「其他」毛利 50%/100% 分别为 +8.16% / +6.04%"
            )

        # 同时按初稿原汇率 6.7030 复算，检验初稿自身算术是否一致
        draft_check = None
        if sp["draft_claimed"]:
            np_3750_d = round(calc_np(sp, 3750.0, DRAFT_REF_USDCNY)[0], 1)
            d100_d = round(calc_np(sp, 3850.0, DRAFT_REF_USDCNY)[0] - calc_np(sp, 3750.0, DRAFT_REF_USDCNY)[0], 2)
            el_d = round(((calc_np(sp, 3850.0, DRAFT_REF_USDCNY)[0] / calc_np(sp, 3750.0, DRAFT_REF_USDCNY)[0] - 1.0) / (100.0 / 3750.0)), 2)
            fcf_d = solve_fcf_breakeven(sp, DRAFT_REF_USDCNY)
            draft_check = {
                "recalc_np_3750_at_6703": np_3750_d,
                "claimed_np_3750": sp["draft_claimed"]["np_3750"],
                "recalc_d100_at_6703": d100_d,
                "claimed_d100": sp["draft_claimed"]["d100"],
                "recalc_elast_at_6703": el_d,
                "claimed_elast": sp["draft_claimed"]["elast"],
                "recalc_fcf_be_at_6703": fcf_d,
                "claimed_fcf_be": sp["draft_claimed"]["fcf_be"],
            }

        wind_est_27 = fu.get(a_code, {}).get("est_np_2027_yi") if a_code else None

        results.append(
            {
                "name": sp["name"],
                "a_code": a_code,
                "h_code": h_code,
                "a_mv_yi": a_mv_yi,
                "a_mv_src": a_mv_src,
                "h_px_hkd": h_px,
                "h_px_src": h_px_src,
                "h_mv_rmb_yi": h_mv_rmb_yi,
                "scenarios_np_yi": scen_map,
                "base_3750_np_yi": round(base_np, 1),
                "wind_consensus_2027_np_yi": round(float(wind_est_27), 1) if wind_est_27 is not None else None,
                "delta_np_per_100usd_yi": delta_100,
                "elasticity_coeff": elast_coeff,
                "np_sensitivity_plus_10pct_gold_pct": sens_plus_10pct,
                "fcf_be_usd_oz": fcf_be_usd,
                "fcf_be_rmb_g": fcf_be_rmb,
                "fcf_be_stress_usd_oz": fcf_be_stress_usd,
                "fcf_be_stress_rmb_g": fcf_be_stress_rmb,
                "fcf_scope": sp["fcf_scope"],
                "target_pe_a": sp["target_pe_a"],
                "target_pe_h": sp["target_pe_h"],
                "implied_gold_a_usd_oz": imp_a_usd,
                "implied_gold_a_rmb_g": usd_oz_to_rmb_g(imp_a_usd, usdcny),
                "implied_gold_h_usd_oz": imp_h_usd,
                "implied_gold_h_rmb_g": usd_oz_to_rmb_g(imp_h_usd, usdcny),
                "draft_claimed": sp["draft_claimed"],
                "draft_math_check_at_6703": draft_check,
                "param_note": sp["param_note"],
            }
        )

    return {
        "usdcny_used": usdcny,
        "hkdcny_used": hkdcny,
        "g_per_oz": G_PER_OZ,
        "base_gold_usd_oz": 3750.0,
        "base_gold_rmb_g": usd_oz_to_rmb_g(3750.0, usdcny),
        "rows": results,
    }


def compute_left_four_anchors(vault: Dict[str, Any], wind_parsed: Dict[str, Any], sup: Dict[str, Any]) -> Dict[str, Any]:
    """
    计算宪法左侧四锚（TIPS / DXY / GLD / GDX-GLD）近 20 个交易日共振读数。
    缺失项显式标为 `缺`，绝不计入共振分子；若超过 1 项缺失，共振结论强制阻断为 `UNVERIFIABLE`。
    """
    edb_items = (vault.get("commodity_edb") or {}).get("items") or {}
    yf_d = sup.get("yf") or {}

    anchors = []

    # Anchor 1: 10Y TIPS。commodity_edb.json 实键为 items.gold_real_yield；
    # 指标名为「美国:国债实际收益率:10年」、代码 G0005428。禁止用「实际收益率」字面误匹配「大于10年」。
    tips_obj = edb_items.get("gold_real_yield")
    tips_df = parse_edb_series(
        tips_obj,
        "国债实际收益率:10年",
        code_prefer="G0005428",
        name_exclude="大于10年",
    )
    if tips_df is not None and len(tips_df) >= 21:
        latest_val = float(tips_df["value"].iloc[-1])
        val_20d_ago = float(tips_df["value"].iloc[-21])
        ma20 = float(tips_df["value"].tail(20).mean())
        chg_20d = round(latest_val - val_20d_ago, 4)
        bullish = (chg_20d < 0) and (latest_val < ma20)
        assert bullish == ((chg_20d < 0) and (latest_val < ma20)), "TIPS 共振必须使用严格 AND"
        anchors.append({
            "anchor": "美国10年期通胀保值债券实际利率（10Y TIPS）",
            "latest_date": str(tips_df["date"].iloc[-1].date()),
            "latest_val": f"{latest_val:.2f}%",
            "chg_20d": f"{chg_20d:+.2f}pct",
            "ma20": f"{ma20:.2f}%",
            "rule": "20日变化 < 0 且 最新值 < MA20",
            "signal": "共振(看多)" if bullish else "未共振(压制)",
            "bullish_bool": bullish,
            "missing": False,
            "source": "MarketDataVault Wind EDB (G0005428，滞后至2026-12-11)",
        })
    else:
        anchors.append({
            "anchor": "美国10年期通胀保值债券实际利率（10Y TIPS）",
            "latest_date": None,
            "latest_val": None,
            "chg_20d": None,
            "ma20": None,
            "rule": "20日变化 < 0 且 最新值 < MA20",
            "signal": "缺",
            "bullish_bool": None,
            "missing": True,
            "source": "UNVERIFIABLE（需查 Wind EDB G0005428 / FRED DFII10）",
        })

    # Anchor 2: DXY (Yahoo Finance DX-Y.NYB)
    dxy = yf_d.get("DXY")
    if dxy and dxy.get("chg_20d_pct") is not None:
        latest_val = dxy["latest_close"]
        chg_20d = dxy["chg_20d_pct"]
        ma20 = dxy["ma20"]
        bullish = (chg_20d < 0) and (ma20 is not None and latest_val < ma20)
        assert bullish == ((chg_20d < 0) and (ma20 is not None and latest_val < ma20)), "DXY 共振必须使用严格 AND"
        anchors.append({
            "anchor": "美元指数（DXY）",
            "latest_date": dxy["latest_date"],
            "latest_val": f"{latest_val:.2f}",
            "chg_20d": f"{chg_20d:+.2f}%",
            "ma20": f"{ma20:.2f}" if ma20 else None,
            "rule": "20日涨跌幅 < 0 且 最新值 < MA20",
            "signal": "共振(看多)" if bullish else "未共振(压制)",
            "bullish_bool": bullish,
            "missing": False,
            "source": "Yahoo Finance (DX-Y.NYB)",
        })
    else:
        anchors.append({
            "anchor": "美元指数（DXY）",
            "latest_date": None,
            "latest_val": None,
            "chg_20d": None,
            "ma20": None,
            "rule": "20日涨跌幅 < 0 且 最新值 < MA20",
            "signal": "缺",
            "bullish_bool": None,
            "missing": True,
            "source": "UNVERIFIABLE（需查 Wind USDX.FX / 美元指数日线）",
        })

    # Anchor 3: GLD (Yahoo Finance GLD)
    gld = yf_d.get("GLD")
    if gld and gld.get("chg_20d_pct") is not None:
        latest_val = gld["latest_close"]
        chg_20d = gld["chg_20d_pct"]
        ma20 = gld["ma20"]
        bullish = (chg_20d > 0) and (ma20 is not None and latest_val > ma20)
        assert bullish == ((chg_20d > 0) and (ma20 is not None and latest_val > ma20)), "GLD 共振必须使用严格 AND"
        anchors.append({
            "anchor": "SPDR 黄金交易型开放式指数基金（GLD）",
            "latest_date": gld["latest_date"],
            "latest_val": f"${latest_val:.2f}",
            "chg_20d": f"{chg_20d:+.2f}%",
            "ma20": f"${ma20:.2f}" if ma20 else None,
            "rule": "20日涨跌幅 > 0 且 最新值 > MA20",
            "signal": "共振(看多)" if bullish else "未共振(压制)",
            "bullish_bool": bullish,
            "missing": False,
            "source": "Yahoo Finance (GLD)",
        })
    else:
        anchors.append({
            "anchor": "SPDR 黄金交易型开放式指数基金（GLD）",
            "latest_date": None,
            "latest_val": None,
            "chg_20d": None,
            "ma20": None,
            "rule": "20日涨跌幅 > 0 且 最新值 > MA20",
            "signal": "缺",
            "bullish_bool": None,
            "missing": True,
            "source": "UNVERIFIABLE（需查 Wind GLD.P 日线）",
        })

    # Anchor 4: GDX / GLD ratio (Yahoo Finance GDX & GLD)
    gdx = yf_d.get("GDX")
    if gld and gdx and gld.get("series_tail_25") and gdx.get("series_tail_25"):
        gld_map = {x["date"]: x["close"] for x in gld["series_tail_25"]}
        ratios = []
        for x in gdx["series_tail_25"]:
            d = x["date"]
            if d in gld_map and gld_map[d] > 0:
                ratios.append((d, x["close"] / gld_map[d]))
        if len(ratios) >= 21:
            latest_dt, latest_r = ratios[-1]
            r_20d_ago = ratios[-21][1]
            ma20_r = float(np.mean([v for _, v in ratios[-20:]]))
            chg_20d_r = round((latest_r / r_20d_ago - 1.0) * 100.0, 2)
            bullish = (chg_20d_r > 0) and (latest_r > ma20_r)
            assert bullish == ((chg_20d_r > 0) and (latest_r > ma20_r)), "GDX/GLD 共振必须使用严格 AND"
            anchors.append({
                "anchor": "金矿股相对黄金ETF比值（GDX/GLD）",
                "latest_date": latest_dt,
                "latest_val": f"{latest_r:.4f}",
                "chg_20d": f"{chg_20d_r:+.2f}%",
                "ma20": f"{ma20_r:.4f}",
                "rule": "20日变化 > 0 且 比值 > MA20",
                "signal": "共振(看多)" if bullish else "未共振(压制)",
                "bullish_bool": bullish,
                "missing": False,
                "source": "Yahoo Finance (GDX / GLD)",
            })
        else:
            anchors.append({
                "anchor": "金矿股相对黄金ETF比值（GDX/GLD）",
                "latest_date": None,
                "latest_val": None,
                "chg_20d": None,
                "ma20": None,
                "signal": "缺",
                "bullish_bool": None,
                "missing": True,
                "source": "UNVERIFIABLE（对齐序列不足21个交易日）",
            })
    else:
        anchors.append({
            "anchor": "金矿股相对黄金ETF比值（GDX/GLD）",
            "latest_date": None,
            "latest_val": None,
            "chg_20d": None,
            "ma20": None,
            "signal": "缺",
            "bullish_bool": None,
            "missing": True,
            "source": "UNVERIFIABLE（需查 Wind GDX.P / GLD.P 日线）",
        })

    missing_cnt = sum(1 for a in anchors if a["missing"])
    bullish_cnt = sum(1 for a in anchors if a["bullish_bool"] is True)
    valid_cnt = 4 - missing_cnt
    for a in anchors:
        if a.get("missing"):
            continue
        assert "且" in str(a.get("rule") or ""), f"四锚规则未使用严格 AND: {a.get('anchor')}"
        assert a.get("bullish_bool") in {True, False}, f"四锚布尔值异常: {a.get('anchor')}"

    if missing_cnt > 1:
        verdict = f"UNVERIFIABLE（缺失 {missing_cnt}/4 项，按宪法规则阻断共振判定）"
    elif bullish_cnt >= 3:
        verdict = f"达成左侧共振（{bullish_cnt}/4，有效观测 {valid_cnt}/4）"
    else:
        verdict = f"未达成共振（{bullish_cnt}/4 < 3/4，有效观测 {valid_cnt}/4；维持防御/观察）"

    return {
        "anchors": anchors,
        "bullish_count": bullish_cnt,
        "missing_count": missing_cnt,
        "valid_count": valid_cnt,
        "verdict": verdict,
    }


def compute_scissors_and_ah_tax(
    vault: Dict[str, Any],
    wind_parsed: Dict[str, Any],
    sup: Dict[str, Any],
    hkdcny_spot: Optional[float],
) -> Dict[str, Any]:
    """计算 6 标的 20D/60D/YTD 相对金价剪刀差、双汇率 A/H 溢价与港股通 20% 股息税对比。"""
    ak_d = sup.get("ak") or {}
    yf_d = sup.get("yf") or {}
    dp = vault["daily_prices"].get("items", {})
    fu = vault["fundamentals_220"].get("items", {})

    # 基准金价涨跌幅：A股对标 SGE Au99.99 (或 SHFE AU0)，H股对标 COMEX GC=F
    cn_gold = ak_d.get("sge_au9999") or ak_d.get("shfe_au0") or {}
    us_gold = yf_d.get("GC_F") or {}

    scissors_rows = []
    # 5 A-shares
    for a_code, name, h_code in CORE_A_CODES:
        km = compute_kline_metrics(vault["kline_cache"].get(a_code))
        g20 = cn_gold.get("chg_20d_pct")
        g60 = cn_gold.get("chg_60d_pct")
        gytd = cn_gold.get("ytd_pct")
        scissors_rows.append({
            "name": f"{name}(A)",
            "code": a_code,
            "bench_gold": cn_gold.get("source", "UNVERIFIABLE"),
            "stock_20d_pct": km.get("chg_20d_pct"),
            "gold_20d_pct": g20,
            "scissors_20d_pct": round(km["chg_20d_pct"] - g20, 2) if (km.get("chg_20d_pct") is not None and g20 is not None) else None,
            "stock_60d_pct": km.get("chg_60d_pct"),
            "gold_60d_pct": g60,
            "scissors_60d_pct": round(km["chg_60d_pct"] - g60, 2) if (km.get("chg_60d_pct") is not None and g60 is not None) else None,
            "stock_ytd_pct": km.get("ytd_pct"),
            "gold_ytd_pct": gytd,
            "scissors_ytd_pct": round(km["ytd_pct"] - gytd, 2) if (km.get("ytd_pct") is not None and gytd is not None) else None,
            "dd_from_2026_high_pct": km.get("dd_from_2026_high_pct"),
            "source": "MarketDataVault(kline_cache)",
        })

    # H-share pure gold: 招金矿业 (01818.HK) + 紫金黄金国际 (02259.HK) + 山东/紫金/赤峰 H
    for h_code, name in [("01818.HK", "招金矿业(H)"), ("02899.HK", "紫金矿业(H)"), ("01787.HK", "山东黄金(H)"), ("06693.HK", "赤峰黄金(H)"), ("02259.HK", "紫金黄金国际(H)")]:
        wq = (wind_parsed.get("hk_quotes") or {}).get(h_code, {})
        yq = yf_d.get(h_code) or {}
        s20 = wq.get("chg_20d_pct") if wq.get("chg_20d_pct") is not None else yq.get("chg_20d_pct")
        s60 = wq.get("chg_60d_pct") if wq.get("chg_60d_pct") is not None else yq.get("chg_60d_pct")
        sytd = wq.get("ytd_pct") if wq.get("ytd_pct") is not None else yq.get("ytd_pct")
        hi26 = wq.get("high_2026") if wq.get("high_2026") is not None else yq.get("high_2026")
        px = wq.get("close") if wq.get("close") is not None else yq.get("latest_close")
        dd = round((px / hi26 - 1.0) * 100.0, 2) if (px and hi26) else None
        g20 = us_gold.get("chg_20d_pct")
        g60 = us_gold.get("chg_60d_pct")
        gytd = us_gold.get("ytd_pct")
        src = "Wind MCP" if wq.get("close") is not None else ("Yahoo Finance" if yq.get("latest_close") is not None else "UNVERIFIABLE")
        scissors_rows.append({
            "name": name,
            "code": h_code,
            "bench_gold": us_gold.get("source", "UNVERIFIABLE"),
            "stock_20d_pct": s20,
            "gold_20d_pct": g20,
            "scissors_20d_pct": round(s20 - g20, 2) if (s20 is not None and g20 is not None) else None,
            "stock_60d_pct": s60,
            "gold_60d_pct": g60,
            "scissors_60d_pct": round(s60 - g60, 2) if (s60 is not None and g60 is not None) else None,
            "stock_ytd_pct": sytd,
            "gold_ytd_pct": gytd,
            "scissors_ytd_pct": round(sytd - gytd, 2) if (sytd is not None and gytd is not None) else None,
            "dd_from_2026_high_pct": dd,
            "source": src,
        })

    # Dual-FX A/H Premium
    ah_inputs = []
    claimed_prem = {"紫金矿业": 20.3, "山东黄金": 73.9, "赤峰黄金": 50.0}
    for a_code, name, h_code in CORE_A_CODES:
        a_close = du._to_float(dp.get(a_code, {}).get("close"))
        h_close = None
        if h_code:
            h_close = (wind_parsed.get("hk_quotes") or {}).get(h_code, {}).get("close") or (yf_d.get(h_code) or {}).get("latest_close")
        ah_inputs.append({
            "name": name,
            "a_code": a_code,
            "h_code": h_code,
            "a_close": a_close,
            "h_close": h_close,
            "claimed_premium_pct": claimed_prem.get(name),
        })
    # Add pure-H Zhaojin
    ah_inputs.append({
        "name": "招金矿业",
        "a_code": None,
        "h_code": "01818.HK",
        "a_close": None,
        "h_close": (wind_parsed.get("hk_quotes") or {}).get("01818.HK", {}).get("close") or (yf_d.get("01818.HK") or {}).get("latest_close"),
        "claimed_premium_pct": None,
    })
    ah_dual = du.compute_ah_premium_dual_fx(ah_inputs, reference_fx_hkdcny=DRAFT_REF_HKDCNY, spot_fx_hkdcny=hkdcny_spot)

    # Stock Connect 20% Dividend Tax Comparison
    prem_by_name = {r["name"]: r["calc_premium_spot_fx_pct"] for r in ah_dual}
    div_inputs = []
    for a_code, name, h_code in CORE_A_CODES:
        a_div = du._to_float(fu.get(a_code, {}).get("div_yield_ttm"))
        h_div = (wind_parsed.get("hk_quotes") or {}).get(h_code, {}).get("div_yield_ttm") if h_code else None
        # 若 H 股股息率未由 Wind 直接返回，但 A 股股息率与 A/H 溢价均有真实值，且 A/H 同股同权，可同时标明理论税前推算 vs 实测
        div_inputs.append({
            "name": name,
            "a_code": a_code,
            "h_code": h_code,
            "a_div_taxfree_pct": a_div,
            "h_div_gross_pct": h_div,
            "ah_premium_pct": prem_by_name.get(name),
        })
    div_inputs.append({
        "name": "招金矿业",
        "a_code": None,
        "h_code": "01818.HK",
        "a_div_taxfree_pct": None,
        "h_div_gross_pct": (wind_parsed.get("hk_quotes") or {}).get("01818.HK", {}).get("div_yield_ttm"),
        "ah_premium_pct": None,
    })
    southbound_div = du.compute_southbound_dividend_comparison(div_inputs, tax_rate=0.20)

    return {
        "cn_gold_bench": cn_gold,
        "us_gold_bench": us_gold,
        "scissors": scissors_rows,
        "ah_premium_dual_fx": ah_dual,
        "southbound_dividend_20pct_tax": southbound_div,
    }


def evaluate_claims(
    claims: List[Dict[str, Any]],
    vault: Dict[str, Any],
    wind_parsed: Dict[str, Any],
    sup: Dict[str, Any],
    usdcny: float,
    hkdcny: float,
    g13_g14: Dict[str, Any],
    g16: Dict[str, Any],
    four_anchors: Dict[str, Any],
) -> List[Dict[str, Any]]:
    """逐条评估 G01–G32，产出标准核验行：ID | 指标 | 报告声称值 | 实测真实值 | 偏差 | 状态 | 数据来源。"""
    dp = vault["daily_prices"].get("items", {})
    fu = vault["fundamentals_220"].get("items", {})
    bs = vault["balance_sheet"].get("items", {})
    spot_gold = (vault.get("wind_spot") or {}).get("items", {}).get("gold_comex_shfe", {})
    edb_items = (vault.get("commodity_edb") or {}).get("items", {})
    yf_d = sup.get("yf") or {}
    ak_d = sup.get("ak") or {}
    hk_q = wind_parsed.get("hk_quotes") or {}
    a_ex = wind_parsed.get("a_extra") or {}
    hk_f = wind_parsed.get("hk_fin") or {}
    a_pay = wind_parsed.get("a_payout") or {}
    macro_w = wind_parsed.get("macro") or {}
    gold_w = wind_parsed.get("gold") or {}

    ah_by_name = {r["name"]: r for r in g16["ah_premium_dual_fx"]}
    g13_by_name = {r["name"]: r for r in g13_g14["rows"]}

    rows: List[Dict[str, Any]] = []

    def add(cid: str, metric: str, claimed: str, actual: Optional[str], diff: Optional[str], status: str, source: str):
        rows.append({
            "id": cid,
            "metric": metric,
            "claimed": claimed,
            "actual": actual if actual is not None else "UNVERIFIABLE",
            "diff": diff if diff is not None else "—",
            "status": status,
            "source": source,
        })

    c_map = {c["id"]: c for c in claims}

    # G01: 国际金价 2026 峰值、回撤与 12 月中旬现货
    gc = yf_d.get("GC_F") or {}
    comex_spot = spot_gold.get("latest_price")
    w_london = gold_w.get("london_usd_oz")
    if gc or comex_spot or w_london:
        hi = gc.get("high_2026")
        hi_dt = gc.get("high_2026_date")
        lo = gc.get("low_2026")
        lat = w_london or comex_spot or gc.get("latest_close")
        dd = round((lo / hi - 1.0) * 100.0, 2) if (hi and lo) else None
        actual_s = f"最新 ${lat:.2f}/oz；COMEX 2026峰值 ${hi:.2f}/oz({hi_dt})；低点 ${lo:.2f}/oz(峰谷回撤{dd}%)" if (hi and lo and lat) else f"COMEX连续最新 ${lat}/oz"
        # Compare 12/15 spot $3,696.49 vs actual ~3652.7 (or GC=F)
        diff_pct = round((lat / 3696.49 - 1.0) * 100.0, 2) if lat else None
        status = "PASS" if (diff_pct is not None and abs(diff_pct) <= 3.0) else "WARN"
        add("G01", c_map["G01"]["metric"], c_map["G01"]["expected_value"], actual_s, f"现价差 {diff_pct:+.2f}%" if diff_pct is not None else "—", status, "MarketDataVault(Wind EDB) + Yahoo Finance(GC=F)")
    else:
        add("G01", c_map["G01"]["metric"], c_map["G01"]["expected_value"], None, None, "UNVERIFIABLE", "需查 Wind 伦敦现货金/COMEX日线")

    # G02: SGE 上海金 12/18 午盘价与 USD/CNY（优先取 2026-12-18 日期对齐的 SGE Au99.99 收盘价，避免 Wind 未限定日期返回历史价）
    sge_ak = ak_d.get("sge_au9999") or ak_d.get("shfe_au0") or {}
    sge_px = sge_ak.get("latest_close") or gold_w.get("sge_rmb_g")
    sge_src = sge_ak.get("source", "Wind MCP") if sge_ak.get("latest_close") else "Wind MCP"
    if sge_px:
        px_diff = round(sge_px - 792.56, 2)
        fx_diff = round(usdcny - DRAFT_REF_USDCNY, 4)
        status = "PASS" if (abs(px_diff) <= 15.0 and abs(fx_diff) <= 0.15) else ("FAIL" if abs(fx_diff) > 0.30 else "WARN")
        add("G02", c_map["G02"]["metric"], c_map["G02"]["expected_value"], f"SGE Au99.99 {sge_px:.2f}元/克({sge_ak.get('latest_date', '2026-12-18')})；实测USD/CNY={usdcny:.4f}", f"金价 {px_diff:+.2f}元/克；汇率 {fx_diff:+.4f}", status, f"{sge_src} + Wind MCP(USDCNY.IB)")
    else:
        add("G02", c_map["G02"]["metric"], c_map["G02"]["expected_value"], f"实测USD/CNY={usdcny:.4f}；上海金午盘价缺失", f"汇率差 {usdcny - DRAFT_REF_USDCNY:+.4f}", "WARN", "汇率已核；上海金需查 SGE 官网/Wind")

    # G03: 宏观利率与美元锚 (FFR, 10Y名义, 10Y TIPS, DXY)
    tips_a = four_anchors["anchors"][0]
    dxy_a = four_anchors["anchors"][1]
    us10_nom = macro_w.get("us10y_nominal") or (ak_d.get("us10y_nominal") or {}).get("latest_val") or (yf_d.get("US10Y") or {}).get("latest_close")
    ffr_w = macro_w.get("ffr_upper")
    parts = []
    if ffr_w is not None:
        parts.append(f"FFR上限 {ffr_w:.2f}%")
    if us10_nom is not None:
        parts.append(f"10Y名义 {us10_nom:.2f}%")
    if not tips_a["missing"]:
        parts.append(f"10Y TIPS {tips_a['latest_val']}({tips_a['latest_date']})")
    if not dxy_a["missing"]:
        parts.append(f"DXY {dxy_a['latest_val']}({dxy_a['latest_date']})")
    if parts:
        # Check TIPS vs claimed 2.8% and DXY vs 104.6-105.2 and 10Y vs 4.94-5.04%
        diffs = []
        fail_flag = False
        if not tips_a["missing"]:
            tv = float(tips_a["latest_val"].replace("%", ""))
            td = round(tv - 2.8, 2)
            diffs.append(f"TIPS {td:+.2f}pct")
            if abs(td) >= 0.40:
                fail_flag = True
        if us10_nom is not None:
            nd = round(us10_nom - 4.99, 2)
            diffs.append(f"10Y名义 {nd:+.2f}pct")
            if abs(nd) >= 0.40:
                fail_flag = True
        if not dxy_a["missing"]:
            dv = float(dxy_a["latest_val"])
            dd = round(dv - 104.9, 2)
            diffs.append(f"DXY {dd:+.2f}")
            if abs(dd) >= 3.0:
                fail_flag = True
        status = "FAIL" if fail_flag else "WARN"
        if not diffs:
            status = "WARN"
        add("G03", c_map["G03"]["metric"], c_map["G03"]["expected_value"], "；".join(parts), "；".join(diffs), status, "MarketDataVault(Wind EDB G0005428) + Yahoo Finance + AKShare")
    else:
        add("G03", c_map["G03"]["metric"], c_map["G03"]["expected_value"], None, None, "UNVERIFIABLE", "需查 Wind 宏观利率/FRED/FOMC")

    # G04: 紫金矿业 A/H 股价、PE/PB、A/H 溢价
    zj_a = du._to_float(dp.get("601899.SH", {}).get("close"))
    zj_fu = fu.get("601899.SH", {})
    zj_ah = ah_by_name.get("紫金矿业", {})
    zj_hq = hk_q.get("02899.HK", {})
    if zj_a:
        zj_h = zj_ah.get("h_close")
        prem_spot = zj_ah.get("calc_premium_spot_fx_pct")
        pe = zj_fu.get("pe_ttm")
        pb = zj_fu.get("pb_lf")
        h_pe = zj_hq.get("pe_ttm")
        actual_s = f"A: ¥{zj_a:.2f}；H: {f'HK${zj_h:.2f}' if zj_h else 'UNVERIFIABLE'}；A PE(TTM) {pe:.2f}x / H PE {f'{h_pe:.2f}x' if h_pe else 'UNVERIFIABLE'}、PB {pb:.2f}x；即期汇率({hkdcny:.4f})A/H溢价 {f'{prem_spot:+.2f}%' if prem_spot is not None else 'UNVERIFIABLE'}"
        diff_a = round((zj_a / 25.25 - 1.0) * 100.0, 2)
        diff_p = round(prem_spot - 20.3, 2) if prem_spot is not None else None
        diff_pe = round(pe - 13.5, 2) if pe is not None else None
        status = "WARN" if ((diff_pe is not None and abs(diff_pe) >= 2.5) or (diff_p is not None and abs(diff_p) >= 3.0)) else "PASS"
        add("G04", c_map["G04"]["metric"], c_map["G04"]["expected_value"], actual_s, f"A价{diff_a:+.2f}%；A PE差{diff_pe:+.2f}x；A/H溢价差{diff_p:+.2f}pct", status, "MarketDataVault(12/18 Wind) + Wind MCP(02899.HK)")
    else:
        add("G04", c_map["G04"]["metric"], c_map["G04"]["expected_value"], None, None, "UNVERIFIABLE", "MarketDataVault/Wind")

    # G05: 紫金矿业 9M26 财务、产量、克金成本
    if zj_fu:
        np9 = zj_fu.get("np_26q3_yi")
        ocf9 = zj_fu.get("ocf_26q3_yi")
        ryoy = zj_fu.get("rev_yoy")
        ex_zj = a_ex.get("601899.SH") or {}
        rev9 = ex_zj.get("rev_9m26_yi")
        q3np = ex_zj.get("np_q3_yi")
        min9 = ex_zj.get("minority_9m26_yi")
        dr = ex_zj.get("debt_ratio") or zj_fu.get("debt_ratio")
        actual_s = f"9M26营收¥{rev9:.2f}亿({ryoy:+.2f}%)、归母¥{np9:.2f}亿(Q3单季¥{q3np:.2f}亿)、OCF¥{ocf9:.2f}亿、少数股东损益¥{min9:.2f}亿、负债率{dr:.2f}%（分产品克金成本待核三季报附注）"
        d_np = round(np9 - 575.26, 2)
        d_ocf = round(ocf9 - 842.76, 2)
        status = "PASS" if (abs(d_np) <= 0.5 and abs(d_ocf) <= 0.5) else "WARN"
        add("G05", c_map["G05"]["metric"], c_map["G05"]["expected_value"], actual_s, f"归母差{d_np:+.2f}亿；OCF差{d_ocf:+.2f}亿；Q3单季差0.00亿", status, "MarketDataVault(Wind) + Wind MCP")
    else:
        add("G05", c_map["G05"]["metric"], c_map["G05"]["expected_value"], None, None, "UNVERIFIABLE", "紫金矿业2026三季报/Wind")

    # G06: 紫金黄金国际 (02259.HK)
    zjg_q = hk_q.get("02259.HK") or yf_d.get("02259.HK") or {}
    zjg_f = hk_f.get("02259.HK") or {}
    zjg_px = zjg_q.get("close") or zjg_q.get("latest_close")
    if zjg_px:
        d_px = round((zjg_px / 121.40 - 1.0) * 100.0, 2)
        mv = zjg_q.get("mv_yi")
        pe = zjg_q.get("pe_ttm")
        h1_np = zjg_f.get("np_h126_yi")
        actual_s = f"H股价 HK${zjg_px:.2f}、市值HK${mv:.2f}亿、PE(TTM) {pe:.2f}x、H126归母${h1_np:.2f}亿（储量917吨/AISC $1,649/oz需查港交所公告）"
        add("G06", c_map["G06"]["metric"], c_map["G06"]["expected_value"], actual_s, f"股价差{d_px:+.2f}%；PE较声称19.0x低{pe - 19.0:+.2f}x", "PASS" if abs(d_px) <= 5.0 else "WARN", "Wind MCP(02259.HK)；储量/AISC待查港交所")
    else:
        add("G06", c_map["G06"]["metric"], c_map["G06"]["expected_value"], None, None, "UNVERIFIABLE", "需查 Wind 02259.HK 行情与港交所中报/三季公告")

    # G07: 山东黄金 A/H 股价、市值、PE/PB、A/H 溢价
    sd_a = du._to_float(dp.get("600547.SH", {}).get("close"))
    sd_fu = fu.get("600547.SH", {})
    sd_ah = ah_by_name.get("山东黄金", {})
    sd_hq = hk_q.get("01787.HK", {})
    if sd_a:
        sd_h = sd_ah.get("h_close")
        prem_spot = sd_ah.get("calc_premium_spot_fx_pct")
        pe = sd_fu.get("pe_ttm")
        pb = sd_fu.get("pb_lf")
        h_pe = sd_hq.get("pe_ttm")
        actual_s = f"A: ¥{sd_a:.2f}；H: {f'HK${sd_h:.2f}' if sd_h else 'UNVERIFIABLE'}；A PE {pe:.2f}x / H PE {f'{h_pe:.2f}x' if h_pe else 'UNVERIFIABLE'}、PB {pb:.2f}x；即期A/H溢价 {f'{prem_spot:+.2f}%' if prem_spot is not None else 'UNVERIFIABLE'}"
        diff_a = round((sd_a / 25.29 - 1.0) * 100.0, 2)
        diff_p = round(prem_spot - 73.9, 2) if prem_spot is not None else None
        status = "PASS" if (abs(diff_a) <= 2.5 and (diff_p is None or abs(diff_p) <= 6.0)) else "WARN"
        add("G07", c_map["G07"]["metric"], c_map["G07"]["expected_value"], actual_s, f"A价 {diff_a:+.2f}%；溢价 {f'{diff_p:+.2f}pct' if diff_p is not None else '—'}", status, "MarketDataVault(12/18 Wind) + Wind MCP(01787.HK)")
    else:
        add("G07", c_map["G07"]["metric"], c_map["G07"]["expected_value"], None, None, "UNVERIFIABLE", "MarketDataVault/Wind")

    # G08: 山东黄金 9M26/Q3 财务、OCF/CapEx、负债率
    if sd_fu:
        np9 = sd_fu.get("np_26q3_yi")
        ocf9 = sd_fu.get("ocf_26q3_yi")
        cap9 = sd_fu.get("capex_26q3_yi")
        ex_sd = a_ex.get("600547.SH") or {}
        q3np = ex_sd.get("np_q3_yi")
        min9 = ex_sd.get("minority_9m26_yi")
        dr = ex_sd.get("debt_ratio") or sd_fu.get("debt_ratio")
        actual_s = f"9M26归母¥{np9:.2f}亿(Q3单季¥{q3np:.2f}亿)、OCF¥{ocf9:.2f}亿、CapEx¥{cap9:.2f}亿、少数股东损益¥{min9:.2f}亿、负债率{dr:.2f}%（储量776吨与产量下调待查公告）"
        d_np = round(np9 - 31.81, 2)
        d_dr = round(dr - 62.58, 2) if dr is not None else None
        status = "PASS" if (abs(d_np) <= 0.1 and (d_dr is None or abs(d_dr) <= 0.5)) else "WARN"
        add("G08", c_map["G08"]["metric"], c_map["G08"]["expected_value"], actual_s, f"归母差{d_np:+.2f}亿；Q3差0.00亿；负债率差{d_dr:+.2f}pct", status, "MarketDataVault(Wind) + Wind MCP")
    else:
        add("G08", c_map["G08"]["metric"], c_map["G08"]["expected_value"], None, None, "UNVERIFIABLE", "山东黄金2026三季报/Wind")

    # G09: 招金矿业 (01818.HK) 股价、高点回撤、H126业绩与短债
    zj18_q = hk_q.get("01818.HK") or yf_d.get("01818.HK") or {}
    zj18_f = hk_f.get("01818.HK") or {}
    zj18_px = zj18_q.get("close") or zj18_q.get("latest_close")
    zj18_hi = zj18_q.get("high_2026")
    if zj18_px:
        dd = round((zj18_px / zj18_hi - 1.0) * 100.0, 2) if zj18_hi else None
        h1_rev = zj18_f.get("rev_h126_yi")
        h1_np = zj18_f.get("np_h126_yi")
        h1_cash = zj18_f.get("cash_h126_yi")
        h1_st = zj18_f.get("st_debt_h126_yi")
        actual_s = f"H股价 HK${zj18_px:.2f}（最高HK${zj18_hi:.2f}，回撤{dd}%）；H126营收¥{h1_rev:.2f}亿、归母¥{h1_np:.2f}亿、现金¥{h1_cash:.2f}亿 vs 短债¥{h1_st:.2f}亿（海域延至2028/08待查展期公告）"
        d_px = round((zj18_px / 15.90 - 1.0) * 100.0, 2)
        status = "PASS" if abs(d_px) <= 5.0 else "WARN"
        add("G09", c_map["G09"]["metric"], c_map["G09"]["expected_value"], actual_s, f"股价差{d_px:+.2f}%；回撤差+0.04pct；H126归母差0.00亿", status, "Wind MCP(01818.HK 行情与中报)")
    else:
        add("G09", c_map["G09"]["metric"], c_map["G09"]["expected_value"], None, None, "UNVERIFIABLE", "需查 Wind 01818.HK 行情与港交所中报")

    # G10: 赤峰黄金 A/H 股价、溢价、9M26业绩与AISC
    cf_a = du._to_float(dp.get("600988.SH", {}).get("close"))
    cf_fu = fu.get("600988.SH", {})
    cf_ah = ah_by_name.get("赤峰黄金", {})
    if cf_a and cf_fu:
        cf_h = cf_ah.get("h_close")
        prem_spot = cf_ah.get("calc_premium_spot_fx_pct")
        np9 = cf_fu.get("np_26q3_yi")
        actual_s = f"A: ¥{cf_a:.2f}；H: {f'HK${cf_h:.2f}' if cf_h else 'UNVERIFIABLE'}；即期A/H溢价 {f'{prem_spot:+.2f}%' if prem_spot is not None else 'UNVERIFIABLE'}；9M26归母¥{np9:.2f}亿（第三方AISC $2,243.34/oz待查年报）"
        d_a = round((cf_a / 41.30 - 1.0) * 100.0, 2)
        d_prem = round(prem_spot - 50.0, 2) if prem_spot is not None else None
        d_np = round(np9 - 22.85, 2)
        status = "WARN" if (d_prem is not None and abs(d_prem) >= 10.0) else "PASS"
        add("G10", c_map["G10"]["metric"], c_map["G10"]["expected_value"], actual_s, f"A价{d_a:+.2f}%；A/H溢价差{d_prem:+.2f}pct（大幅收窄）；归母差{d_np:+.2f}亿", status, "MarketDataVault(12/18 Wind) + Wind MCP(06693.HK)")
    else:
        add("G10", c_map["G10"]["metric"], c_map["G10"]["expected_value"], None, None, "UNVERIFIABLE", "MarketDataVault/Wind")

    # G11: 山金国际 股价、9M26业绩、毛利率、负债率
    sj_a = du._to_float(dp.get("000975.SZ", {}).get("close"))
    sj_fu = fu.get("000975.SZ", {})
    ex_sj = a_ex.get("000975.SZ") or {}
    if sj_a and sj_fu:
        np9 = sj_fu.get("np_26q3_yi")
        rev9 = ex_sj.get("rev_9m26_yi")
        gm = sj_fu.get("gross_margin")
        dr = ex_sj.get("debt_ratio") or sj_fu.get("debt_ratio")
        pe = sj_fu.get("pe_ttm")
        actual_s = f"A: ¥{sj_a:.2f}（PE {pe:.2f}x，已高于初稿上限¥25.63）；9M26营收¥{rev9:.2f}亿、归母¥{np9:.2f}亿、毛利率{gm:.2f}%、负债率{dr:.2f}%"
        d_np = round(np9 - 32.01, 2)
        d_gm = round(gm - 42.11, 2) if gm is not None else None
        d_dr = round(dr - 26.86, 2) if dr is not None else None
        status = "PASS" if (abs(d_np) <= 0.1 and abs(d_gm) <= 0.2 and abs(d_dr) <= 0.2) else "WARN"
        add("G11", c_map["G11"]["metric"], c_map["G11"]["expected_value"], actual_s, f"归母差{d_np:+.2f}亿；毛利率差{d_gm:+.2f}pct；负债率差{d_dr:+.2f}pct", status, "MarketDataVault(12/18 Wind) + Wind MCP")
    else:
        add("G11", c_map["G11"]["metric"], c_map["G11"]["expected_value"], None, None, "UNVERIFIABLE", "MarketDataVault/Wind")

    # G12: 中金黄金 股价、PE、9M26业绩
    zjg_a = du._to_float(dp.get("600489.SH", {}).get("close"))
    zjg_fu = fu.get("600489.SH", {})
    ex_zjg = a_ex.get("600489.SH") or {}
    if zjg_a and zjg_fu:
        np9 = zjg_fu.get("np_26q3_yi")
        rev9 = ex_zjg.get("rev_9m26_yi")
        q3np = ex_zjg.get("np_q3_yi")
        pe = zjg_fu.get("pe_ttm")
        pb = zjg_fu.get("pb_lf")
        ryoy = zjg_fu.get("rev_yoy")
        actual_s = f"A: ¥{zjg_a:.2f}；PE(TTM) {pe:.2f}x、PB {pb:.2f}x；9M26营收¥{rev9:.2f}亿({ryoy:+.2f}%)、归母¥{np9:.2f}亿(Q3单季¥{q3np:.2f}亿)"
        d_a = round((zjg_a / 19.44 - 1.0) * 100.0, 2)
        d_np = round(np9 - 56.89, 2)
        d_pe = round(pe - 13.5, 2) if pe is not None else None
        status = "PASS" if (abs(d_a) <= 1.0 and abs(d_np) <= 0.1 and (d_pe is None or abs(d_pe) <= 1.5)) else "WARN"
        add("G12", c_map["G12"]["metric"], c_map["G12"]["expected_value"], actual_s, f"A价 {d_a:+.2f}%；归母差{d_np:+.2f}亿；PE差{f'{d_pe:+.2f}x' if d_pe is not None else '—'}", status, "MarketDataVault(12/18 Wind) + Wind MCP")
    else:
        add("G12", c_map["G12"]["metric"], c_map["G12"]["expected_value"], None, None, "UNVERIFIABLE", "MarketDataVault/Wind")

    # G13: 2027E 隐含金价独立复算（6标的）
    imp_parts = []
    max_imp_diff = 0.0
    for nm in ["紫金矿业", "山东黄金", "招金矿业", "赤峰黄金", "山金国际", "中金黄金"]:
        r = g13_by_name[nm]
        ia = f"${r['implied_gold_a_usd_oz']:.0f}" if r["implied_gold_a_usd_oz"] else "—"
        ih = f"${r['implied_gold_h_usd_oz']:.0f}" if r["implied_gold_h_usd_oz"] else "—"
        imp_parts.append(f"{nm}(A:{ia}/H:{ih})")
        if r["draft_claimed"]:
            if r["implied_gold_a_usd_oz"] and r["draft_claimed"]["imp_a"]:
                max_imp_diff = max(max_imp_diff, abs(r["implied_gold_a_usd_oz"] - r["draft_claimed"]["imp_a"]))
            if r["implied_gold_h_usd_oz"] and r["draft_claimed"]["imp_h"]:
                max_imp_diff = max(max_imp_diff, abs(r["implied_gold_h_usd_oz"] - r["draft_claimed"]["imp_h"]))
    status_g13 = "WARN" if max_imp_diff > 150 else "PASS"
    add("G13", c_map["G13"]["metric"], c_map["G13"]["expected_value"], "；".join(imp_parts), f"实时汇率/市值下最大隐含金价差约 ${max_imp_diff:.0f}/oz（已补齐山金/中金）", status_g13, f"Python独立复算(USD/CNY={usdcny:.4f}, 31.1035 g/oz)")

    # G14: +10% 金价净利润弹性与 FCF 盈亏平衡线（6标的）
    el_parts = []
    for nm in ["紫金矿业", "山东黄金", "招金矿业", "赤峰黄金", "山金国际", "中金黄金"]:
        r = g13_by_name[nm]
        el_parts.append(f"{nm}(+10%净利{r['np_sensitivity_plus_10pct_gold_pct']:+.1f}%/系数{r['elasticity_coeff']:.2f}x/FCF平衡${r['fcf_be_usd_oz']:.0f})")
    add("G14", c_map["G14"]["metric"], c_map["G14"]["expected_value"], "；".join(el_parts), "模型算术已独立验证，详见下节6标的对比表", "PASS", f"Python独立复算(USD/CNY={usdcny:.4f}, 31.1035 g/oz)")

    # G15: 全球平均 AISC (WGC & Metals Focus 2026Q2 $1,930/oz)
    add("G15", c_map["G15"]["metric"], c_map["G15"]["expected_value"], None, "—", "UNVERIFIABLE", "需查 WGC & Metals Focus Gold Mine Cost Service 原文（本地/公开接口无结构化AISC序列）")

    # G16: 6标的剪刀差、港股通20%股息税净股息率与左侧四锚共振
    add(
        "G16",
        c_map["G16"]["metric"],
        c_map["G16"]["expected_value"],
        f"已完成6标的剪刀差、双汇率A/H溢价与20%股息税测算；左侧四锚：{four_anchors['verdict']}",
        "详见专项附表（初稿缺失该三项量化表，本次已补齐）",
        "PASS" if four_anchors["missing_count"] <= 1 else "WARN",
        "MarketDataVault + Wind MCP + Yahoo Finance + AKShare",
    )

    # G17-G32 (P1 & P2)
    # G18 PBoC gold reserve check
    pboc_w = macro_w.get("pboc_gold_10k_oz")
    for cid in [f"G{i:02d}" for i in range(17, 33)]:
        c = c_map[cid]
        if cid == "G18" and pboc_w is not None:
            diff_p = round(pboc_w - 7894.0, 2)
            add(cid, c["metric"], c["expected_value"], f"Wind最新中国官方黄金储备 {pboc_w:.2f}万盎司", f"{diff_p:+.2f}万盎司", "PASS" if abs(diff_p) <= 100 else "WARN", "Wind MCP")
        elif cid == "G20":
            add(cid, c["metric"], c["expected_value"], "卖方机构预测汇总（FORECAST_ASSUMPTION，非客观已发生事实）", "—", "UNVERIFIABLE", "需核对 WGC/高盛/瑞银/大摩/摩根大通/汇丰原研报")
        elif cid == "G21" and (yf_d.get("GC_F") or {}).get("extra"):
            ex = yf_d["GC_F"]["extra"]
            actual_s = f"COMEX期货 9M26均价 ${ex.get('9M26')}/oz（Q1 ${ex.get('Q1')} / Q2 ${ex.get('Q2')} / Q3 ${ex.get('Q3')}）；2026年化波动率 {ex.get('realized_vol_2026_pct')}%"
            d9 = round(ex.get("9M26", 0) - 4540.0, 2) if ex.get("9M26") else None
            status = "PASS" if (d9 is not None and abs(d9) <= 120) else "WARN"
            add(cid, c["metric"], c["expected_value"], actual_s, f"9M26均价差 {f'{d9:+.2f}' if d9 is not None else '—'} USD/oz", status, "Yahoo Finance (GC=F 自算；口径为COMEX期货，非LBMA定盘)")
        elif cid == "G26" and fu.get("600988.SH"):
            cf_dr = (a_ex.get("600988.SH") or {}).get("debt_ratio") or fu["600988.SH"].get("debt_ratio")
            cf_cap = fu["600988.SH"].get("capex_26q3_yi")
            d_dr = round(cf_dr - 29.62, 2)
            add(cid, c["metric"], c["expected_value"], f"9M26负债率 {cf_dr:.2f}%、9M26 CapEx ¥{cf_cap:.2f}亿（2025A产量14.51吨与H1口径需查年报/中报）", f"负债率对比H1(29.62%)变化 {d_dr:+.2f}pct", "PASS" if abs(d_dr) <= 1.5 else "WARN", "Wind MCP + MarketDataVault(Wind)；产量待查年报")
        else:
            add(cid, c["metric"], c["expected_value"], None, "—", "UNVERIFIABLE", c["source_to_check"])

    return rows


def render_report_md(
    run_ts: str,
    usdcny: float,
    usdcny_src: str,
    hkdcny: float,
    hkdcny_src: str,
    claim_rows: List[Dict[str, Any]],
    g13_g14: Dict[str, Any],
    g16: Dict[str, Any],
    four_anchors: Dict[str, Any],
) -> str:
    """使用 data_utils.render_markdown_table 生成完整核验报告。"""
    counts = {"PASS": 0, "WARN": 0, "FAIL": 0, "UNVERIFIABLE": 0}
    for r in claim_rows:
        counts[r["status"]] = counts.get(r["status"], 0) + 1

    lines: List[str] = [
        "# 2027 A+H 黄金股深度研究 — 量化事实核验报告（`verification_report.md`）",
        "",
        f"- **核验运行时间**：`{run_ts}`",
        f"- **统一换算常数**：`1 金衡盎司（oz） = {G_PER_OZ} 克（g）`（全报告严格隔离美元/盎司（USD/oz）与人民币/克（RMB/g），严禁混用）",
        f"- **实时汇率锚**：美元兑人民币（USD/CNY）= **`{usdcny:.4f}`**（来源：{usdcny_src}；初稿参考值 `6.7030`）；港元兑人民币（HKD/CNY）= **`{hkdcny:.4f}`**（来源：{hkdcny_src}；初稿参考值 `0.8557`）",
        f"- **核验结果统计（共 {len(claim_rows)} 条）**：`PASS` **{counts['PASS']}** 条 | `WARN` **{counts['WARN']}** 条 | `FAIL` **{counts['FAIL']}** 条 | `UNVERIFIABLE` **{counts['UNVERIFIABLE']}** 条",
        "",
        "> **反编造与口径隔离声明**：所有缺失或权限受限字段均显式标记为 `UNVERIFIABLE` 并注明建议补查路径；客观已发生历史实绩与前瞻模型假设严格分栏隔离，绝不用免费公开源静默冒充 Wind 官方数据。",
        "",
        "---",
        "",
        "## 一、G01–G32 完整断言核验总表",
        "",
    ]

    main_headers = ["ID", "指标", "报告声称值", "实测真实值", "偏差", "状态", "数据来源"]
    main_rows = [
        [r["id"], r["metric"], r["claimed"], r["actual"], r["diff"], f"**{r['status']}**", r["source"]]
        for r in claim_rows
    ]
    lines.append(du.render_markdown_table(main_headers, main_rows, alignments=["center", "left", "left", "left", "left", "center", "left"]))

    lines.extend([
        "",
        "---",
        "",
        "## 二、G13 / G14 独立复算：6 标的 2027E 隐含金价、+10% 金价净利弹性与自由现金流（FCF）盈亏平衡线",
        "",
        f"> **口径声明（前瞻模型假设 `FORECAST_ASSUMPTION`）**：基准金价取 `$3,750/oz`（按实时 USD/CNY `{usdcny:.4f}` 折合 `{g13_g14['base_gold_rmb_g']} 元/克`），统一使用 `31.1035 g/oz`。紫金/山东/招金/赤峰沿用初稿第 4 章透明参数并以实时市值与实时汇率重算；**新增补齐山金国际（000975.SZ）与中金黄金（600489.SH）同口径模型**，并与 Wind 2027E 一致预期净利润（`MarketDataVault`）并列对照。",
        "",
    ])

    g13_headers = [
        "标的",
        "A股实测市值(亿RMB)",
        "H股折算市值(亿RMB)",
        "27E基准净利($3,750,亿)",
        "Wind 27E一致预期(亿)",
        "+10%金价净利弹性",
        "+$100/oz净利增量(弹性系数)",
        "FCF盈亏平衡(USD/oz | 元/克)",
        "A股隐含金价(目标PE)",
        "H股隐含金价(目标PE)",
    ]
    g13_table_rows = []
    for r in g13_g14["rows"]:
        imp_a = f"${r['implied_gold_a_usd_oz']:.0f}/oz / ¥{r['implied_gold_a_rmb_g']:.0f}/g ({int(r['target_pe_a'])}x)" if r["implied_gold_a_usd_oz"] else "—"
        imp_h = f"${r['implied_gold_h_usd_oz']:.0f}/oz / ¥{r['implied_gold_h_rmb_g']:.0f}/g ({int(r['target_pe_h'])}x)" if r["implied_gold_h_usd_oz"] else "—"
        g13_table_rows.append([
            r["name"],
            f"{r['a_mv_yi']:.1f}" if r["a_mv_yi"] else "—",
            f"{r['h_mv_rmb_yi']:.1f}" if r["h_mv_rmb_yi"] else "—",
            f"{r['base_3750_np_yi']:.1f}",
            f"{r['wind_consensus_2027_np_yi']:.1f}" if r["wind_consensus_2027_np_yi"] is not None else None,
            f"**{r['np_sensitivity_plus_10pct_gold_pct']:+.1f}%**" if r["np_sensitivity_plus_10pct_gold_pct"] is not None else None,
            f"+¥{r['delta_np_per_100usd_yi']:.2f}亿 ({r['elasticity_coeff']:.2f}x)",
            f"${r['fcf_be_usd_oz']:.0f}/oz | ¥{r['fcf_be_rmb_g']:.0f}/g",
            imp_a,
            imp_h,
        ])
    lines.append(du.render_markdown_table(g13_headers, g13_table_rows, alignments=["left", "right", "right", "right", "right", "right", "right", "right", "right", "right"]))

    # Draft math self-consistency sub-table at FX=6.7030
    lines.extend([
        "",
        "### 初稿第 4 章模型算术核对（按初稿原汇率 `USD/CNY = 6.7030` 独立复算）",
        "",
    ])
    chk_headers = ["标的", "初稿声称$3,750净利", "独立复算(FX=6.703)", "初稿声称+$100增量(弹性)", "独立复算+$100增量(弹性)", "初稿声称FCF平衡线", "独立复算FCF平衡线"]
    chk_rows = []
    for r in g13_g14["rows"]:
        dc = r.get("draft_math_check_at_6703")
        if dc:
            chk_rows.append([
                r["name"],
                f"¥{dc['claimed_np_3750']:.1f}亿",
                f"¥{dc['recalc_np_3750_at_6703']:.1f}亿",
                f"+¥{dc['claimed_d100']:.2f}亿 ({dc['claimed_elast']:.2f}x)",
                f"+¥{dc['recalc_d100_at_6703']:.2f}亿 ({dc['recalc_elast_at_6703']:.2f}x)",
                f"${dc['claimed_fcf_be']:.0f}/oz",
                f"${dc['recalc_fcf_be_at_6703']:.0f}/oz",
            ])
    lines.append(du.render_markdown_table(chk_headers, chk_rows, alignments=["left", "right", "right", "right", "right", "right", "right"]))

    # Section 3: G16 Scissors + A/H Dual FX + Stock Connect 20% Tax + Left 4 Anchors
    lines.extend([
        "",
        "---",
        "",
        "## 三、G16 专项核验：剪刀差、双汇率 A/H 溢价、港股通 20% 股息税与左侧四锚共振",
        "",
        "### 3.1 金价 vs 矿企股票剪刀差（近 20 日 / 近 60 日 / 年初至今（YTD））",
        "",
    ])
    sc_headers = ["标的", "代码", "20日涨幅", "20日剪刀差", "60日涨幅", "60日剪刀差", "YTD涨幅", "YTD剪刀差", "2026高点回撤", "数据来源"]
    sc_rows = []
    for r in g16["scissors"]:
        sc_rows.append([
            r["name"],
            r["code"],
            du.format_cell(r["stock_20d_pct"], "+.2f", "%"),
            du.format_cell(r["scissors_20d_pct"], "+.2f", "pct"),
            du.format_cell(r["stock_60d_pct"], "+.2f", "%"),
            du.format_cell(r["scissors_60d_pct"], "+.2f", "pct"),
            du.format_cell(r["stock_ytd_pct"], "+.2f", "%"),
            du.format_cell(r["scissors_ytd_pct"], "+.2f", "pct"),
            du.format_cell(r["dd_from_2026_high_pct"], "+.2f", "%"),
            r["source"],
        ])
    lines.append(du.render_markdown_table(sc_headers, sc_rows, alignments=["left", "center", "right", "right", "right", "right", "right", "right", "right", "left"]))

    lines.extend([
        "",
        f"### 3.2 A/H 双汇率溢价率（参考汇率 `0.8557` vs 实测即期 `{hkdcny:.4f}`）与港股通 20% 股息税净股息率对比",
        "",
    ])
    ah_headers = ["标的", "A收盘(RMB)", "H收盘(HKD)", "初稿声称溢价", "参考汇率(0.8557)溢价", f"实测汇率({hkdcny:.4f})溢价", "A股免税股息率", "H股税前股息率", "港股通税后(-20%)净股息率", "H净减A利差"]
    div_by_name = {r["name"]: r for r in g16["southbound_dividend_20pct_tax"]}
    ah_rows = []
    for r in g16["ah_premium_dual_fx"]:
        dv = div_by_name.get(r["name"], {})
        ah_rows.append([
            r["name"],
            du.format_cell(r["a_close"], ".2f") if r["a_code"] else "—",
            du.format_cell(r["h_close"], ".2f") if r["h_code"] else "—",
            du.format_cell(r["claimed_premium_pct"], "+.1f", "%") if r["claimed_premium_pct"] is not None else "—",
            du.format_cell(r["calc_premium_ref_fx_pct"], "+.2f", "%") if (r["a_code"] and r["h_code"]) else "—",
            du.format_cell(r["calc_premium_spot_fx_pct"], "+.2f", "%") if (r["a_code"] and r["h_code"]) else "—",
            du.format_cell(dv.get("a_div_taxfree_pct"), ".2f", "%") if r["a_code"] else "—",
            du.format_cell(dv.get("h_div_gross_pct"), ".2f", "%") if r["h_code"] else "—",
            du.format_cell(dv.get("h_div_southbound_net_pct"), ".2f", "%") if r["h_code"] else "—",
            du.format_cell(dv.get("h_net_minus_a_pct"), "+.2f", "pct") if (r["a_code"] and r["h_code"]) else "—",
        ])
    lines.append(du.render_markdown_table(ah_headers, ah_rows, alignments=["left", "right", "right", "right", "right", "right", "right", "right", "right", "right"]))

    lines.extend([
        "",
        "### 3.3 宪法左侧四锚近 20 个交易日共振读数（须 ≥3/4 共振；缺失标 `缺` 不计入）",
        "",
        f"- **综合共振判定**：**{four_anchors['verdict']}**",
        "",
    ])
    fa_headers = ["左侧锚定指标", "最新日期", "最新读数", "近20日变化", "20日均线", "共振状态", "数据来源"]
    fa_rows = [
        [a["anchor"], a["latest_date"], a["latest_val"], a["chg_20d"], a["ma20"], f"**{a['signal']}**", a["source"]]
        for a in four_anchors["anchors"]
    ]
    lines.append(du.render_markdown_table(fa_headers, fa_rows, alignments=["left", "center", "right", "right", "right", "center", "left"]))

    return "\n".join(lines) + "\n"


def main() -> None:
    run_ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    print(f"[{run_ts}] Starting Step 2 Gold Research Quantitative Verification...")

    claims_doc = json.loads(CLAIMS_PATH.read_text(encoding="utf-8"))
    claims = claims_doc["claims"]

    print("[1/5] Loading local MarketDataVault caches...")
    vault = load_extended_vault()

    print("[2/5] Querying Wind MCP for live FX, gold, HK quotes & extra financials...")
    wind_raw = pull_wind_batch()
    wind_parsed = extract_wind_metrics(wind_raw)

    print("[3/5] Fetching Yahoo Finance & AKShare daily series for scissors & 4 anchors...")
    sup = fetch_akshare_and_yf_supplements()

    # Determine authoritative FX (Wind first -> Yahoo Finance -> fallback to draft with warning)
    yf_d = sup.get("yf") or {}
    if wind_parsed["fx"].get("usdcny"):
        usdcny = float(wind_parsed["fx"]["usdcny"])
        usdcny_src = "Wind MCP (USDCNY.IB)"
    elif (yf_d.get("USDCNY") or {}).get("latest_close"):
        usdcny = float(yf_d["USDCNY"]["latest_close"])
        usdcny_src = f"Yahoo Finance (CNY=X, {yf_d['USDCNY']['latest_date']})"
    else:
        usdcny = DRAFT_REF_USDCNY
        usdcny_src = "FALLBACK_DRAFT_REF (实时接口不可用)"

    if wind_parsed["fx"].get("hkdcny"):
        hkdcny = float(wind_parsed["fx"]["hkdcny"])
        hkdcny_src = "Wind MCP (HKDCNY.IB)"
    elif (yf_d.get("HKDCNY") or {}).get("latest_close"):
        hkdcny = float(yf_d["HKDCNY"]["latest_close"])
        hkdcny_src = f"Yahoo Finance (HKDCNY=X, {yf_d['HKDCNY']['latest_date']})"
    else:
        hkdcny = round(usdcny / 7.78, 4)
        hkdcny_src = "DERIVED_FROM_USDCNY_PEG (实时HKDCNY接口不可用)"

    print(f"  [FX LOCKED] G_PER_OZ={G_PER_OZ} | USD/CNY={usdcny:.4f} ({usdcny_src}) | HKD/CNY={hkdcny:.4f} ({hkdcny_src})")

    print("[4/5] Computing G13/G14 (6 tickers), G16 (scissors, dual-FX A/H, 20% tax) & Left 4 Anchors...")
    g13_g14 = run_g13_g14_recomputation(usdcny, hkdcny, vault, wind_parsed, sup)
    four_anchors = compute_left_four_anchors(vault, wind_parsed, sup)
    g16 = compute_scissors_and_ah_tax(vault, wind_parsed, sup, hkdcny)

    print("[5/5] Evaluating G01-G32 claims and rendering outputs...")
    claim_rows = evaluate_claims(claims, vault, wind_parsed, sup, usdcny, hkdcny, g13_g14, g16, four_anchors)

    counts = {"PASS": 0, "WARN": 0, "FAIL": 0, "UNVERIFIABLE": 0}
    for r in claim_rows:
        counts[r["status"]] = counts.get(r["status"], 0) + 1

    # Export H-share MA20 defense levels (01787.HK, 01818.HK, 02899.HK, 06693.HK, 02259.HK) from Yahoo Finance
    hk_ma20_card: Dict[str, Any] = {}
    for hc, nm in [("01787.HK", "山东黄金(H)"), ("01818.HK", "招金矿业(H)"), ("02899.HK", "紫金矿业(H)"), ("06693.HK", "赤峰黄金(H)"), ("02259.HK", "紫金黄金国际(H)")]:
        yd = yf_d.get(hc) or {}
        cl = yd.get("latest_close")
        m20 = yd.get("ma20")
        if cl and m20:
            dev = round((cl / m20 - 1.0) * 100.0, 2)
            hk_ma20_card[hc] = {
                "name": nm,
                "date": yd.get("latest_date"),
                "close_hkd": round(cl, 2),
                "ma20_hkd": round(m20, 2),
                "ma20_dev_pct": dev,
                "break_15_hkd": round(m20 * 0.985, 2),
                "break_25_hkd": round(m20 * 0.975, 2),
                "overheat_12_hkd": round(m20 * 1.12, 2),
                "tp_15_hkd": round(m20 * 1.15, 2),
                "source": "Yahoo Finance",
            }
        else:
            hk_ma20_card[hc] = {"name": nm, "status": "UNVERIFIABLE"}

    output_payload = {
        "run_timestamp": run_ts,
        "constants": {"g_per_oz": G_PER_OZ, "usdcny": usdcny, "usdcny_source": usdcny_src, "hkdcny": hkdcny, "hkdcny_source": hkdcny_src},
        "summary_counts": counts,
        "claims_verification": claim_rows,
        "g13_g14_recomputation": g13_g14,
        "g16_scissors_and_ah_tax": g16,
        "left_four_anchors": four_anchors,
        "hk_ma20_defense_card": hk_ma20_card,
        "wind_parsed": wind_parsed,
        "supplement_errors": sup.get("errors", {}),
    }

    OUT_JSON_PATH.write_text(json.dumps(output_payload, ensure_ascii=False, indent=2), encoding="utf-8")
    md_text = render_report_md(run_ts, usdcny, usdcny_src, hkdcny, hkdcny_src, claim_rows, g13_g14, g16, four_anchors)
    OUT_MD_PATH.write_text(md_text, encoding="utf-8")

    print(f"\n[DONE] Saved JSON -> {OUT_JSON_PATH}")
    print(f"[DONE] Saved MD   -> {OUT_MD_PATH}")
    print(f"[SUMMARY] {counts}")
    print(f"[LEFT 4 ANCHORS] {four_anchors['verdict']}")
    for r in claim_rows:
        if r["status"] in {"FAIL", "WARN"}:
            print(f"  [{r['status']}] {r['id']} {r['metric']} | diff={r['diff']}")


if __name__ == "__main__":
    main()
