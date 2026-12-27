#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
2027 A+H 贵金属（金+银）深度研究 — 白银重点标的量化核验与多金属 3×3 敏感度脚本。

重点标的：
  - 兴业银锡（000426.SZ）：银 + 锡双主业核心弹性（银漫矿业 + 宇邦矿业 + Atlas Tin）
  - 盛达资源（000603.SZ）：高纯度白银 + 铅锌伴生 + 菜园子铜金矿新投产

模块组成：
  1. Wind MCP 补查：2020–2025 穿越周期每股股利（DPS）、5 年 PB/PE 分位、最新总市值与盛达资源 2025 年报产量；
  2. Yahoo Finance 15 年白银与金银比（GSR = GC=F / SI=F）历史序列 + SIL/SLV 银矿股杠杆比值；
  3. 兴业银锡（银×锡）& 盛达资源（银×铅锌）3×3 归母净利润弹性矩阵与 +10% 银价弹性（严格标为 FORECAST_ASSUMPTION）；
  4. 本地 MarketDataVault：两标的 MA20 交易执行卡、相对白银/黄金剪刀差、及与 Lucky 活跃持仓 1 年期收益率相关性（>0.65 预警）；
  5. 输出 verification/silver_audit_results.json（缺失字段一律显式标记 UNVERIFIABLE）。
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
import yaml

SCRIPT_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = SCRIPT_DIR.parent
VAULT_DIR = Path("/Users/xing/Projects/MarketDataVault")
LUCKY_DIR = Path("/Users/xing/Projects/Lucky")
OUT_JSON = SCRIPT_DIR / "silver_audit_results.json"

if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import data_utils as du  # noqa: E402

G_PER_OZ = 31.1035
USD_CNY_REF = 6.7030  # 与主线 v2.4/v2.5 实时汇率锚对齐

GOLD_A_PEERS = [
    ("601899.SH", "紫金矿业"),
    ("600489.SH", "中金黄金"),
    ("600988.SH", "赤峰黄金"),
    ("000975.SZ", "山金国际"),
    ("600547.SH", "山东黄金"),
]

SILVER_TARGETS = [
    ("000426.SZ", "兴业银锡", "T2 银锡高弹性(盯复产)"),
    ("000603.SZ", "盛达资源", "T2 纯银核心(高毛利)"),
]


def params_hash(obj: Dict[str, Any]) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()[:12]


def pct_rank(series: pd.Series, val: float) -> float:
    arr = series.dropna().values
    if len(arr) == 0:
        return float("nan")
    return round(float((arr <= val).mean() * 100.0), 1)


def load_lucky_active_tickers() -> List[Tuple[str, str]]:
    """只读提取 Lucky/portfolio.yaml 中的活跃 A 股持仓代码。"""
    pf_path = LUCKY_DIR / "portfolio.yaml"
    if not pf_path.exists():
        return []
    data = yaml.safe_load(pf_path.read_text(encoding="utf-8")) or {}
    out: List[Tuple[str, str]] = []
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
    seen = set()
    uniq: List[Tuple[str, str]] = []
    for c, n in out:
        if c not in seen:
            seen.add(c)
            uniq.append((c, n))
    return uniq


def load_vault_kline(code: str) -> Optional[pd.DataFrame]:
    p = VAULT_DIR / "kline_cache" / f"{code}.csv"
    if not p.exists():
        return None
    df = pd.read_csv(p)
    if "date" not in df.columns or "close" not in df.columns:
        return None
    df["date"] = pd.to_datetime(df["date"])
    df["close"] = pd.to_numeric(df["close"], errors="coerce")
    return df.dropna(subset=["close"]).sort_values("date").reset_index(drop=True)


def query_wind_silver() -> Dict[str, Any]:
    """调用 Wind MCP 补齐兴业银锡、盛达资源 2020-2025 分红、5年分位、市值与盛达 2025 年报产量。"""
    queries = {
        "silver_dps_20_25": (
            "查询兴业银锡(000426.SZ)和盛达资源(000603.SZ) 2020年、2021年、2022年、2023年、2024年、2025年各年度每股股利(税前)和现金分红比例(股利支付率)"
        ),
        "silver_val_5y_pct": (
            "查询兴业银锡(000426.SZ)和盛达资源(000603.SZ)最新总市值、总股本、市盈率PE(TTM)、市净率PB(LF)、近5年PE分位数、近5年PB分位数"
        ),
        "shengda_2025_output": (
            "查询盛达资源(000603.SZ)2025年年报披露的矿产银产量(吨)、矿产铅产量(吨)、矿产锌产量(吨)、矿产金产量(千克)以及银/铅/锌/金毛利率"
        ),
        "silver_consensus_26_27": (
            "查询兴业银锡(000426.SZ)和盛达资源(000603.SZ)2026年和2027年Wind一致预测归母净利润(亿元)"
        ),
    }
    res: Dict[str, Any] = {}
    for tag, q in queries.items():
        r = du.query_wind_nl(tag, q, timeout=60, verbose=True)
        res[tag] = r
        print(f"  -> {tag}: ok={r.get('ok')} tables={len(r.get('tables') or [])} err={r.get('error')}")
        if not r.get("ok") and "WIND_CREDITS_EXHAUSTED" in str(r.get("error", "")):
            print("  [WARN] Wind credits exhausted; stopping further Wind queries.")
            break
    return res


def fetch_yf_close(sym: str, start: str = "2011-01-01", end: str = "2026-12-23") -> Optional[pd.Series]:
    try:
        import yfinance as yf
        df = yf.download(sym, start=start, end=end, progress=False, auto_adjust=False)
        if df is None or df.empty:
            return None
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = [c[0] for c in df.columns]
        s = df["Close"].dropna().astype(float)
        s.index = pd.to_datetime(s.index).tz_localize(None)
        return s.sort_index()
    except Exception as exc:
        print(f"  [WARN] Yahoo Finance fetch {sym} failed: {exc}")
        return None


def analyze_silver_macro() -> Dict[str, Any]:
    """拉取 15 年 COMEX 白银/黄金、SLV、SIL，计算金银比（GSR）历史分位与 2026 统计特征。"""
    print("[Macro] Downloading SI=F, GC=F, SLV, SIL from Yahoo Finance (2011-2026)...")
    si = fetch_yf_close("SI=F")
    gc = fetch_yf_close("GC=F")
    slv = fetch_yf_close("SLV")
    sil = fetch_yf_close("SIL")

    out: Dict[str, Any] = {"status": "OK" if (si is not None and gc is not None) else "UNVERIFIABLE"}
    if si is not None and gc is not None:
        df = pd.DataFrame({"gold": gc, "silver": si}).dropna()
        df["gsr"] = df["gold"] / df["silver"]
        latest_dt = df.index[-1].strftime("%Y-%m-%d")
        latest_si = float(df["silver"].iloc[-1])
        latest_gc = float(df["gold"].iloc[-1])
        latest_gsr = float(df["gsr"].iloc[-1])

        # 2026 stats
        s26 = df[df.index >= "2026-01-01"]
        si_peak_26 = float(s26["silver"].max()) if not s26.empty else None
        si_peak_dt = s26["silver"].idxmax().strftime("%Y-%m-%d") if not s26.empty else None
        si_trough_26 = float(s26["silver"].min()) if not s26.empty else None
        si_trough_dt = s26["silver"].idxmin().strftime("%Y-%m-%d") if not s26.empty else None
        si_ytd_base = float(df[df.index < "2026-01-01"]["silver"].iloc[-1]) if (df.index < "2026-01-01").any() else None
        si_20d = (latest_si / float(df["silver"].iloc[-21]) - 1.0) * 100.0 if len(df) > 21 else None
        si_60d = (latest_si / float(df["silver"].iloc[-61]) - 1.0) * 100.0 if len(df) > 61 else None
        si_ytd = (latest_si / si_ytd_base - 1.0) * 100.0 if si_ytd_base else None
        si_vol_26 = float(s26["silver"].pct_change().dropna().std() * np.sqrt(252) * 100.0) if len(s26) > 10 else None

        # RMB/kg and RMB/g conversion (excl. VAT for clean USD parity comparison)
        si_rmb_per_g = latest_si * USD_CNY_REF / G_PER_OZ
        si_rmb_per_kg = si_rmb_per_g * 1000.0

        # 2026 quarterly avg
        q_avgs = {}
        for q, (m1, m2) in [("Q1", ("2026-01-01", "2026-03-31")), ("Q2", ("2026-04-01", "2026-06-30")), ("Q3", ("2026-07-01", "2026-09-30")), ("Q4_to_date", ("2026-10-01", "2026-12-31"))]:
            sub = s26[(s26.index >= m1) & (s26.index <= m2)]["silver"]
            q_avgs[q] = round(float(sub.mean()), 2) if not sub.empty else None

        out["silver_comex"] = {
            "symbol": "SI=F",
            "latest_date": latest_dt,
            "latest_usd_oz": round(latest_si, 2),
            "parity_rmb_per_g": round(si_rmb_per_g, 2),
            "parity_rmb_per_kg": round(si_rmb_per_kg, 0),
            "usd_cny_anchor": USD_CNY_REF,
            "chg_20d_pct": round(si_20d, 2) if si_20d is not None else None,
            "chg_60d_pct": round(si_60d, 2) if si_60d is not None else None,
            "chg_ytd_pct": round(si_ytd, 2) if si_ytd is not None else None,
            "peak_2026_usd_oz": round(si_peak_26, 2) if si_peak_26 is not None else None,
            "peak_2026_date": si_peak_dt,
            "trough_2026_usd_oz": round(si_trough_26, 2) if si_trough_26 is not None else None,
            "trough_2026_date": si_trough_dt,
            "drawdown_from_peak_pct": round((latest_si / si_peak_26 - 1.0) * 100.0, 2) if si_peak_26 else None,
            "ann_vol_2026_pct": round(si_vol_26, 2) if si_vol_26 is not None else None,
            "quarterly_avg_2026": q_avgs,
        }
        out["gold_comex_latest"] = round(latest_gc, 2)
        out["gsr_15y"] = {
            "window": f"{df.index[0].strftime('%Y-%m-%d')} to {latest_dt}",
            "obs_days": int(len(df)),
            "latest": round(latest_gsr, 2),
            "pct_rank": pct_rank(df["gsr"], latest_gsr),
            "median": round(float(df["gsr"].median()), 2),
            "mean": round(float(df["gsr"].mean()), 2),
            "p10": round(float(df["gsr"].quantile(0.10)), 2),
            "p25": round(float(df["gsr"].quantile(0.25)), 2),
            "p75": round(float(df["gsr"].quantile(0.75)), 2),
            "p90": round(float(df["gsr"].quantile(0.90)), 2),
            "min": round(float(df["gsr"].min()), 2),
            "max": round(float(df["gsr"].max()), 2),
            "ma20": round(float(df["gsr"].tail(20).mean()), 2),
            "chg_20d": round(latest_gsr - float(df["gsr"].iloc[-21]), 2) if len(df) > 21 else None,
        }

        # Store monthly sampled series for plotting later (keeps JSON small)
        monthly = df.resample("ME").last().dropna()
        out["monthly_series"] = {
            "dates": [d.strftime("%Y-%m-%d") for d in monthly.index],
            "gold": [round(float(x), 2) for x in monthly["gold"].values],
            "silver": [round(float(x), 2) for x in monthly["silver"].values],
            "gsr": [round(float(x), 2) for x in monthly["gsr"].values],
        }

    if slv is not None and sil is not None:
        df_e = pd.DataFrame({"slv": slv, "sil": sil}).dropna()
        df_e["sil_slv"] = df_e["sil"] / df_e["slv"]
        latest_r = float(df_e["sil_slv"].iloc[-1])
        ma20_r = float(df_e["sil_slv"].tail(20).mean())
        chg20_r = (latest_r / float(df_e["sil_slv"].iloc[-21]) - 1.0) * 100.0 if len(df_e) > 21 else None
        out["sil_slv_ratio"] = {
            "latest_date": df_e.index[-1].strftime("%Y-%m-%d"),
            "slv_close": round(float(df_e["slv"].iloc[-1]), 2),
            "slv_ma20": round(float(df_e["slv"].tail(20).mean()), 2),
            "slv_chg_20d_pct": round((float(df_e["slv"].iloc[-1]) / float(df_e["slv"].iloc[-21]) - 1.0) * 100.0, 2) if len(df_e) > 21 else None,
            "sil_close": round(float(df_e["sil"].iloc[-1]), 2),
            "sil_slv_latest": round(latest_r, 4),
            "sil_slv_ma20": round(ma20_r, 4),
            "sil_slv_chg_20d_pct": round(chg20_r, 2) if chg20_r is not None else None,
            "sil_slv_15y_pct_rank": pct_rank(df_e["sil_slv"], latest_r),
            "sil_slv_15y_median": round(float(df_e["sil_slv"].median()), 4),
            "resonance_and_ok": bool(
                (float(df_e["slv"].iloc[-1]) >= float(df_e["slv"].tail(20).mean()))
                and (latest_r >= ma20_r)
                and ((chg20_r or 0.0) > 0)
            ),
        }
    return out


def compute_sensitivity_matrices(silver_price_usd: Optional[float]) -> Dict[str, Any]:
    """
    基于 2026H1 / 2026Q3 官方财报实际收入与毛利结构，构建透明参数的多金属 3×3 归母净利润弹性矩阵。
    严格标注为 FORECAST_ASSUMPTION（非公司官方指引）。

    核心推导逻辑：
      在其他条件（产量、单位开采成本、汇率、期间费用）不变的前提下，
      某金属价格变动 δ 时：
        ΔRevenue = Revenue_metal * δ
        ΔCost_var = ΔRevenue * τ_royalty（资源税及从价税费）
        ΔNP_attr = ΔRevenue * (1 - τ_royalty) * (1 - t_eff) * (1 - minority_ratio)
      再除以基准归母净利润 NP_0 得到弹性（%）。
    """
    # 1. 兴业银锡（000426.SZ）：严格锚定 9M26 实际营收构成 + 2026Q3 财报税率/少数股东比例
    # 9M26 营收 54.3846 亿：矿产银 31.4059 亿 (57.75%)、矿产锡 9.1953 亿 (16.91%)、锌 7.7069 亿 (14.17%)
    # 9M26 利润总额 29.5673 亿，所得税 3.6007 亿 → 有效税率 12.18%
    # 9M26 净利润 25.9666 亿，归母净利润 25.2878 亿 → 归母比例 97.39%（少数股东仅 2.61%）
    # 扣非归母净利润 20.8405 亿（剔除转让双源有色 60% 股权投资收益 3.21 亿等非经常性损益）
    # 9M26 税金及附加 3.3187 亿 / 营收 54.3846 亿 ≈ 6.10%（资源税从价计征参考 τ_royalty = 6.0%）
    xy_params = {
        "company": "兴业银锡 (000426.SZ)",
        "tag": "FORECAST_ASSUMPTION",
        "basis_period": "9M26 实际年化（剔除非经常性损益基准，未含银漫采区复产增量）",
        "rev_total_9m26_yi": 54.3846,
        "rev_silver_9m26_yi": 31.4059,
        "rev_tin_9m26_yi": 9.1953,
        "rev_zinc_9m26_yi": 7.7069,
        "rev_lead_9m26_yi": 1.8754,
        "deduct_np_9m26_yi": 20.8405,
        "eff_tax_rate": 0.1218,
        "royalty_rate": 0.060,
        "attr_share": 0.9739,
        "silver_hedge_ratio": 0.0,
        "tin_hedge_ratio_end_h1": 0.0,
        "ann_factor": 4.0 / 3.0,
    }
    xy_base_np_ann = xy_params["deduct_np_9m26_yi"] * xy_params["ann_factor"]
    xy_rev_ag_ann = xy_params["rev_silver_9m26_yi"] * xy_params["ann_factor"]
    xy_rev_sn_ann = xy_params["rev_tin_9m26_yi"] * xy_params["ann_factor"]
    xy_mult = (1.0 - xy_params["royalty_rate"]) * (1.0 - xy_params["eff_tax_rate"]) * xy_params["attr_share"]

    shocks = [-0.15, 0.0, 0.15]
    xy_matrix = []
    for ds in shocks:
        row = []
        for dt in shocks:
            d_np = (xy_rev_ag_ann * ds + xy_rev_sn_ann * dt) * xy_mult
            new_np = xy_base_np_ann + d_np
            pct = d_np / xy_base_np_ann * 100.0
            row.append({"silver_chg": ds, "other_chg": dt, "delta_np_yi": round(d_np, 2), "np_yi": round(new_np, 2), "np_chg_pct": round(pct, 2)})
        xy_matrix.append(row)

    xy_ag_plus10_dnp = xy_rev_ag_ann * 0.10 * xy_mult
    xy_ag_plus10_pct = xy_ag_plus10_dnp / xy_base_np_ann * 100.0
    xy_sn_plus10_pct = xy_rev_sn_ann * 0.10 * xy_mult / xy_base_np_ann * 100.0

    # 2. 盛达资源（000603.SZ）：严格锚定 2026Q3 财报 + 2026H1 官方披露矿产银收入占比 62.14%
    # 9M26 营收 20.1659 亿，利润总额 9.8229 亿，所得税 1.8316 亿 → 有效税率 18.65%
    # 9M26 净利润 7.9913 亿，归母净利润 6.8462 亿 → 归母比例 85.67%（少数股东 14.33%）
    # 9M26 扣非归母净利润 6.8187 亿
    # 9M26 税金及附加 1.3454 亿 / 营收 20.1659 亿 ≈ 6.67%（τ_royalty = 6.7%）
    # 2026H1 披露：有色金属采选占营收 88.29%，其中矿产银占总营收 62.14%（占采选 70.38%），故采选内非银（主要是铅/锌及新投产金铜）约占总营收 26.15%
    # 注意：盛达资源 Q1 基本无产出（季节性停采），主要靠全年产销，此处以 9M26 实绩乘以 4/3 作为透明年化锚（同时对照 Wind 2026E 一致预期 11.11 亿）
    sd_params = {
        "company": "盛达资源 (000603.SZ)",
        "tag": "FORECAST_ASSUMPTION",
        "basis_period": "9M26 实际年化（含菜园子铜金矿 2026-08 正式投产前基数，Wind 26E 一致预期 11.11 亿）",
        "rev_total_9m26_yi": 20.1659,
        "silver_rev_share_h1": 0.6214,
        "pbzn_non_ag_share_h1": 0.2615,
        "deduct_np_9m26_yi": 6.8187,
        "eff_tax_rate": 0.1865,
        "royalty_rate": 0.0667,
        "attr_share": 0.8567,
        "silver_hedge_ratio": 0.0,
        "ann_factor": 4.0 / 3.0,
    }
    sd_base_np_ann = sd_params["deduct_np_9m26_yi"] * sd_params["ann_factor"]
    sd_rev_ag_ann = sd_params["rev_total_9m26_yi"] * sd_params["silver_rev_share_h1"] * sd_params["ann_factor"]
    sd_rev_pbzn_ann = sd_params["rev_total_9m26_yi"] * sd_params["pbzn_non_ag_share_h1"] * sd_params["ann_factor"]
    sd_mult = (1.0 - sd_params["royalty_rate"]) * (1.0 - sd_params["eff_tax_rate"]) * sd_params["attr_share"]

    sd_matrix = []
    for ds in shocks:
        row = []
        for dp in shocks:
            d_np = (sd_rev_ag_ann * ds + sd_rev_pbzn_ann * dp) * sd_mult
            new_np = sd_base_np_ann + d_np
            pct = d_np / sd_base_np_ann * 100.0
            row.append({"silver_chg": ds, "other_chg": dp, "delta_np_yi": round(d_np, 2), "np_yi": round(new_np, 2), "np_chg_pct": round(pct, 2)})
        sd_matrix.append(row)

    sd_ag_plus10_dnp = sd_rev_ag_ann * 0.10 * sd_mult
    sd_ag_plus10_pct = sd_ag_plus10_dnp / sd_base_np_ann * 100.0
    sd_pbzn_plus10_pct = sd_rev_pbzn_ann * 0.10 * sd_mult / sd_base_np_ann * 100.0

    # H126 unit direct cost reference for 兴业银锡
    # H126 mineral silver cost 686,281,310.25 RMB / sales 166.67 tons (166,670,000 g) = 4.12 RMB/g
    # H126 mineral silver revenue 2,510,619,058.05 RMB / sales 166.67 tons = 15.06 RMB/g
    xy_unit_ag_rev_rmb_g = 2510619058.05 / (166.67 * 1e6)
    xy_unit_ag_cost_rmb_g = 686281310.25 / (166.67 * 1e6)
    xy_unit_sn_cost_wan_t = (228910591.93 / 1e4) / 2650.31

    return {
        "silver_price_ref_usd_oz": silver_price_usd,
        "xingye_000426": {
            "params": xy_params,
            "params_fingerprint": params_hash(xy_params),
            "base_np_ann_yi": round(xy_base_np_ann, 2),
            "rev_ag_ann_yi": round(xy_rev_ag_ann, 2),
            "rev_sn_ann_yi": round(xy_rev_sn_ann, 2),
            "ag_plus10_delta_np_yi": round(xy_ag_plus10_dnp, 2),
            "ag_plus10_elasticity_pct": round(xy_ag_plus10_pct, 2),
            "ag_elasticity_coef": round(xy_ag_plus10_pct / 10.0, 2),
            "sn_plus10_elasticity_pct": round(xy_sn_plus10_pct, 2),
            "h126_unit_ag_rev_rmb_g": round(xy_unit_ag_rev_rmb_g, 2),
            "h126_unit_ag_cost_rmb_g": round(xy_unit_ag_cost_rmb_g, 2),
            "h126_unit_ag_cost_usd_oz": round(xy_unit_ag_cost_rmb_g * G_PER_OZ / USD_CNY_REF, 2),
            "h126_unit_sn_cost_wan_t": round(xy_unit_sn_cost_wan_t, 2),
            "matrix_axes": {"rows": "银价 (-15% / 0% / +15%)", "cols": "锡价 (-15% / 0% / +15%)"},
            "matrix_3x3": xy_matrix,
        },
        "shengda_000603": {
            "params": sd_params,
            "params_fingerprint": params_hash(sd_params),
            "base_np_ann_yi": round(sd_base_np_ann, 2),
            "rev_ag_ann_yi": round(sd_rev_ag_ann, 2),
            "rev_pbzn_ann_yi": round(sd_rev_pbzn_ann, 2),
            "ag_plus10_delta_np_yi": round(sd_ag_plus10_dnp, 2),
            "ag_plus10_elasticity_pct": round(sd_ag_plus10_pct, 2),
            "ag_elasticity_coef": round(sd_ag_plus10_pct / 10.0, 2),
            "pbzn_plus10_elasticity_pct": round(sd_pbzn_plus10_pct, 2),
            "matrix_axes": {"rows": "银价 (-15% / 0% / +15%)", "cols": "铅锌等伴生金属价 (-15% / 0% / +15%)"},
            "matrix_3x3": sd_matrix,
        },
    }


def compute_ma20_and_correlations(si_chg_20d: Optional[float], si_chg_60d: Optional[float], si_chg_ytd: Optional[float]) -> Dict[str, Any]:
    """基于 MarketDataVault 本地日线计算 MA20 执行卡、相对银价剪刀差与相关性体检。"""
    lucky_tickers = load_lucky_active_tickers()
    lucky_returns: Dict[str, pd.Series] = {}
    lucky_names: Dict[str, str] = {}
    for code, name in lucky_tickers:
        df = load_vault_kline(code)
        if df is not None and len(df) >= 60:
            s = df.set_index("date")["close"].pct_change().dropna()
            lucky_returns[code] = s
            lucky_names[code] = name

    gold_returns: Dict[str, pd.Series] = {}
    for code, name in GOLD_A_PEERS:
        df = load_vault_kline(code)
        if df is not None and len(df) >= 60:
            gold_returns[code] = df.set_index("date")["close"].pct_change().dropna()

    exec_cards = []
    corr_report = []
    silver_returns: Dict[str, pd.Series] = {}

    for code, name, role in SILVER_TARGETS:
        df = load_vault_kline(code)
        if df is None or len(df) < 25:
            exec_cards.append({"code": code, "name": name, "status": "UNVERIFIABLE"})
            continue
        df["ma20"] = df["close"].rolling(20).mean()
        close = float(df["close"].iloc[-1])
        ma20 = float(df["ma20"].iloc[-1])
        dev = (close / ma20 - 1.0) * 100.0
        dt = df["date"].iloc[-1].strftime("%Y-%m-%d")

        chg20 = (close / float(df["close"].iloc[-21]) - 1.0) * 100.0 if len(df) > 21 else None
        chg60 = (close / float(df["close"].iloc[-61]) - 1.0) * 100.0 if len(df) > 61 else None
        df_pre26 = df[df["date"] < "2026-01-01"]
        ytd = (close / float(df_pre26["close"].iloc[-1]) - 1.0) * 100.0 if not df_pre26.empty else None
        df_26 = df[df["date"] >= "2026-01-01"]
        peak_26 = float(df_26["close"].max()) if not df_26.empty else None
        dd_peak = (close / peak_26 - 1.0) * 100.0 if peak_26 else None

        if dev > 15.0:
            zone = "🔴 亢奋止盈区 (>+15%)"
        elif dev > 12.0:
            zone = "🟠 过热警戒区 (+12%~+15%)"
        elif dev >= 0.0:
            zone = "🟢 站稳MA20甜蜜带 (0%~+12%)"
        elif dev >= -1.5:
            zone = "🟡 防抖缓冲观察 (-1.5%~0%)"
        else:
            zone = "🔵 破位防御 (< -1.5%)"

        exec_cards.append({
            "code": code,
            "name": name,
            "role": role,
            "as_of_date": dt,
            "close": round(close, 2),
            "ma20": round(ma20, 2),
            "ma20_dev_pct": round(dev, 2),
            "stop_buffer_1_5pct": round(ma20 * 0.985, 2),
            "stop_break_2_5pct": round(ma20 * 0.975, 2),
            "tp_warn_12pct": round(ma20 * 1.12, 2),
            "tp_euphoria_15pct": round(ma20 * 1.15, 2),
            "zone": zone,
            "chg_20d_pct": round(chg20, 2) if chg20 is not None else None,
            "chg_60d_pct": round(chg60, 2) if chg60 is not None else None,
            "chg_ytd_pct": round(ytd, 2) if ytd is not None else None,
            "peak_2026": round(peak_26, 2) if peak_26 is not None else None,
            "dd_from_2026_peak_pct": round(dd_peak, 2) if dd_peak is not None else None,
            "div_vs_si_20d_pct": round(chg20 - si_chg_20d, 2) if (chg20 is not None and si_chg_20d is not None) else None,
            "div_vs_si_60d_pct": round(chg60 - si_chg_60d, 2) if (chg60 is not None and si_chg_60d is not None) else None,
            "div_vs_si_ytd_pct": round(ytd - si_chg_ytd, 2) if (ytd is not None and si_chg_ytd is not None) else None,
        })

        # 1Y correlations
        s = df.set_index("date")["close"].pct_change().dropna().tail(250)
        silver_returns[code] = s
        high_alerts = []
        top_corr = []
        for lc, ls in lucky_returns.items():
            if lc == code:
                continue
            aligned = pd.concat([s, ls], axis=1).dropna()
            if len(aligned) >= 60:
                c = float(aligned.iloc[:, 0].corr(aligned.iloc[:, 1]))
                top_corr.append((lc, lucky_names.get(lc, ""), round(c, 3)))
                if c > 0.65:
                    high_alerts.append({"code": lc, "name": lucky_names.get(lc, ""), "corr": round(c, 3)})
        top_corr.sort(key=lambda x: x[2], reverse=True)

        gold_corrs = {}
        for gc, gs in gold_returns.items():
            aligned = pd.concat([s, gs], axis=1).dropna()
            if len(aligned) >= 60:
                gold_corrs[gc] = round(float(aligned.iloc[:, 0].corr(aligned.iloc[:, 1])), 3)

        corr_report.append({
            "code": code,
            "name": name,
            "lucky_active_count": len(lucky_tickers),
            "alerts_gt_065": high_alerts,
            "top3_lucky": [{"code": x[0], "name": x[1], "corr": x[2]} for x in top_corr[:3]],
            "corr_with_gold_peers": gold_corrs,
        })

    # Silver pair correlation
    pair_corr = None
    if "000426.SZ" in silver_returns and "000603.SZ" in silver_returns:
        al = pd.concat([silver_returns["000426.SZ"], silver_returns["000603.SZ"]], axis=1).dropna()
        if len(al) >= 60:
            pair_corr = round(float(al.iloc[:, 0].corr(al.iloc[:, 1])), 3)

    return {
        "exec_cards": exec_cards,
        "correlations": corr_report,
        "silver_pair_corr_000426_vs_000603": pair_corr,
    }


def main() -> None:
    run_ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    print(f"[{run_ts}] Starting Silver Audit & Multi-Metal Sensitivity Pipeline...")

    wind_res = query_wind_silver()
    macro_res = analyze_silver_macro()

    si_info = macro_res.get("silver_comex", {})
    sens_res = compute_sensitivity_matrices(si_info.get("latest_usd_oz"))
    tech_res = compute_ma20_and_correlations(
        si_info.get("chg_20d_pct"),
        si_info.get("chg_60d_pct"),
        si_info.get("chg_ytd_pct"),
    )

    payload = {
        "run_timestamp": run_ts,
        "g_per_oz": G_PER_OZ,
        "usd_cny_anchor": USD_CNY_REF,
        "macro_and_gsr": macro_res,
        "sensitivity": sens_res,
        "technical_and_correlation": tech_res,
        "wind_queries": wind_res,
    }
    OUT_JSON.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\n[DONE] Saved -> {OUT_JSON}")

    # Compact console summary
    if "gsr_15y" in macro_res:
        g = macro_res["gsr_15y"]
        print(f"  GSR 15Y: latest={g['latest']} (pct={g['pct_rank']}%, med={g['median']}, p25={g['p25']}, p75={g['p75']})")
    if "silver_comex" in macro_res:
        sc = macro_res["silver_comex"]
        print(f"  SI=F: ${sc['latest_usd_oz']}/oz (parity ¥{sc['parity_rmb_per_g']}/g | ¥{sc['parity_rmb_per_kg']:.0f}/kg), 20D={sc['chg_20d_pct']}%, 60D={sc['chg_60d_pct']}%, YTD={sc['chg_ytd_pct']}%, peak=${sc['peak_2026_usd_oz']}/oz ({sc['drawdown_from_peak_pct']}%)")
    if "sil_slv_ratio" in macro_res:
        sr = macro_res["sil_slv_ratio"]
        print(f"  SIL/SLV: {sr['sil_slv_latest']} (MA20={sr['sil_slv_ma20']}, 20D={sr['sil_slv_chg_20d_pct']}%, 15Y_pct={sr['sil_slv_15y_pct_rank']}%)")
    print(f"  000426 +10% Ag elasticity: +{sens_res['xingye_000426']['ag_plus10_elasticity_pct']}% (+{sens_res['xingye_000426']['ag_plus10_delta_np_yi']}亿)")
    print(f"  000603 +10% Ag elasticity: +{sens_res['shengda_000603']['ag_plus10_elasticity_pct']}% (+{sens_res['shengda_000603']['ag_plus10_delta_np_yi']}亿)")
    for card in tech_res["exec_cards"]:
        print(f"  MA20 {card['name']}({card['code']}): close={card.get('close')} ma20={card.get('ma20')} dev={card.get('ma20_dev_pct')}% {card.get('zone')}")
    print(f"  Pair corr 000426 vs 000603: {tech_res['silver_pair_corr_000426_vs_000603']}")


if __name__ == "__main__":
    main()
