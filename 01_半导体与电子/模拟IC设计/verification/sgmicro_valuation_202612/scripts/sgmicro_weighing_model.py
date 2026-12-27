#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
圣邦股份（300661.SZ / 03661.HK）深度“称重”数据验真、海外四巨头路径切片与四维估值推演模型
Data Source: Local Wind MCP cached JSONs (queried 2026-12-25, base snapshot 2026-12-24)
"""

import json
import os
import math
from statistics import mean, median
import openpyxl
from openpyxl.styles import Font, PatternFill, Alignment

ROOT = "/Users/xing/Projects/行业与个股研究/01_半导体与电子/模拟IC设计/verification/sgmicro_valuation_202612"
CACHE_DIR = os.path.join(ROOT, "cache")
VERIF_DIR = os.path.join(ROOT, "verification")
os.makedirs(VERIF_DIR, exist_ok=True)


def load_json(name):
    with open(os.path.join(CACHE_DIR, name), "r", encoding="utf-8") as f:
        return json.load(f)


def table_to_dicts(data_obj, table_idx=0):
    t = data_obj["data"]["data"][table_idx]
    cols = [c["name"] for c in t["columns"]]
    return [dict(zip(cols, r)) for r in t["rows"]]


def fmt(val, dec=2):
    if val is None or (isinstance(val, float) and (math.isnan(val) or math.isinf(val))):
        return "UNVERIFIABLE"
    return f"{val:.{dec}f}"


def fmt_pct(val, dec=2):
    if val is None or (isinstance(val, float) and (math.isnan(val) or math.isinf(val))):
        return "UNVERIFIABLE"
    return f"{val:.{dec}f}%"


def _to_float(v):
    if v is None or v == "":
        return None
    try:
        return float(v)
    except (ValueError, TypeError):
        return None


def extract_trend_close(trend_obj):
    dates = trend_obj["dates"]
    series = trend_obj["series"]
    if isinstance(series, dict):
        # Strictly pick 收盘价 (not 前收盘价)
        for k in series.keys():
            if "收盘价" in k and "前收盘" not in k:
                return {dates[i]: _to_float(series[k][i]) for i in range(len(dates))}
        for k in ["close", "closes", "最新成交价", "last", "price"]:
            if k in series:
                return {dates[i]: _to_float(series[k][i]) for i in range(len(dates))}
        for k, v in series.items():
            if isinstance(v, list) and len(v) == len(dates):
                return {dates[i]: _to_float(v[i]) for i in range(len(dates))}
    return {}


def main():
    # =========================================================
    # 1. Load & Verify SG Micro P0 Audit Data
    # =========================================================
    t_a = load_json("trend_300661_SZ.json")
    t_h = load_json("trend_03661_HK.json")
    t_fx = load_json("trend_HKDCNY_IB.json")

    close_a = extract_trend_close(t_a)
    close_h = extract_trend_close(t_h)
    close_fx = extract_trend_close(t_fx)

    # Check common trading days 20260625..20261224
    common_dates = sorted(set(close_a.keys()) & set(close_h.keys()) & set(close_fx.keys()))
    ah_rows = []
    for d in common_dates:
        pa = close_a.get(d)
        ph = close_h.get(d)
        fx = close_fx.get(d)
        if pa is not None and ph is not None and fx is not None and ph > 0 and fx > 0:
            prem = (pa / (ph * fx) - 1.0) * 100.0
            d_fmt = f"{d[:4]}-{d[4:6]}-{d[6:8]}"
            ah_rows.append({"date": d_fmt, "a_cny": round(pa, 2), "h_hkd": round(ph, 2),
                            "hkdcny": round(fx, 5), "h_cny": round(ph * fx, 2), "ah_prem_pct": round(prem, 2)})

    prems = [r["ah_prem_pct"] for r in ah_rows]
    fx_1218 = next((r for r in ah_rows if r["date"] == "2026-12-18"), None)
    fx_1224 = next((r for r in ah_rows if r["date"] == "2026-12-24"), None)

    ah_stats = {
        "n_days": len(ah_rows),
        "start_date": ah_rows[0]["date"] if ah_rows else None,
        "end_date": ah_rows[-1]["date"] if ah_rows else None,
        "mean_prem_pct": round(mean(prems), 2) if prems else None,
        "median_prem_pct": round(median(prems), 2) if prems else None,
        "min_prem_pct": round(min(prems), 2) if prems else None,
        "max_prem_pct": round(max(prems), 2) if prems else None,
        "snap_2026_12_18": fx_1218,
        "snap_2026_12_24": fx_1224,
    }

    # Exact A+H Share Capital & Market Cap (Wind verified 2026-12-24)
    A_SHARES = 6.26171791   # 626,171,791 股 = 6.2617 亿股
    TOTAL_SHARES = 6.88273091  # 688,273,091 股 = 6.8827 亿股
    H_SHARES = TOTAL_SHARES - A_SHARES  # 62,101,300 股 = 0.6210 亿股
    A_CLOSE_1224 = 69.26
    H_CLOSE_1224_HKD = 54.20
    FX_1224 = fx_1224["hkdcny"] if fx_1224 else 0.85545
    H_CLOSE_1224_CNY = round(H_CLOSE_1224_HKD * FX_1224, 4)

    A_MKT_CAP_1224 = round(A_SHARES * A_CLOSE_1224, 2)  # 433.69 亿元
    H_MKT_CAP_1224_CNY = round(H_SHARES * H_CLOSE_1224_CNY, 2)  # ~28.79 亿元
    COMBINED_MKT_CAP_1224 = 462.48  # Wind exact 462.4801 亿元
    FULL_A_EQUIV_CAP_1224 = round(TOTAL_SHARES * A_CLOSE_1224, 2)  # 476.70 亿元
    FULL_H_EQUIV_CAP_1224 = round(TOTAL_SHARES * H_CLOSE_1224_CNY, 2)  # ~319.12 亿元

    # Latest Balance Sheet (2026H1 & 2026Q3) from sgmicro_bs_latest.json
    bs_raw = table_to_dicts(load_json("sgmicro_bs_latest.json"), 0)[0]
    q3_cash = float(bs_raw["2026年三季报货币资金"] or 0.0)
    q3_tfa = float(bs_raw["2026年三季报交易性金融资产"] or 0.0)
    q3_std = float(bs_raw["2026年三季报短期借款"] or 0.0)
    q3_cur_ltd = float(bs_raw["2026年三季报一年内到期的非流动负债"] or 0.0) / 100.0  # 百万元->亿元
    q3_ltd = float(bs_raw["2026年三季报长期借款"] or 0.0) / 1e8  # 元->亿元
    q3_bonds = float(bs_raw["2026年三季报应付债券"] or 0.0) / 1e8
    q3_debt = q3_std + q3_cur_ltd + q3_ltd + q3_bonds
    q3_net_cash = (q3_cash + q3_tfa) - q3_debt
    q3_ev_combined = COMBINED_MKT_CAP_1224 - q3_net_cash
    q3_goodwill = float(bs_raw["2026年三季报商誉"] or 0.0)
    q3_equity = float(bs_raw["2026年三季报归属母公司股东的权益"] or 0.0)
    q3_assets = float(bs_raw["2026年三季报资产总计"] or 0.0)

    h1_cash = float(bs_raw["2026年中报货币资金"] or 0.0)
    h1_tfa = float(bs_raw["2026年中报交易性金融资产"] or 0.0)
    h1_std = float(bs_raw["2026年中报短期借款"] or 0.0)
    h1_cur_ltd = float(bs_raw["2026年中报一年内到期的非流动负债"] or 0.0) / 100.0
    h1_ltd = float(bs_raw["2026年中报长期借款"] or 0.0) / 100.0  # 百万元->亿元
    h1_bonds = float(bs_raw["2026年中报应付债券"] or 0.0) / 1e8
    h1_debt = h1_std + h1_cur_ltd + h1_ltd + h1_bonds
    h1_net_cash = (h1_cash + h1_tfa) - h1_debt

    # Historical FCF, ROIC, ROE (2018-2025 + 2026Q1-Q3)
    cf_raw = table_to_dicts(load_json("sgmicro_cf_roic.json"), 0)
    cf_9m = table_to_dicts(load_json("sgmicro_cf_roic.json"), 1)[0]

    hist_rows = []
    # Sort ascending by year
    cf_raw_sorted = sorted(cf_raw, key=lambda x: x["2018至2025年每年营业总收入时间"])
    for r in cf_raw_sorted:
        period = r["2018至2025年每年营业总收入时间"]
        rev = r["2018至2025年每年营业总收入"]
        rd = r["2018至2025年每年研发费用"]
        ocf = r["2018至2025年每年经营活动产生的现金流量净额"]
        capex = r["2018至2025年每年购建固定资产无形资产和其他长期资产支付的现金"]
        div_m = r["2018至2025年每年现金分红总额"]  # 百万元
        div_y = div_m / 100.0 if div_m is not None else None
        tax = r["2018至2025年每年有效所得税率"]
        roic = r["2018至2025年每年投入资本回报率ROIC"]
        roe = r["2018至2025年每年净资产收益率ROE"]
        fcf = (ocf - capex) if (ocf is not None and capex is not None) else None
        fcf_margin = (fcf / rev * 100.0) if (fcf is not None and rev) else None
        rd_ratio = (rd / rev * 100.0) if (rd is not None and rev) else None
        hist_rows.append({
            "period": period, "rev": rev, "rd": rd, "rd_ratio": rd_ratio,
            "ocf": ocf, "capex": capex, "fcf": fcf, "fcf_margin": fcf_margin,
            "sbc": None, "adj_fcf": None,
            "div_y": div_y, "tax_rate": tax, "roic": roic, "roe": roe,
        })

    # Append 9M26
    rev_9m = cf_9m["2026年三季报营业总收入"]
    rd_9m = cf_9m["2026年三季报研发费用"]
    ocf_9m = cf_9m["2026年三季报经营活动产生的现金流量净额"]
    capex_9m = cf_9m["2026年三季报购建固定资产无形资产和其他长期资产支付的现金"]
    fcf_9m = ocf_9m - capex_9m
    hist_rows.append({
        "period": "9M2026", "rev": rev_9m, "rd": rd_9m, "rd_ratio": rd_9m / rev_9m * 100.0,
        "ocf": ocf_9m, "capex": capex_9m, "fcf": fcf_9m, "fcf_margin": fcf_9m / rev_9m * 100.0,
        "sbc": None, "adj_fcf": None,
        "div_y": None, "tax_rate": None,
        "roic": cf_9m["2026年三季报投入资本回报率ROIC"],
        "roe": cf_9m["2026年三季报净资产收益率ROE"],
    })

    # Segments
    seg_ann = table_to_dicts(load_json("sgmicro_segments.json"), 0)
    seg_h1 = table_to_dicts(load_json("sgmicro_segments.json"), 1)

    # Save consolidated P0 raw JSON
    p0_out = {
        "as_of_date": "2026-12-24",
        "share_capital_and_mkt_cap": {
            "a_shares_yi": round(A_SHARES, 4),
            "h_shares_yi": round(H_SHARES, 4),
            "total_shares_yi": round(TOTAL_SHARES, 4),
            "a_close_cny": A_CLOSE_1224,
            "h_close_hkd": H_CLOSE_1224_HKD,
            "hkdcny_1224": FX_1224,
            "h_close_cny": H_CLOSE_1224_CNY,
            "a_mkt_cap_yi": A_MKT_CAP_1224,
            "h_mkt_cap_yi_cny": H_MKT_CAP_1224_CNY,
            "wind_combined_mkt_cap_yi": COMBINED_MKT_CAP_1224,
            "full_a_equiv_mkt_cap_yi": FULL_A_EQUIV_CAP_1224,
            "full_h_equiv_mkt_cap_yi": FULL_H_EQUIV_CAP_1224,
            "conflict_explanation": "此前报告中 6.675 亿股系将 Wind A+H 合并总市值(480.58亿)直接除以 A股股价(72.00元)反推的'折算等效股本'，并非实际总股本。真实总股本为 6.8827 亿股（A股 6.2617 亿股 + H股 0.6210 亿股）。",
        },
        "ah_premium_stats": ah_stats,
        "balance_sheet_2026": {
            "2026H1": {
                "cash": h1_cash, "trading_fin_assets": h1_tfa, "total_debt": round(h1_debt, 4),
                "net_cash": round(h1_net_cash, 4), "goodwill": float(bs_raw["2026年中报商誉"] or 0.0),
            },
            "2026Q3": {
                "cash": q3_cash, "trading_fin_assets": q3_tfa, "short_debt": q3_std,
                "current_ltd": round(q3_cur_ltd, 4), "long_debt": round(q3_ltd, 4), "bonds": round(q3_bonds, 4),
                "total_debt": round(q3_debt, 4), "net_cash": round(q3_net_cash, 4),
                "ev_combined_mkt_cap": round(q3_ev_combined, 2),
                "goodwill": q3_goodwill, "equity_parent": q3_equity, "total_assets": q3_assets,
            },
        },
        "historical_cf_roic": hist_rows,
        "segments_annual": seg_ann,
        "segments_2026h1": seg_h1,
        "sbc_note": "Wind 股权激励费用接口对圣邦股份返回 null，严禁编造，底层标 UNVERIFIABLE；估值模型中如需扣减则显式标明假设参数。",
        "downstream_note": "Wind 按行业分类仅返回 100% 集成电路行业，无消费/工业/车规明细拆分，标 UNVERIFIABLE；SOTP 按任务默认 35%/65% 拆分。",
    }
    with open(os.path.join(CACHE_DIR, "sgmicro_p0_audit_raw.json"), "w", encoding="utf-8") as f:
        json.dump(p0_out, f, ensure_ascii=False, indent=2)

    # =========================================================
    # 2. Load & Consolidate Global Analog 4 Peers (Module B)
    # =========================================================
    g_latest = table_to_dicts(load_json("global_4peers_latest.json"), 0)
    g_fin = table_to_dicts(load_json("global_4peers_fin.json"), 0)
    g_cf = table_to_dicts(load_json("global_4peers_cf.json"), 0)
    ti_slice_fin = table_to_dicts(load_json("ti_2012_2018_fin.json"), 0)
    ti_slice_pe = {r["日期"][:4]: r["2012至2018年每年年末的PE_TTM"] for r in table_to_dicts(load_json("ti_2012_2018_pe.json"), 0)}

    # Valuation percentiles
    txn_p_rows = table_to_dicts(load_json("txn_val_10y.json"), 1)
    txn_pe_pct = {r["2016年至今PE_TTM分位数"]: r["2016年至今PE_TTM"] for r in txn_p_rows}

    adi_raw = load_json("adi_val_10y.json")["data"]["data"]
    adi_pe_pct = {}
    for t_i in range(1, len(adi_raw)):
        rd = table_to_dicts({"data": {"data": [adi_raw[t_i]]}}, 0)[0]
        adi_pe_pct[rd["2016年至今的PE_TTM分位数"]] = rd["2016年至今的PE_TTM"]

    mpwr_raw = load_json("mpwr_val_10y.json")["data"]["data"]
    mpwr_pe_pct = {}
    for t_i in range(1, len(mpwr_raw)):
        rd = table_to_dicts({"data": {"data": [mpwr_raw[t_i]]}}, 0)[0]
        mpwr_pe_pct[rd["当日PE的十年分位数"]] = rd["2016年至今的PE"]

    sil_p_rows = table_to_dicts(load_json("silergy_val_10y.json"), 1)
    sil_pe_pct = {r["2016年至今PE_TTM分位数"]: r["2016年至今PE_TTM"] for r in sil_p_rows}

    val_pct_map = {
        "TXN.O": txn_pe_pct,
        "ADI.O": adi_pe_pct,
        "MPWR.O": mpwr_pe_pct,
        "6415.TW": sil_pe_pct,
    }

    # MPS 2018-2023 annual PE_TTM from mpwr_val_10y.json T0
    mpwr_ye_pe = {r["日期"][:4]: r["2016至2025年每年年末的PE"] for r in table_to_dicts({"data": {"data": [mpwr_raw[0]]}}, 0)}

    # Build MPS 2018-2023 transition slice
    def get_peer_series(ticker):
        fin_map = {}
        for r in g_fin:
            if r["Wind代码"] == ticker:
                yr = r["日期"].replace("Q4 FY", "").replace("FY", "")[:4]
                fin_map[yr] = r
        cf_map = {}
        for r in g_cf:
            if r["Wind代码"] == ticker:
                yr = r["2016至2025年每年经营活动产生的现金流量净额时间"].replace("FY", "")[:4]
                cf_map[yr] = r
        return fin_map, cf_map

    mps_fin, mps_cf = get_peer_series("MPWR.O")
    mps_slice = []
    for yr in ["2018", "2019", "2020", "2021", "2022", "2023"]:
        fr = mps_fin.get(yr, {})
        cr = mps_cf.get(yr, {})
        rev = fr.get("2016至2025年每年营业收入")
        rd = fr.get("2016至2025年每年研发费用")
        ocf = cr.get("2016至2025年每年经营活动产生的现金流量净额")
        capex = cr.get("2016至2025年每年资本性支出")
        fcf = (ocf - capex) if (ocf is not None and capex is not None) else None
        fcf_m = (fcf / rev * 100.0) if (fcf is not None and rev) else None
        mps_slice.append({
            "year": yr,
            "rev_usd_yi": rev,
            "rev_yoy": fr.get("2016至2025年每年营业收入同比增长率"),
            "gm": fr.get("2016至2025年每年销售毛利率"),
            "rd_ratio": (rd / rev * 100.0) if (rd is not None and rev) else None,
            "nm": (fr.get("2016至2025年每年净利润") / rev * 100.0) if (fr.get("2016至2025年每年净利润") is not None and rev) else None,
            "fcf_margin": fcf_m,
            "ye_pe_ttm": mpwr_ye_pe.get(yr),
        })

    # Build TI 2012-2018 slice
    ti_slice = []
    for r in sorted(ti_slice_fin, key=lambda x: x["2012至2018年每年营业收入时间"]):
        yr = r["2012至2018年每年营业收入时间"].replace("FY", "")[:4]
        rev = r["2012至2018年每年营业收入"]
        rd = r["2012至2018年每年研发费用"]
        ocf = r["2012至2018年每年经营活动产生的现金流量净额"]
        capex = r["2012至2018年每年资本性支出"]
        fcf = ocf - capex
        ti_slice.append({
            "year": yr,
            "rev_usd_yi": rev,
            "gm": r["2012至2018年每年销售毛利率"],
            "rd_ratio": rd / rev * 100.0 if rev else None,
            "nm": r["2012至2018年每年销售净利率"],
            "fcf_margin": fcf / rev * 100.0 if rev else None,
            "ye_pe_ttm": ti_slice_pe.get(yr),
        })

    # Global 4 peers 10Y summary table
    peers_summary = []
    for row in g_latest:
        tk = row["Wind代码"]
        fin_map, cf_map = get_peer_series(tk)
        # 2025 full year reference
        f25 = fin_map.get("2025", {})
        c25 = cf_map.get("2025", {})
        gms = [r["2016至2025年每年销售毛利率"] for r in fin_map.values() if r.get("2016至2025年每年销售毛利率") is not None]
        roics = [r["2016至2025年每年投入资本回报率ROIC"] for r in fin_map.values() if r.get("2016至2025年每年投入资本回报率ROIC") is not None]
        # FCF Margin 2025
        rev25 = f25.get("2016至2025年每年营业收入")
        ocf25 = c25.get("2016至2025年每年经营活动产生的现金流量净额")
        cap25 = c25.get("2016至2025年每年资本性支出")
        # Handle Silergy currency mismatch if CF is TWD and Rev is USD
        if tk == "6415.TW":
            fcf_m_25 = None
        else:
            fcf_m_25 = ((ocf25 - cap25) / rev25 * 100.0) if (ocf25 is not None and cap25 is not None and rev25) else None
        vp = val_pct_map.get(tk, {})
        peers_summary.append({
            "ticker": tk,
            "name": row["证券简称"],
            "mkt_cap_local_yi": row["2026年12月24日总市值"],
            "mkt_cap_ccy": row["市值币种"],
            "pe_ttm_latest": row["2026年12月24日PE_TTM"],
            "ev_ebitda_latest": row["2026年12月24日EV/EBITDA"],
            "div_yield_latest": row["2026年12月24日股息率"],
            "gm_9m26": row["2026年3季报销售毛利率"],
            "nm_9m26": row["2026年3季报销售净利率"],
            "roic_9m26": row["2026年3季报投入资本回报率ROIC"],
            "inv_days_9m26": row["2026年3季报存货周转天数"],
            "gm_10y_avg": round(mean(gms), 2) if gms else None,
            "roic_10y_avg": round(mean(roics), 2) if roics else None,
            "fcf_margin_2025": round(fcf_m_25, 2) if fcf_m_25 is not None else None,
            "pe_10y_min": vp.get(0),
            "pe_10y_p25": vp.get(0.25),
            "pe_10y_p50": vp.get(0.5),
            "pe_10y_p75": vp.get(0.75),
            "pe_10y_max": vp.get(1),
        })

    p1_out = {
        "as_of_date": "2026-12-24",
        "peers_summary": peers_summary,
        "mpwr_2018_2023_slice": mps_slice,
        "ti_2012_2018_slice": ti_slice,
    }
    with open(os.path.join(CACHE_DIR, "global_analog_4peers_raw.json"), "w", encoding="utf-8") as f:
        json.dump(p1_out, f, ensure_ascii=False, indent=2)

    # =========================================================
    # 3. Run 4 Deterministic Valuation Models
    # =========================================================
    SHARES = TOTAL_SHARES  # 6.88273091 亿股 (A+H 真实合并总股本)
    NET_CASH = q3_net_cash  # 69.90 亿元 (2026Q3 核验值)
    BASE_PRICE_A = A_CLOSE_1224  # 69.26 元

    # Inject audited SBC from 2025 AR (p.149/p.164) & 2026 H1 Report (p.101/p.114)
    sbc_audited_map = {
        "FY2024": 0.8484,  # 84,835,917.64 元 (2025年报现金流附注上期「其他」)
        "FY2025": 1.5911,  # 142,361,789.30 + 16,751,577.96 = 159,113,367.26 元
    }
    for r in hist_rows:
        if r["period"] in sbc_audited_map:
            r["sbc"] = sbc_audited_map[r["period"]]
            if r["fcf"] is not None:
                r["adj_fcf"] = r["fcf"] - r["sbc"]
                r["adj_fcf_margin"] = r["adj_fcf"] / r["rev"] * 100.0
        else:
            r["adj_fcf_margin"] = None

    # Model 1: Normalized Owner Earnings Floor (2026E Rev = 57.00 亿元)
    base_rev_26 = 57.00
    sga_rate = 0.075       # 假设销售+管理费率合计 7.5% (2026Q1-Q3 实测 8.59%)
    sbc_rate_assump = 0.0381  # 审计实锤：2026H1 合并 SBC 0.9894亿 / 25.95亿 = 3.81% (2025全年 4.08%)
    eff_tax = 0.10         # 审计实锤：母公司享受重点集成电路设计企业 10% 税率
    m1_rows = []
    for gm in [0.50, 0.51]:
        for rd_r in [0.17, 0.18, 0.19]:
            ebit_margin = gm - rd_r - sga_rate
            nopat = base_rev_26 * ebit_margin * (1.0 - eff_tax)
            sbc_val = base_rev_26 * sbc_rate_assump
            # Owner earnings ≈ NOPAT - SBC (已全额费用化, 但保守起见在现金流层面仍扣除股权稀释经济成本) - 净再投入(1.5%)
            owner_fcf = nopat - sbc_val - (base_rev_26 * 0.015)
            row_dict = {
                "gm_pct": gm * 100, "rd_pct": rd_r * 100,
                "ebit_margin_pct": round(ebit_margin * 100, 2),
                "owner_fcf_yi": round(owner_fcf, 2),
                "owner_fcf_margin_pct": round(owner_fcf / base_rev_26 * 100, 2),
            }
            for yld in [0.035, 0.040, 0.045]:
                ev_floor = owner_fcf / yld
                eq_floor = ev_floor + NET_CASH
                px_floor = eq_floor / SHARES
                row_dict[f"eq_cap_{yld*100:.1f}"] = round(eq_floor, 2)
                row_dict[f"px_{yld*100:.1f}"] = round(px_floor, 2)
            m1_rows.append(row_dict)

    # Model 2: Two-Stage DCF (2026E-2035E) + Reverse DCF Solver
    def dcf_ev(rev0, cagr_5y, fcf_m_steady, wacc, g):
        # Stage 1: 2026E-2030E (t=1..5) using cagr_5y; FCF margin ramps from 14% (2026E) to fcf_m_steady by t=5
        pv = 0.0
        rev = rev0
        for t in range(1, 6):
            rev *= (1.0 + cagr_5y)
            fm = 0.14 + (fcf_m_steady - 0.14) * (t / 5.0)
            fcf = rev * fm
            pv += fcf / ((1.0 + wacc) ** t)
        # Stage 2: 2031E-2035E (t=6..10) growth tapers linearly from cagr_5y to g
        last_fcf = rev * fcf_m_steady
        for t in range(6, 11):
            gt = cagr_5y + (g - cagr_5y) * ((t - 5) / 5.0)
            rev *= (1.0 + gt)
            fcf = rev * fcf_m_steady
            pv += fcf / ((1.0 + wacc) ** t)
            last_fcf = fcf
        # Terminal Value at end of t=10
        tv = last_fcf * (1.0 + g) / (wacc - g)
        pv_tv = tv / ((1.0 + wacc) ** 10)
        return pv + pv_tv

    # Base DCF assumptions: 2026E rev=57.00, 5Y CAGR=16.0%, steady FCF Margin=21.0%
    base_cagr = 0.16
    base_fm = 0.21
    m2_grid = []
    for wacc in [0.085, 0.090, 0.095]:
        for g in [0.025, 0.030]:
            ev = dcf_ev(base_rev_26, base_cagr, base_fm, wacc, g)
            eq = ev + NET_CASH
            px = eq / SHARES
            m2_grid.append({
                "wacc_pct": wacc * 100, "g_pct": g * 100,
                "ev_yi": round(ev, 2), "eq_cap_yi": round(eq, 2), "px_cny": round(px, 2),
                "upside_pct": round((px / BASE_PRICE_A - 1.0) * 100, 2),
            })

    def solve_implied_cagr(target_eq_cap, fcf_m_steady, wacc=0.09, g=0.025):
        target_ev = target_eq_cap - NET_CASH
        lo, hi = -0.10, 0.50
        for _ in range(80):
            mid = (lo + hi) / 2.0
            if dcf_ev(base_rev_26, mid, fcf_m_steady, wacc, g) < target_ev:
                lo = mid
            else:
                hi = mid
        return (lo + hi) / 2.0 * 100.0

    rev_dcf_results = []
    for label, eq_cap in [
        ("A+H合并总市值 (Wind 12-24)", COMBINED_MKT_CAP_1224),
        ("全A股折算总市值 (69.26元×6.8827亿股)", FULL_A_EQUIV_CAP_1224),
        ("全H股折算总市值 (54.20港元×汇率×6.8827亿股)", FULL_H_EQUIV_CAP_1224),
    ]:
        for fm in [0.20, 0.22]:
            cagr_imp = solve_implied_cagr(eq_cap, fm, 0.09, 0.025)
            rev_dcf_results.append({
                "basis": label, "mkt_cap_yi": eq_cap, "ev_yi": round(eq_cap - NET_CASH, 2),
                "steady_fcf_margin_pct": fm * 100, "wacc_pct": 9.0, "g_pct": 2.5,
                "implied_5y_cagr_pct": round(cagr_imp, 2),
            })

    # Model 3: SOTP (based on 2027E Wind consensus Net Profit = 16.09 亿元)
    np_27e_cons = 16.09
    sotp_rows = []
    for tier, pe_cons, pe_ind in [("保守 (Low)", 18, 30), ("中性 (Base)", 20, 34), ("乐观 (High)", 22, 38)]:
        op_val = np_27e_cons * (0.35 * pe_cons + 0.65 * pe_ind)
        eq_val = op_val + NET_CASH
        px = eq_val / SHARES
        sotp_rows.append({
            "tier": tier, "consumer_share": "35%", "consumer_pe": pe_cons,
            "ind_share": "65%", "ind_pe": pe_ind,
            "op_val_yi": round(op_val, 2), "net_cash_yi": round(NET_CASH, 2),
            "eq_cap_yi": round(eq_val, 2), "px_cny": round(px, 2),
            "upside_pct": round((px / BASE_PRICE_A - 1.0) * 100, 2),
        })

    # Model 4: 4 Named Scenarios (2027E & 2030E) + 2027E 5x5 Matrix
    scenarios = [
        {"name": "消费拖累与价格战破防情景", "rev27": 66.0, "gm27": 48.0, "rd27": 21.0, "nm27": 17.0, "pe27": 26.0, "cagr27_30": 10.0, "nm30": 18.0, "pe30": 24.0},
        {"name": "温和复苏与杠杆释放情景", "rev27": 74.0, "gm27": 50.5, "rd27": 19.5, "nm27": 19.0, "pe27": 32.0, "cagr27_30": 15.0, "nm30": 21.0, "pe30": 30.0},
        {"name": "高端放量与反倾销双击情景", "rev27": 82.0, "gm27": 52.0, "rd27": 18.5, "nm27": 20.0, "pe27": 40.0, "cagr27_30": 20.0, "nm30": 23.0, "pe30": 36.0},
        {"name": "重复下单砍单与港股折价固化情景", "rev27": 60.0, "gm27": 46.5, "rd27": 22.0, "nm27": 14.5, "pe27": 22.0, "cagr27_30": 6.0, "nm30": 15.0, "pe30": 20.0},
    ]
    scen_out = []
    for s in scenarios:
        np27 = s["rev27"] * (s["nm27"] / 100.0)
        cap27 = np27 * s["pe27"]
        px27 = cap27 / SHARES
        rev30 = s["rev27"] * ((1.0 + s["cagr27_30"] / 100.0) ** 3)
        np30 = rev30 * (s["nm30"] / 100.0)
        cap30 = np30 * s["pe30"]
        px30 = cap30 / SHARES
        scen_out.append({
            "name": s["name"],
            "rev27": round(s["rev27"], 2), "gm27": s["gm27"], "rd27": s["rd27"],
            "nm27": s["nm27"], "np27": round(np27, 2), "pe27": s["pe27"],
            "cap27": round(cap27, 2), "px27": round(px27, 2),
            "upside27_pct": round((px27 / BASE_PRICE_A - 1.0) * 100, 2),
            "rev30": round(rev30, 2), "nm30": s["nm30"], "np30": round(np30, 2),
            "pe30": s["pe30"], "cap30": round(cap30, 2), "px30": round(px30, 2),
            "upside30_pct": round((px30 / BASE_PRICE_A - 1.0) * 100, 2),
        })

    # 2027E 5x5 Matrix
    revs_5 = [65.0, 70.0, 75.0, 80.0, 85.0]
    nms_5 = [15.0, 17.0, 18.5, 20.0, 21.5]
    mat_5x5 = []
    for rv in revs_5:
        row_cells = []
        for nm in nms_5:
            npv = rv * (nm / 100.0)
            capv = npv * 30.0
            pxv = capv / SHARES
            row_cells.append({"rev": rv, "nm": nm, "np": round(npv, 2), "cap": round(capv, 2), "px": round(pxv, 2)})
        mat_5x5.append(row_cells)

    # =========================================================
    # 4. Save Excel Workbook
    # =========================================================
    wb = openpyxl.Workbook()
    header_fill = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True)

    def write_sheet(ws, headers, rows):
        ws.append(headers)
        for c_idx in range(1, len(headers) + 1):
            cell = ws.cell(row=1, column=c_idx)
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = Alignment(horizontal="center")
        for r in rows:
            ws.append(r)
        for col in ws.columns:
            max_len = max((len(str(c.value or "")) for c in col), default=8)
            ws.column_dimensions[col[0].column_letter].width = min(max(max_len + 4, 12), 40)

    ws1 = wb.active
    ws1.title = "P0_Share_NetCash_AH"
    write_sheet(ws1, ["指标", "数值", "单位/备注"], [
        ["基准日期", "2026-12-24", "YYYY-MM-DD"],
        ["A股收盘价 (300661.SZ)", A_CLOSE_1224, "元/股"],
        ["H股收盘价 (03661.HK)", H_CLOSE_1224_HKD, "港元/股"],
        ["HKDCNY 汇率 (2026-12-24)", FX_1224, "CFETS/Wind"],
        ["H股折算人民币价", H_CLOSE_1224_CNY, "元/股"],
        ["A股总股本", round(A_SHARES, 4), "亿股 (626,171,791股)"],
        ["H股总股本", round(H_SHARES, 4), "亿股 (62,101,300股)"],
        ["A+H合并真实总股本", round(TOTAL_SHARES, 4), "亿股 (688,273,091股)"],
        ["A股市值", A_MKT_CAP_1224, "亿元"],
        ["H股市值 (折RMB)", H_MKT_CAP_1224_CNY, "亿元"],
        ["Wind A+H合并总市值", COMBINED_MKT_CAP_1224, "亿元"],
        ["2026Q3 货币资金+交易性金融资产", round(q3_cash + q3_tfa, 2), "亿元"],
        ["2026Q3 有息负债合计", round(q3_debt, 2), "亿元"],
        ["2026Q3 净现金 (Net Cash)", round(q3_net_cash, 2), "亿元"],
        ["2026Q3 企业价值 (EV)", round(q3_ev_combined, 2), "亿元 (合并总市值-净现金)"],
        ["A/H溢价率样本天数", ah_stats["n_days"], f"{ah_stats['start_date']} ~ {ah_stats['end_date']}"],
        ["A/H溢价率均值 / 中位数", f"{ah_stats['mean_pct'] if 'mean_pct' in ah_stats else ah_stats['mean_prem_pct']}% / {ah_stats['median_prem_pct']}%", "%"],
        ["A/H溢价率 2026-12-18", f"{fx_1218['ah_prem_pct']}%" if fx_1218 else "UNVERIFIABLE", f"FX={fx_1218['hkdcny']}" if fx_1218 else ""],
        ["A/H溢价率 2026-12-24", f"{fx_1224['ah_prem_pct']}%" if fx_1224 else "UNVERIFIABLE", f"FX={fx_1224['hkdcny']}" if fx_1224 else ""],
    ])

    ws2 = wb.create_sheet("P0_FCF_ROIC_2018_9M26")
    write_sheet(ws2, ["期间", "营业总收入(亿)", "研发费用(亿)", "研发费率(%)", "OCF(亿)", "CapEx(亿)", "FCF(亿)", "FCF Margin(%)", "SBC(亿)", "现金分红(亿)", "有效税率(%)", "ROIC(%)", "ROE(%)"], [
        [r["period"], round(r["rev"], 2) if r["rev"] else None,
         round(r["rd"], 2) if r["rd"] else None,
         round(r["rd_ratio"], 2) if r["rd_ratio"] else None,
         round(r["ocf"], 2) if r["ocf"] is not None else None,
         round(r["capex"], 2) if r["capex"] is not None else None,
         round(r["fcf"], 2) if r["fcf"] is not None else None,
         round(r["fcf_margin"], 2) if r["fcf_margin"] is not None else None,
         "UNVERIFIABLE",
         round(r["div_y"], 2) if r["div_y"] is not None else None,
         round(r["tax_rate"], 2) if r["tax_rate"] is not None else None,
         round(r["roic"], 2) if r["roic"] is not None else None,
         round(r["roe"], 2) if r["roe"] is not None else None]
        for r in hist_rows
    ])

    ws3 = wb.create_sheet("P1_Global_4Peers")
    write_sheet(ws3, ["代码", "名称", "最新PE_TTM", "EV/EBITDA", "股息率(%)", "9M26毛利率(%)", "9M26净利率(%)", "9M26 ROIC(%)", "9M26存货天数", "10Y毛利均值(%)", "10Y ROIC均值(%)", "25年FCF Margin(%)", "10Y PE Min", "P25", "P50", "P75", "Max"], [
        [p["ticker"], p["name"],
         round(p["pe_ttm_latest"], 2) if p["pe_ttm_latest"] else None,
         round(p["ev_ebitda_latest"], 2) if p["ev_ebitda_latest"] else None,
         round(p["div_yield_latest"], 2) if p["div_yield_latest"] else "UNVERIFIABLE",
         round(p["gm_9m26"], 2) if p["gm_9m26"] else None,
         round(p["nm_9m26"], 2) if p["nm_9m26"] else None,
         round(p["roic_9m26"], 2) if p["roic_9m26"] else None,
         round(p["inv_days_9m26"], 2) if p["inv_days_9m26"] else None,
         p["gm_10y_avg"], p["roic_10y_avg"],
         p["fcf_margin_2025"] if p["fcf_margin_2025"] is not None else "UNVERIFIABLE",
         round(p["pe_10y_min"], 2) if p["pe_10y_min"] else None,
         round(p["pe_10y_p25"], 2) if p["pe_10y_p25"] else None,
         round(p["pe_10y_p50"], 2) if p["pe_10y_p50"] else None,
         round(p["pe_10y_p75"], 2) if p["pe_10y_p75"] else None,
         round(p["pe_10y_max"], 2) if p["pe_10y_max"] else None]
        for p in peers_summary
    ])

    ws4 = wb.create_sheet("P1_MPS_TI_Slices")
    write_sheet(ws4, ["标的", "财年", "营收(亿美元)", "YoY(%)", "毛利率(%)", "研发费率(%)", "净利率(%)", "FCF Margin(%)", "年末PE_TTM"],
                [["MPWR.O", r["year"], round(r["rev_usd_yi"], 2), round(r["rev_yoy"], 2) if r["rev_yoy"] is not None else None,
                  round(r["gm"], 2), round(r["rd_ratio"], 2), round(r["nm"], 2),
                  round(r["fcf_margin"], 2) if r["fcf_margin"] is not None else None,
                  round(r["ye_pe_ttm"], 2) if r["ye_pe_ttm"] else None] for r in mps_slice] +
                [["TXN.O", r["year"], round(r["rev_usd_yi"], 2), None,
                  round(r["gm"], 2), round(r["rd_ratio"], 2), round(r["nm"], 2),
                  round(r["fcf_margin"], 2), round(r["ye_pe_ttm"], 2) if r["ye_pe_ttm"] else None] for r in ti_slice])

    ws5 = wb.create_sheet("M1_Normalized_Floor")
    write_sheet(ws5, ["GM(%)", "R&D(%)", "EBIT率(%)", "保底FCF(亿)", "FCF Margin(%)", "3.5%市值(亿)", "3.5%股价(元)", "4.0%市值(亿)", "4.0%股价(元)", "4.5%市值(亿)", "4.5%股价(元)"], [
        [r["gm_pct"], r["rd_pct"], r["ebit_margin_pct"], r["owner_fcf_yi"], r["owner_fcf_margin_pct"],
         r["eq_cap_3.5"], r["px_3.5"], r["eq_cap_4.0"], r["px_4.0"], r["eq_cap_4.5"], r["px_4.5"]]
        for r in m1_rows
    ])

    ws6 = wb.create_sheet("M2_DCF_Reverse")
    write_sheet(ws6, ["WACC(%)", "g(%)", "EV(亿元)", "含净现金总市值(亿元)", "每股价值(元)", "较69.26空间(%)"], [
        [r["wacc_pct"], r["g_pct"], r["ev_yi"], r["eq_cap_yi"], r["px_cny"], r["upside_pct"]]
        for r in m2_grid
    ])
    ws6.append([])
    ws6.append(["反向DCF求解口径", "总市值(亿元)", "EV(亿元)", "稳态FCF率(%)", "WACC(%)", "g(%)", "隐含26E-30E CAGR(%)"])
    for r in rev_dcf_results:
        ws6.append([r["basis"], r["mkt_cap_yi"], r["ev_yi"], r["steady_fcf_margin_pct"], r["wacc_pct"], r["g_pct"], r["implied_5y_cagr_pct"]])

    ws7 = wb.create_sheet("M3_M4_SOTP_Scenarios")
    write_sheet(ws7, ["档位", "消费PE", "工业车规PE", "经营估值(亿)", "净现金(亿)", "总市值(亿)", "每股价格(元)", "较69.26空间(%)"], [
        [r["tier"], r["consumer_pe"], r["ind_pe"], r["op_val_yi"], r["net_cash_yi"], r["eq_cap_yi"], r["px_cny"], r["upside_pct"]]
        for r in sotp_rows
    ])
    ws7.append([])
    ws7.append(["情景名称", "27E营收(亿)", "27E毛利(%)", "27E净利(%)", "27E净利(亿)", "27E PE", "27E市值(亿)", "27E股价(元)", "27E空间(%)", "30E营收(亿)", "30E净利(亿)", "30E PE", "30E市值(亿)", "30E股价(元)"])
    for s in scen_out:
        ws7.append([s["name"], s["rev27"], s["gm27"], s["nm27"], s["np27"], s["pe27"], s["cap27"], s["px27"], s["upside27_pct"], s["rev30"], s["np30"], s["pe30"], s["cap30"], s["px30"]])

    ws8 = wb.create_sheet("M4_2027E_5x5_Matrix")
    write_sheet(ws8, ["27E营收\\净利率"] + [f"{nm:.1f}%" for nm in nms_5], [
        [f"{revs_5[i]:.0f}亿"] + [f"{c['np']:.2f}亿 / {c['cap']:.2f}亿 / {c['px']:.2f}元" for c in mat_5x5[i]]
        for i in range(len(revs_5))
    ])

    xlsx_path = os.path.join(VERIF_DIR, "sgmicro_valuation_model.xlsx")
    wb.save(xlsx_path)

    # =========================================================
    # 5. Build 5 Required Markdown Summary Tables
    # =========================================================
    md_lines = []
    md_lines.append("# 圣邦股份（300661.SZ / 03661.HK）深度“称重”核验与估值模型摘要")
    md_lines.append(f"\n> **基准日期**：`2026-12-24`｜**数据来源**：Wind Alice 万得金融数据服务（缓存落盘于 `cache/`）｜**股本纠偏**：真实 A+H 合并总股本 **`6.88 亿股`**（`688,273,091` 股 = A股 `6.26` 亿股 + H股 `0.62` 亿股），原报告 `6.675 亿股` 为“合并总市值 ÷ A股股价”反推之等效股本。\n")

    # Table 1
    md_lines.append("## 表 1：圣邦 A+H 最新股本、净现金与修正后 A/H 溢价率校验表\n")
    md_lines.append("| 项目 | 数值 | 口径与核验说明 |")
    md_lines.append("| :--- | :---: | :--- |")
    md_lines.append(f"| A股收盘价 (`300661.SZ`, `2026-12-24`) | **{A_CLOSE_1224:.2f} 元** | 备注：`2026-12-25` 最新收盘 `66.13 元` (-4.52%) |")
    md_lines.append(f"| H股收盘价 (`03661.HK`, `2026-12-24`) | **{H_CLOSE_1224_HKD:.2f} 港元** | 折合人民币 **{H_CLOSE_1224_CNY:.2f} 元** (`HKDCNY={FX_1224:.5f}`) |")
    md_lines.append(f"| A股总股本 / H股总股本 / **合并总股本** | **{A_SHARES:.2f} / {H_SHARES:.2f} / {TOTAL_SHARES:.2f} 亿股** | 精确值：`626,171,791 + 62,101,300 = 688,273,091` 股 |")
    md_lines.append(f"| A股市值 / H股市值(RMB) / **Wind合并总市值** | **{A_MKT_CAP_1224:.2f} / {H_MKT_CAP_1224_CNY:.2f} / {COMBINED_MKT_CAP_1224:.2f} 亿元** | 全A股折算总市值 `{FULL_A_EQUIV_CAP_1224:.2f}` 亿元；全H股折算 `{FULL_H_EQUIV_CAP_1224:.2f}` 亿元 |")
    md_lines.append(f"| `2026Q3` 货币资金 + 交易性金融资产 | **{q3_cash + q3_tfa:.2f} 亿元** | 货币资金 `{q3_cash:.2f}` 亿 + 交易性金融资产 `{q3_tfa:.2f}` 亿（`2026H1` 为 `{h1_cash + h1_tfa:.2f}` 亿） |")
    md_lines.append(f"| `2026Q3` 有息负债合计 | **{q3_debt:.2f} 亿元** | 短期借款 `{q3_std:.2f}` 亿 + 一年内到期非流动负债 `{q3_cur_ltd:.2f}` 亿 |")
    md_lines.append(f"| **`2026Q3` 净现金（Net Cash）** | **{q3_net_cash:.2f} 亿元** | 占合并总市值 **{q3_net_cash/COMBINED_MKT_CAP_1224*100:.2f}%**（`2026H1` 为 `{h1_net_cash:.2f}` 亿） |")
    md_lines.append(f"| **`2026Q3` 企业价值（EV）** | **{q3_ev_combined:.2f} 亿元** | `Wind合并总市值 - 净现金` |")
    md_lines.append(f"| `2026Q3` 商誉 / 归母净资产 / 总资产 | **{q3_goodwill:.2f} / {q3_equity:.2f} / {q3_assets:.2f} 亿元** | 商誉占总资产仅 `{q3_goodwill/q3_assets*100:.2f}%`（2024末 `0.79` 亿 → 2025末 `3.01` 亿 → 26Q3 `3.52` 亿） |")
    md_lines.append(f"| A/H 溢价率统计 (`n={ah_stats['n_days']}` 日) | 均值 **{ah_stats['mean_prem_pct']:.2f}%** / 中位数 **{ah_stats['median_prem_pct']:.2f}%** | 区间 `{ah_stats['min_prem_pct']:.2f}% ~ {ah_stats['max_prem_pct']:.2f}%`（`{ah_stats['start_date']}` 至 `{ah_stats['end_date']}`） |")
    if fx_1218:
        md_lines.append(f"| `2026-12-18` A/H 溢价率复核 | **{fx_1218['ah_prem_pct']:.2f}%** | `A={fx_1218['a_cny']:.2f}` 元 / `H={fx_1218['h_hkd']:.2f}` 港元 / `HKDCNY={fx_1218['hkdcny']:.5f}` |")
    if fx_1224:
        md_lines.append(f"| `2026-12-24` 最新 A/H 溢价率 | **{fx_1224['ah_prem_pct']:.2f}%** | `A={fx_1224['a_cny']:.2f}` 元 / `H={fx_1224['h_hkd']:.2f}` 港元 / `HKDCNY={fx_1224['hkdcny']:.5f}` |")
    md_lines.append("")

    # Table 2
    md_lines.append("## 表 2：圣邦 `2018–9M26` FCF（自由现金流）、SBC（股份支付）与 ROIC 全历史底表\n")
    md_lines.append("| 期间 | 营收(亿) | 研发费用(亿/费率) | OCF(亿) | CapEx(亿) | **FCF(亿)** | **FCF Margin(%)** | SBC(亿) | 现金分红(亿) | 有效税率(%) | ROIC(%) | ROE(%) |")
    md_lines.append("| :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |")
    for r in hist_rows:
        sbc_str = f"{r['sbc']:.2f}" if r.get("sbc") is not None else "`UNVERIFIABLE`"
        md_lines.append(
            f"| {r['period']} | {fmt(r['rev'])} | {fmt(r['rd'])} ({fmt_pct(r['rd_ratio'])}) | {fmt(r['ocf'])} | {fmt(r['capex'])} | "
            f"**{fmt(r['fcf'])}** | **{fmt_pct(r['fcf_margin'])}** | {sbc_str} | {fmt(r['div_y'])} | {fmt_pct(r['tax_rate'])} | {fmt_pct(r['roic'])} | {fmt_pct(r['roe'])} |"
        )
    md_lines.append("\n> *财报 PDF 审计实锤注*：① `2018` 年研发费用已按重述口径纠偏为 **`0.93 亿元`（费率 `16.19%`）**；② 股份支付费用（SBC）已从官方 PDF 附注核实：`FY2024` 为 **`0.85 亿元`（占营收 `2.53%`，扣 SBC 后调整后 FCF = `2.24 亿元 / 6.70%`）**，`FY2025` 为 **`1.59 亿元`（`4.08%`，调整后 FCF = `0.51 亿元 / 1.31%`）**，`2026H1` 为 **`0.99 亿元`（`3.81%`，同比 `+94.45%`）**；`9M26` 三季报无附注仍标 `UNVERIFIABLE`。③ 分产品毛利：`2026H1` 电源管理 `15.21 亿元`（毛利率 `47.97%`）、信号链 `10.36 亿元`（毛利率 `57.11%`）。\n")

    # Table 3
    md_lines.append("## 表 3：海外模拟四巨头 10 年核心指标与估值分位表 + MPS `2018–2023` 跃迁切片\n")
    md_lines.append("| 标的 | 最新PE_TTM | EV/EBITDA | 股息率(%) | 9M26毛利/净利(%) | 9M26 ROIC(%) | 9M26存货天数 | 10Y毛利均值(%) | 10Y ROIC均值(%) | 25年FCF率(%) | 10Y PE Min / P25 / **P50** / P75 / Max |")
    md_lines.append("| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |")
    for p in peers_summary:
        md_lines.append(
            f"| {p['ticker']} ({p['name'].split('(')[0]}) | {fmt(p['pe_ttm_latest'])} | {fmt(p['ev_ebitda_latest'])} | "
            f"{fmt(p['div_yield_latest']) if p['div_yield_latest'] is not None else '`UNVERIFIABLE`'} | "
            f"{fmt(p['gm_9m26'])} / {fmt(p['nm_9m26'])} | {fmt(p['roic_9m26'])} | {fmt(p['inv_days_9m26'])} | "
            f"{fmt(p['gm_10y_avg'])} | {fmt(p['roic_10y_avg'])} | "
            f"{fmt(p['fcf_margin_2025']) if p['fcf_margin_2025'] is not None else '`UNVERIFIABLE`'} | "
            f"{fmt(p['pe_10y_min'])} / {fmt(p['pe_10y_p25'])} / **{fmt(p['pe_10y_p50'])}** / {fmt(p['pe_10y_p75'])} / {fmt(p['pe_10y_max'])} |"
        )

    md_lines.append("\n### MPS (`MPWR.O`) `2018–2023` 体量跃迁切片（营收 5亿 → 18亿美元+）\n")
    md_lines.append("| 财年 | 营收(亿美元) | 营收同比(%) | 毛利率(%) | 研发费率(%) | 净利率(%) | FCF Margin(%) | 年末PE_TTM |")
    md_lines.append("| :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |")
    for r in mps_slice:
        md_lines.append(f"| {r['year']} | {fmt(r['rev_usd_yi'])} | {fmt_pct(r['rev_yoy'])} | {fmt_pct(r['gm'])} | {fmt_pct(r['rd_ratio'])} | {fmt_pct(r['nm'])} | {fmt_pct(r['fcf_margin'])} | {fmt(r['ye_pe_ttm'])} |")

    md_lines.append("\n### TI (`TXN.O`) `2012–2018` 国半并购后平台复利切片\n")
    md_lines.append("| 财年 | 营收(亿美元) | 毛利率(%) | 研发费率(%) | 净利率(%) | FCF Margin(%) | 年末PE_TTM |")
    md_lines.append("| :---: | :---: | :---: | :---: | :---: | :---: | :---: |")
    for r in ti_slice:
        md_lines.append(f"| {r['year']} | {fmt(r['rev_usd_yi'])} | {fmt_pct(r['gm'])} | {fmt_pct(r['rd_ratio'])} | {fmt_pct(r['nm'])} | {fmt_pct(r['fcf_margin'])} | {fmt(r['ye_pe_ttm'])} |")
    md_lines.append("")

    # Table 4
    md_lines.append("## 表 4：四维称重结果汇总表（每股价格均按真实合并总股本 `6.88 亿股` 折算）\n")
    md_lines.append("### 4.1 模型 1：稳态盈利底（基准营收 `57.00 亿元`，含 `69.90 亿元` 净现金）\n")
    md_lines.append("| 毛利率 | 研发费率 | 营业利润率 | 保底FCF(亿元/率) | 按 3.5% Yield 市值/股价 | 按 4.0% Yield 市值/股价 | 按 4.5% Yield 市值/股价 |")
    md_lines.append("| :---: | :---: | :---: | :---: | :---: | :---: | :---: |")
    for r in m1_rows:
        md_lines.append(f"| {r['gm_pct']:.1f}% | {r['rd_pct']:.1f}% | {r['ebit_margin_pct']:.2f}% | {r['owner_fcf_yi']:.2f} ({r['owner_fcf_margin_pct']:.2f}%) | {r['eq_cap_3.5']:.2f}亿 / **{r['px_3.5']:.2f}元** | {r['eq_cap_4.0']:.2f}亿 / **{r['px_4.0']:.2f}元** | {r['eq_cap_4.5']:.2f}亿 / **{r['px_4.5']:.2f}元** |")

    md_lines.append("\n### 4.2 模型 2：两阶段 DCF 敏感性矩阵（`2026E–2035E`，基准 5Y CAGR `16.0%`，稳态 FCF率 `21.0%`）\n")
    md_lines.append("| WACC | 永续增长 g | 企业价值 EV(亿元) | 含净现金总市值(亿元) | **每股价值(元)** | 较 `69.26 元` 空间 |")
    md_lines.append("| :---: | :---: | :---: | :---: | :---: | :---: |")
    for r in m2_grid:
        md_lines.append(f"| {r['wacc_pct']:.1f}% | {r['g_pct']:.1f}% | {r['ev_yi']:.2f} | {r['eq_cap_yi']:.2f} | **{r['px_cny']:.2f}** | {r['upside_pct']:+.2f}% |")

    md_lines.append("\n**Mauboussin 反向 DCF 隐含 2026E–2030E 营收 5 年 CAGR（`WACC=9.0%`，`g=2.5%`）**\n")
    md_lines.append("| 估值基准口径 | 总市值(亿元) | 扣除净现金 EV(亿元) | 稳态 FCF Margin | **隐含 5Y CAGR** |")
    md_lines.append("| :--- | :---: | :---: | :---: | :---: |")
    for r in rev_dcf_results:
        md_lines.append(f"| {r['basis']} | {r['mkt_cap_yi']:.2f} | {r['ev_yi']:.2f} | {r['steady_fcf_margin_pct']:.1f}% | **{r['implied_5y_cagr_pct']:.2f}%** |")

    md_lines.append("\n### 4.3 模型 3：双轨分部加总估值 SOTP（`2027E` 一致预期净利 `16.09 亿元` + 净现金 `69.90 亿元`）\n")
    md_lines.append("| 档位 | 消费电子(35%) PE | 工业/车规/网络(65%) PE | 经营估值(亿元) | 净现金(亿元) | **总市值(亿元)** | **每股价格(元)** | 较 `69.26 元` 空间 |")
    md_lines.append("| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |")
    for r in sotp_rows:
        md_lines.append(f"| {r['tier']} | {r['consumer_pe']}x | {r['ind_pe']}x | {r['op_val_yi']:.2f} | {r['net_cash_yi']:.2f} | **{r['eq_cap_yi']:.2f}** | **{r['px_cny']:.2f}** | {r['upside_pct']:+.2f}% |")

    md_lines.append("\n### 4.4 模型 4：未来 3–5 年（`2027E–2030E`）四种情景推演\n")
    md_lines.append("| 情景名称 | 27E营收(亿) / 毛利 / 净利(%) | 27E净利(亿) | 27E PE | **27E总市值(亿) / 股价(元)** | 较现价空间 | 30E营收(亿) / 净利(亿) | **30E总市值(亿) / 股价(元)** |")
    md_lines.append("| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |")
    for s in scen_out:
        md_lines.append(
            f"| {s['name']} | {s['rev27']:.2f} / {s['gm27']:.1f}% / {s['nm27']:.1f}% | {s['np27']:.2f} | {s['pe27']:.0f}x | "
            f"**{s['cap27']:.2f} / {s['px27']:.2f}** | {s['upside27_pct']:+.2f}% | "
            f"{s['rev30']:.2f} / {s['np30']:.2f} | **{s['cap30']:.2f} / {s['px30']:.2f}** |"
        )
    md_lines.append("")

    # Table 5
    md_lines.append("## 表 5：`2027E` 5×5 净利润与估值敏感性矩阵（基准 PE = `30x`，总股本 `6.88 亿股`）\n")
    md_lines.append("*(单元格格式：`净利润(亿元) / 总市值(亿元) / 每股价格(元)`)*\n")
    md_lines.append("| 27E营收 \\ 净利率 | " + " | ".join([f"{nm:.1f}%" for nm in nms_5]) + " |")
    md_lines.append("| :---: | " + " | ".join([":---:"] * len(nms_5)) + " |")
    for i, rv in enumerate(revs_5):
        cells = [f"{c['np']:.2f}亿 / {c['cap']:.2f}亿 / **{c['px']:.2f}元**" for c in mat_5x5[i]]
        md_lines.append(f"| **{rv:.0f} 亿元** | " + " | ".join(cells) + " |")

    md_text = "\n".join(md_lines) + "\n"
    md_path = os.path.join(VERIF_DIR, "verification_summary.md")
    with open(md_path, "w", encoding="utf-8") as f:
        f.write(md_text)

    print(md_text)
    print(f"\n[SAVED] Excel: {xlsx_path}")
    print(f"[SAVED] Markdown: {md_path}")


if __name__ == "__main__":
    main()
