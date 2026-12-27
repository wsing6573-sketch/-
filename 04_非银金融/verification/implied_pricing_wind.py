#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Non-Bank Financial Implied Market Pricing Analysis (Wind-First Strict Mode).
Priority:
  1. Local MarketDataVault Wind caches (fundamentals_220, daily_prices, wind_forward_consensus, 2026-12-15 insurers compare)
  2. Live Wind MCP via Lucky/wind_client.py (Note: WindPy is not installed on macOS; documented explicitly)
  3. Explicit UNVERIFIABLE (WIND_MISSING / WIND_PERMISSION_DENIED) — NEVER silently substitute AKShare/Sina as Wind!
"""

import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

BASE_DIR = Path("/Users/xing/Projects/04_非银金融")
VAULT_DIR = Path("/Users/xing/Projects/MarketDataVault")
LUCKY_DIR = Path("/Users/xing/Projects/Lucky")
OUT_JSON = BASE_DIR / "verification" / "implied_pricing_wind_results.json"
SUPPLEMENT_JSON = BASE_DIR / "verification" / "wind_supplement_results.json"

if str(LUCKY_DIR) not in sys.path:
    sys.path.insert(0, str(LUCKY_DIR))

from wind_client import WindCreditsExhausted, call_wind  # noqa: E402

A_BROKERS = [
    ("600030.SH", "中信证券", "06030.HK"),
    ("601211.SH", "国泰海通", "02611.HK"),
    ("000776.SZ", "广发证券", "01776.HK"),
    ("601688.SH", "华泰证券", "06886.HK"),
    ("300059.SZ", "东方财富", None),
]

A_INSURERS = [
    ("601318.SH", "中国平安", "02318.HK"),
    ("601601.SH", "中国太保", "02601.HK"),
    ("601319.SH", "中国人保", "02328.HK"),
    ("601628.SH", "中国人寿", "02628.HK"),
    ("601336.SH", "新华保险", "01336.HK"),
]

GORDON_R = 8.5
GORDON_G = 1.5
EV_R0 = 4.0
DISCLOSED_SENS_BPS = 50.0

# Verified 26H1 embedded-value figures from interim reports / Wind announcement extracts.
# Wind NL "2026年中报内含价值" is NOT trusted as group EV until scope+unit checks pass.
VERIFIED_EV = {
    "601318.SH": {
        "name": "中国平安",
        "group_ev_yi": 15678.00,
        "life_ev_yi": 9708.39,
        "anw_yi": None,
        "vif_yi": None,
        "delta_ev_minus_50bps_yi": None,
        "delta_vif_minus_50bps_yi": None,
        "sens_step_bps": None,
        "source": "2026H1中报：集团EV 15,678.00亿；寿险及健康险EV 9,708.39亿；敏感性数值表 UNVERIFIABLE",
    },
    "601601.SH": {
        "name": "中国太保",
        "group_ev_yi": 6369.38,
        "life_ev_yi": 4847.38,
        "anw_yi": 3818.2,
        "vif_yi": 2551.2,
        "delta_ev_minus_50bps_yi": -694.38,
        "delta_vif_minus_50bps_yi": -694.38,
        "sens_step_bps": 50.0,
        "source": "2026H1中报：集团EV 6,369.38亿；寿险EV 4,847.38亿；投资收益率-50bps ΔVIF -694.38亿",
    },
    "601628.SH": {
        "name": "中国人寿",
        "group_ev_yi": 16142.07,
        "life_ev_yi": 16142.07,
        "anw_yi": 10474.0,
        "vif_yi": 5668.1,
        "delta_ev_minus_50bps_yi": None,
        "delta_vif_minus_50bps_yi": -1408.60,
        "sens_step_bps": 40.0,
        "source": "2026H1中报：集团EV 16,142.07亿；披露步长为投资回报率-10%（约-40bps），ΔVIF -1,408.60亿",
    },
    "601336.SH": {
        "name": "新华保险",
        "group_ev_yi": 3103.84,
        "life_ev_yi": 3103.84,
        "anw_yi": 2269.5,
        "vif_yi": 834.4,
        "delta_ev_minus_50bps_yi": -407.30,
        "delta_vif_minus_50bps_yi": -407.30,
        "sens_step_bps": 50.0,
        "source": "2026H1中报：集团EV 3,103.84亿；投资回报率-50bps ΔEV -407.30亿 / -13.12%",
    },
    "601319.SH": {
        "name": "中国人保",
        "group_ev_yi": None,
        "life_ev_yi": 1479.37,
        "anw_yi": None,
        "vif_yi": None,
        "delta_ev_minus_50bps_yi": None,
        "delta_vif_minus_50bps_yi": None,
        "sens_step_bps": None,
        "source": "财险主锚看PB；Wind 中报内含价值 1,479.37 按寿险口径处理，集团P/EV不适用",
    },
}


def _collect_tables(node: Any, out: List[Dict[str, Any]]):
    if isinstance(node, dict):
        if "columns" in node and "rows" in node:
            cols_raw = node.get("columns") or []
            cols = []
            units = []
            for c in cols_raw:
                if isinstance(c, dict):
                    cols.append(c.get("name"))
                    units.append(c.get("unit"))
                else:
                    cols.append(str(c))
                    units.append(None)
            rows = node.get("rows") or []
            if cols and rows:
                out.append({"columns": cols, "units": units, "rows": rows})
        for v in node.values():
            _collect_tables(v, out)
    elif isinstance(node, list):
        for item in node:
            _collect_tables(item, out)


def query_wind_nl(tag: str, question: str, timeout: int = 45) -> Dict[str, Any]:
    print(f"  [Wind MCP] {tag}: {question[:80]}...")
    try:
        resp = call_wind("general", "general_query_data", {"question": question}, timeout=timeout)
        tables: List[Dict[str, Any]] = []
        _collect_tables(resp, tables)
        raw_str = json.dumps(resp, ensure_ascii=False)
        restricted = ("无权限" in raw_str) or ("受限指标" in raw_str) or ("权限不足" in raw_str)
        return {
            "tag": tag,
            "ok": True,
            "restricted": restricted,
            "tables": tables,
            "summary_preview": raw_str[:600],
        }
    except WindCreditsExhausted as e:
        return {"tag": tag, "ok": False, "error": f"WIND_CREDITS_EXHAUSTED: {e}", "tables": []}
    except Exception as e:
        return {"tag": tag, "ok": False, "error": f"{type(e).__name__}: {e}", "tables": []}


def _to_float(v: Any) -> Optional[float]:
    if v is None or v == "" or str(v).lower() in {"null", "none", "nan", "--"}:
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def _row_dicts(table: Dict[str, Any]) -> List[Dict[str, Any]]:
    cols = table.get("columns") or []
    units = table.get("units") or [None] * len(cols)
    out = []
    for row in table.get("rows") or []:
        item = {}
        for i, col in enumerate(cols):
            item[str(col)] = row[i] if i < len(row) else None
            item[f"__unit__{col}"] = units[i] if i < len(units) else None
        out.append(item)
    return out


def _find_col(row: Dict[str, Any], includes: List[str], excludes: Optional[List[str]] = None) -> Optional[str]:
    excludes = excludes or []
    for key in row:
        if key.startswith("__unit__"):
            continue
        if all(tok in key for tok in includes) and not any(ex in key for ex in excludes):
            return key
    return None


def _iter_query_rows(query: Dict[str, Any]) -> List[Dict[str, Any]]:
    rows = []
    for tb in query.get("tables") or []:
        rows.extend(_row_dicts(tb))
    return rows


def parse_cfets_cn10y(query: Dict[str, Any]) -> Dict[str, Any]:
    if not query.get("ok"):
        return {"status": "UNVERIFIABLE", "reason": query.get("error") or "WIND_QUERY_FAILED"}
    for row in _iter_query_rows(query):
        col = _find_col(row, ["中国货币网"]) or _find_col(row, ["国债到期收益率:10年", "中国货币网"])
        date_col = _find_col(row, ["日期"])
        if col and _to_float(row.get(col)) is not None:
            val = _to_float(row.get(col))
            if val is None or not (0.5 <= val <= 5.0):
                continue
            return {
                "status": "PASS",
                "value_pct": val,
                "date": row.get(date_col) if date_col else None,
                "field": col,
                "source": "Wind CFETS 中国货币网",
            }
    return {"status": "UNVERIFIABLE", "reason": "CFETS_10Y_FIELD_MISSING_OR_NULL"}


def normalize_ev_yi(value: Any, unit: Optional[str], field_name: str) -> Dict[str, Any]:
    raw = _to_float(value)
    if raw is None:
        return {"status": "UNVERIFIABLE", "reason": f"{field_name} is null", "ev_yi": None}
    unit_s = str(unit or "")
    # Magnitude-based unit check: listed-insurer EV is hundreds to tens of thousands of 亿元.
    if unit_s in {"元", "CNY", "人民币元"}:
        if raw >= 1e8:
            return {"status": "PASS", "ev_yi": round(raw / 1e8, 4), "unit_in": unit_s, "converted": True}
        return {
            "status": "UNVERIFIABLE",
            "reason": f"{field_name} unit declared as 元 but value {raw} is not a yuan-scale EV",
            "ev_yi": None,
            "raw": raw,
            "unit_in": unit_s,
        }
    if unit_s in {"亿元", "亿"} or unit_s == "":
        if 100.0 <= raw <= 50000.0:
            status = "PASS" if unit_s in {"亿元", "亿"} else "PASS_UNIT_INFERRED_YI"
            return {"status": status, "ev_yi": raw, "unit_in": unit_s or "MISSING", "converted": False}
        if raw >= 1e8:
            return {"status": "PASS", "ev_yi": round(raw / 1e8, 4), "unit_in": unit_s or "MISSING", "converted": True}
        return {
            "status": "UNVERIFIABLE",
            "reason": f"{field_name} value {raw} outside EV 亿元 range",
            "ev_yi": None,
            "raw": raw,
        }
    return {"status": "UNVERIFIABLE", "reason": f"unsupported EV unit {unit_s}", "ev_yi": None, "raw": raw}


def classify_ev_scope(code: str, wind_ev_yi: Optional[float]) -> Dict[str, Any]:
    verified = VERIFIED_EV.get(code) or {}
    group_ev = verified.get("group_ev_yi")
    life_ev = verified.get("life_ev_yi")
    if wind_ev_yi is None:
        return {"scope": "UNVERIFIABLE", "reason": "WIND_EV_MISSING"}
    if group_ev is not None and abs(wind_ev_yi - group_ev) <= 1.0:
        return {"scope": "GROUP", "matched": group_ev}
    if life_ev is not None and abs(wind_ev_yi - life_ev) <= 1.0:
        return {"scope": "LIFE", "matched": life_ev}
    return {
        "scope": "UNVERIFIABLE",
        "reason": f"Wind EV {wind_ev_yi} matches neither verified group {group_ev} nor life {life_ev}",
    }


def load_mktcap_yi() -> Dict[str, float]:
    out: Dict[str, float] = {}
    if not SUPPLEMENT_JSON.exists():
        return out
    data = json.loads(SUPPLEMENT_JSON.read_text(encoding="utf-8"))
    query = data.get("insurers_bvps_mktcap") or {}
    for row in _iter_query_rows(query):
        code = row.get("Wind代码")
        col = _find_col(row, ["总市值"])
        val = _to_float(row.get(col)) if col else None
        unit = row.get(f"__unit__{col}") if col else None
        if not code or val is None:
            continue
        if unit in {"元"} and val >= 1e8:
            val = val / 1e8
        elif unit in {"元"} and val < 1e8:
            continue
        if 100.0 <= val <= 50000.0:
            out[str(code)] = val
    return out


def gordon_implied_roe(pb: Optional[float]) -> Optional[float]:
    if pb is None or pb <= 0:
        return None
    return round(GORDON_G + pb * (GORDON_R - GORDON_G), 2)


def compute_r_impl_block(code: str, mkt_yi: Optional[float]) -> Dict[str, Any]:
    spec = VERIFIED_EV.get(code) or {}
    ev = spec.get("group_ev_yi")
    anw = spec.get("anw_yi")
    vif = spec.get("vif_yi")
    delta_ev = spec.get("delta_ev_minus_50bps_yi")
    delta_vif = spec.get("delta_vif_minus_50bps_yi")
    step = spec.get("sens_step_bps")
    result = {
        "code": code,
        "name": spec.get("name"),
        "mktcap_yi": mkt_yi,
        "group_ev_yi": ev,
        "life_ev_yi": spec.get("life_ev_yi"),
        "anw_yi": anw,
        "vif_yi": vif,
        "source": spec.get("source"),
        "r_impl_pct": None,
        "r_vif0_pct": None,
        "status": "UNVERIFIABLE",
        "reason": None,
        "interval": None,
    }
    if mkt_yi is None or ev is None or ev <= 0:
        result["reason"] = "MARKET_CAP_OR_GROUP_EV_MISSING"
        return result
    result["pev_group"] = round(mkt_yi / ev, 4)
    if anw is None or vif is None or delta_vif is None or step is None:
        result["reason"] = "ANW_VIF_OR_SENSITIVITY_UNVERIFIABLE"
        return result
    if vif <= 0 or anw <= 0:
        result["reason"] = "ANW_OR_VIF_NON_POSITIVE"
        return result

    r_vif0 = EV_R0 - (step / 100.0) * (vif / abs(delta_vif))
    result["r_vif0_pct"] = round(r_vif0, 2)

    if mkt_yi < anw:
        result["reason"] = "M_LT_ANW"
        result["interval"] = f"R_impl < {EV_R0 - step / 100.0:.2f}% ；市值已低于ANW，禁止输出单点隐含收益率"
        return result

    # Disclosed band: only interpolate inside ±step; never extrapolate beyond it.
    ev_at_minus = ev + (delta_ev if delta_ev is not None else delta_vif)
    if mkt_yi < ev_at_minus:
        vif_after = vif + delta_vif
        result["reason"] = "EXTRAPOLATION_BEYOND_DISCLOSED_BAND"
        if vif_after <= 0:
            result["reason"] = "VIF_CROSSES_ZERO_OUTSIDE_BAND"
        result["interval"] = (
            f"R_impl < {EV_R0 - step / 100.0:.2f}% ；"
            f"当前市值低于披露的 -{step:.0f}bps EV/VIF 情景，停止单点外推"
        )
        return result

    # Inside band: linear interpolation using disclosed step only.
    delta_for_ev = delta_ev if delta_ev is not None else delta_vif
    if delta_for_ev == 0:
        result["reason"] = "ZERO_SENSITIVITY"
        return result
    implied_steps = (ev - mkt_yi) / abs(delta_for_ev)
    r_impl = EV_R0 - implied_steps * (step / 100.0)
    band_low = EV_R0 - step / 100.0
    band_high = EV_R0 + step / 100.0
    if r_impl < band_low - 1e-9 or r_impl > band_high + 1e-9:
        result["reason"] = "EXTRAPOLATION_BEYOND_DISCLOSED_BAND"
        result["interval"] = f"[{band_low:.2f}%, {band_high:.2f}%] 之外"
        return result
    if r_impl <= r_vif0:
        result["reason"] = "VIF_CROSSES_ZERO"
        result["interval"] = f"R_impl <= R_VIF=0 ({r_vif0:.2f}%)"
        return result
    result["r_impl_pct"] = round(r_impl, 2)
    result["status"] = "PASS"
    result["reason"] = "WITHIN_DISCLOSED_SENSITIVITY_BAND"
    return result


def compute_implied_pricing(wind_queries: Dict[str, Any], vault_fu: Dict[str, Any], vault_dp: Dict[str, Any], vault_fc: Dict[str, Any]) -> Dict[str, Any]:
    rf = parse_cfets_cn10y(wind_queries.get("cn10y_wind") or {})
    rf_pct = rf.get("value_pct") if rf.get("status") == "PASS" else None

    fy27 = {}
    fy27_query = wind_queries.get("brokers_fy27_roe_bvps") or {}
    fy27_nulls = []
    if fy27_query.get("ok"):
        for row in _iter_query_rows(fy27_query):
            code = row.get("Wind代码")
            roe_col = _find_col(row, ["2027", "ROE"]) or _find_col(row, ["2027年预测净资产收益率"])
            bvps_col = _find_col(row, ["2027年预测每股净资产"])
            roe = _to_float(row.get(roe_col)) if roe_col else None
            if not code:
                continue
            if roe is None:
                fy27_nulls.append(code)
            fy27[str(code)] = {
                "fy27e_roe_pct": roe,
                "fy27e_bvps": _to_float(row.get(bvps_col)) if bvps_col else None,
                "source_query": "brokers_fy27_roe_bvps",
                "roe_field": roe_col,
            }
    bs_query = wind_queries.get("brokers_bs_consensus") or {}
    broker_bs = {}
    bs_null_fy27 = []
    if bs_query.get("ok"):
        for row in _iter_query_rows(bs_query):
            code = row.get("Wind代码")
            if not code:
                continue
            eq_col = _find_col(row, ["归属母公司股东的权益"]) or _find_col(row, ["归属于母公司"])
            oei_col = _find_col(row, ["其他权益工具"])
            fy27_roe_col = _find_col(row, ["2027", "ROE"])
            if fy27_roe_col and _to_float(row.get(fy27_roe_col)) is None:
                bs_null_fy27.append(str(code))
            broker_bs[str(code)] = {
                "parent_equity_yi": _to_float(row.get(eq_col)) if eq_col else None,
                "other_equity_yi": _to_float(row.get(oei_col)) if oei_col else None,
                "equity_field": eq_col,
                "oei_field": oei_col,
            }

    em_rows = _iter_query_rows(wind_queries.get("eastmoney_300059") or {})
    em_px = em_pb = em_div = em_eps26 = em_eps27 = None
    for row in em_rows:
        if row.get("Wind代码") != "300059.SZ" and "300059" not in str(row.get("Wind代码") or ""):
            continue
        px_col = _find_col(row, ["收盘价"])
        pb_col = _find_col(row, ["市净率"])
        div_col = _find_col(row, ["股息率"])
        eps_col = _find_col(row, ["预测每股收益"])
        if px_col:
            em_px = _to_float(row.get(px_col))
        if pb_col:
            em_pb = _to_float(row.get(pb_col))
        if div_col:
            em_div = _to_float(row.get(div_col))
        if eps_col and "2026" in eps_col:
            em_eps26 = _to_float(row.get(eps_col))
        if eps_col and "2027" in eps_col:
            em_eps27 = _to_float(row.get(eps_col))

    wind_ev_rows = {}
    ev_query = wind_queries.get("insurers_ev_consensus") or {}
    ev_checks = []
    if ev_query.get("ok"):
        for tb in ev_query.get("tables") or []:
            for row in _row_dicts(tb):
                code = str(row.get("Wind代码") or "")
                field = _find_col(row, ["中报内含价值"]) or _find_col(row, ["内含价值"], excludes=["新业务"])
                if not code or not field:
                    continue
                unit = row.get(f"__unit__{field}")
                # Units may be missing in older pulls; recover from summary if needed.
                if unit is None and "内含价值" in field:
                    preview = ev_query.get("summary_preview") or ""
                    if '"unit": "元"' in preview or '"unit":"元"' in preview:
                        unit = "元"
                norm = normalize_ev_yi(row.get(field), unit, field)
                scope = classify_ev_scope(code, norm.get("ev_yi"))
                wind_ev_rows[code] = {
                    "field": field,
                    "raw": row.get(field),
                    "unit": unit,
                    "normalize": norm,
                    "scope": scope,
                }
                ev_checks.append({"code": code, **wind_ev_rows[code]})

    mktcaps = load_mktcap_yi()
    fu_items = vault_fu.get("items", vault_fu)
    dp_items = vault_dp.get("items", vault_dp)
    fc_items = vault_fc.get("items", vault_fc)

    spread_erp = []
    for code, name, _h in A_BROKERS + A_INSURERS:
        close = _to_float((dp_items.get(code) or {}).get("close"))
        div = _to_float((fu_items.get(code) or {}).get("div_yield_ttm"))
        pb = _to_float((fu_items.get(code) or {}).get("pb_lf"))
        eps26 = _to_float((fc_items.get(code[:6]) or {}).get("est_eps_fy1"))
        eps27 = _to_float((fc_items.get(code[:6]) or {}).get("est_eps_fy2"))
        if code == "300059.SZ":
            close = em_px if em_px is not None else close
            div = em_div if em_div is not None else div
            pb = em_pb if em_pb is not None else pb
            eps26 = em_eps26 if em_eps26 is not None else eps26
            eps27 = em_eps27 if em_eps27 is not None else eps27
        row = {
            "code": code,
            "name": name,
            "close": close,
            "div_yield_ttm_pct": div,
            "pb_lf": pb,
            "fy26e_eps": eps26,
            "fy27e_eps": eps27,
            "rf_pct": rf_pct,
            "div_spread_pct": None,
            "fy26e_pe": None,
            "implied_erp_pct": None,
            "status": "PASS",
        }
        missing = []
        if close is None or close <= 0:
            missing.append("close")
        if div is None:
            missing.append("div_yield_ttm")
        if rf_pct is None:
            missing.append("rf")
        if eps26 is None or eps26 <= 0:
            missing.append("fy26e_eps")
        if missing:
            row["status"] = "UNVERIFIABLE"
            row["missing"] = missing
        else:
            row["div_spread_pct"] = round(div - rf_pct, 2)
            row["fy26e_pe"] = round(close / eps26, 2)
            row["implied_erp_pct"] = round(eps26 / close * 100.0 - rf_pct, 2)
        spread_erp.append(row)

    broker_gordon = []
    for code, name, _h in A_BROKERS:
        if code == "300059.SZ":
            pb = em_pb
            broker_gordon.append({
                "code": code,
                "name": name,
                "book_pb": pb,
                "true_pb_ex_perp": pb,
                "implied_roe_true_pb_pct": gordon_implied_roe(pb),
                "fy27e_roe_pct": None,
                "fy27e_roe_source": "eastmoney_300059 / no perpetual adjustment",
                "status": "PASS" if pb else "UNVERIFIABLE",
            })
            continue
        bs = broker_bs.get(code) or {}
        eq = bs.get("parent_equity_yi")
        oei = bs.get("other_equity_yi")
        book_pb = _to_float((fu_items.get(code) or {}).get("pb_lf"))
        fy27_roe = (fy27.get(code) or {}).get("fy27e_roe_pct")
        item = {
            "code": code,
            "name": name,
            "parent_equity_yi": eq,
            "other_equity_yi": oei,
            "book_pb": book_pb,
            "true_pb_ex_perp": None,
            "implied_roe_book_pb_pct": gordon_implied_roe(book_pb),
            "implied_roe_true_pb_pct": None,
            "fy27e_roe_pct": fy27_roe,
            "fy27e_roe_source": "brokers_fy27_roe_bvps",
            "status": "PASS",
        }
        if eq is None or eq <= 0 or oei is None or book_pb is None or book_pb <= 0:
            item["status"] = "UNVERIFIABLE"
            item["reason"] = "EQUITY_OEI_OR_PB_MISSING"
        else:
            true_eq = eq - oei
            if true_eq <= 0:
                item["status"] = "UNVERIFIABLE"
                item["reason"] = "TRUE_EQUITY_NON_POSITIVE"
            else:
                true_pb = book_pb * (eq / true_eq)
                item["true_common_equity_yi"] = round(true_eq, 2)
                item["true_pb_ex_perp"] = round(true_pb, 4)
                item["implied_roe_true_pb_pct"] = gordon_implied_roe(true_pb)
        if fy27_roe is None:
            item["fy27e_roe_status"] = "UNVERIFIABLE"
            item["fy27e_roe_note"] = "brokers_bs_consensus 的 2027 ROE 为空值，不得使用；必须以 brokers_fy27_roe_bvps 为准"
        broker_gordon.append(item)

    insurer_pev = []
    r_impl_rows = []
    for code, name, _h in A_INSURERS:
        spec = VERIFIED_EV[code]
        wind_ev = wind_ev_rows.get(code) or {}
        mkt = mktcaps.get(code)
        group_ev = spec.get("group_ev_yi")
        life_ev = spec.get("life_ev_yi")
        rec = {
            "code": code,
            "name": name,
            "mktcap_yi": mkt,
            "verified_group_ev_yi": group_ev,
            "verified_life_ev_yi": life_ev,
            "wind_ev_check": wind_ev,
            "pev_group": None,
            "pev_life": None,
            "adj_pev_35pct": None,
            "adj_pev_30pct": "UNVERIFIABLE",
            "adj_pev_30pct_reason": "3.0% 对应 -100bps，超出已披露 ±50bps 敏感性区间",
            "status": "PASS",
        }
        if wind_ev:
            scope = (wind_ev.get("scope") or {}).get("scope")
            norm_status = (wind_ev.get("normalize") or {}).get("status")
            if norm_status == "UNVERIFIABLE":
                rec["wind_ev_used"] = False
                rec["wind_ev_reject_reason"] = (wind_ev.get("normalize") or {}).get("reason")
            elif scope == "LIFE" and group_ev and life_ev and abs(group_ev - life_ev) > 1.0:
                rec["wind_ev_used"] = False
                rec["wind_ev_reject_reason"] = "WIND_RETURNED_LIFE_EV_NOT_GROUP_EV"
            else:
                rec["wind_ev_used"] = scope in {"GROUP", "LIFE"}
        if mkt and group_ev and group_ev > 0:
            rec["pev_group"] = round(mkt / group_ev, 4)
        elif code != "601319.SH":
            rec["status"] = "UNVERIFIABLE"
            rec["reason"] = "GROUP_EV_OR_MARKET_CAP_MISSING"
        if mkt and life_ev and life_ev > 0:
            rec["pev_life"] = round(mkt / life_ev, 4)
        delta = spec.get("delta_ev_minus_50bps_yi")
        step = spec.get("sens_step_bps")
        if mkt and group_ev and delta is not None and step == 50.0:
            adj_ev = group_ev + delta
            if adj_ev <= 0:
                rec["adj_pev_35pct"] = "UNVERIFIABLE"
                rec["adj_pev_35pct_reason"] = "ADJUSTED_EV_NON_POSITIVE"
            else:
                rec["adj_ev_35pct_yi"] = round(adj_ev, 2)
                rec["adj_pev_35pct"] = round(mkt / adj_ev, 4)
        else:
            rec["adj_pev_35pct"] = "UNVERIFIABLE"
            rec["adj_pev_35pct_reason"] = "OFFICIAL_MINUS_50BPS_SENSITIVITY_MISSING_OR_STEP_NOT_50BPS"
        insurer_pev.append(rec)
        r_impl_rows.append(compute_r_impl_block(code, mkt))

    ping_an = next(x for x in insurer_pev if x["code"] == "601318.SH")
    cpic = next(x for x in insurer_pev if x["code"] == "601601.SH")
    return {
        "rf": rf,
        "field_checks": {
            "brokers_fy27_roe_source": "brokers_fy27_roe_bvps",
            "brokers_bs_consensus_fy27_null_codes": bs_null_fy27,
            "brokers_fy27_roe_bvps_null_codes": fy27_nulls,
            "note": "券商 FY27E ROE 只接受 brokers_fy27_roe_bvps；brokers_bs_consensus 中的 2027 ROE/BVPS 空值不得回填",
        },
        "ev_unit_scope_checks": ev_checks,
        "dividend_spread_erp": spread_erp,
        "broker_gordon_pb_roe": broker_gordon,
        "insurer_pev": insurer_pev,
        "r_impl": r_impl_rows,
        "focus_checks": {
            "cpic_group_vs_life_ev": {
                "group_ev_yi": cpic.get("verified_group_ev_yi"),
                "life_ev_yi": cpic.get("verified_life_ev_yi"),
                "pev_group": cpic.get("pev_group"),
                "wind_reject_reason": cpic.get("wind_ev_reject_reason"),
                "r_impl": next(x for x in r_impl_rows if x["code"] == "601601.SH"),
            },
            "pingan_group_vs_life_ev": {
                "group_ev_yi": ping_an.get("verified_group_ev_yi"),
                "life_ev_yi": ping_an.get("verified_life_ev_yi"),
                "pev_group": ping_an.get("pev_group"),
                "pev_life": ping_an.get("pev_life"),
                "wind_reject_reason": ping_an.get("wind_ev_reject_reason"),
                "r_impl": next(x for x in r_impl_rows if x["code"] == "601318.SH"),
            },
        },
    }


def main():
    print(f"[{datetime.now().isoformat()}] Starting Wind-First Implied Pricing Data Pull...")

    dp = json.loads((VAULT_DIR / "wind_vault" / "daily_prices.json").read_text(encoding="utf-8"))
    fu = json.loads((VAULT_DIR / "wind_vault" / "fundamentals_220.json").read_text(encoding="utf-8"))
    fc = json.loads((VAULT_DIR / "cache" / "wind_forward_consensus.json").read_text(encoding="utf-8"))

    windpy_status = "UNAVAILABLE (macOS environment: ModuleNotFoundError: No module named 'WindPy'; routed to Wind MCP CLI 4.0 via Lucky/wind_client.py)"

    wind_queries = {}
    wind_queries["cn10y_wind"] = query_wind_nl(
        "cn10y_wind",
        "查询中国10年期国债到期收益率截至2026年12月18日的最新数值",
    )
    wind_queries["eastmoney_300059"] = query_wind_nl(
        "eastmoney_300059",
        "查询东方财富(300059.SZ)截至2026年12月18日的最新收盘价、PB(LF)、PE(TTM)、股息率(TTM)，以及2026年和2027年Wind一致预期EPS、BVPS、ROE、归母净利润",
    )
    wind_queries["brokers_bs_consensus"] = query_wind_nl(
        "brokers_bs_consensus",
        "查询中信证券(600030.SH)、国泰海通(601211.SH)、广发证券(000776.SZ)、华泰证券(601688.SH)2026年三季报归属于母公司股东权益合计和其他权益工具(永续债)，以及2026年和2027年Wind一致预期ROE和每股净资产BVPS",
    )
    wind_queries["insurers_ev_consensus"] = query_wind_nl(
        "insurers_ev_consensus",
        "查询中国平安(601318.SH)、中国太保(601601.SH)、中国人保(601319.SH)、中国人寿(601628.SH)、新华保险(601336.SH)的2026年和2027年Wind一致预期ROE、BVPS，以及2026年中报内含价值EV、P/EV、新业务价值NBV和投资收益率下降50bps的EV敏感性",
    )
    wind_queries["hk_stocks_fx"] = query_wind_nl(
        "hk_stocks_fx",
        "查询中信证券(6030.HK)、国泰海通(2611.HK)、广发证券(1776.HK)、华泰证券(6886.HK)、中国平安(2318.HK)、中国太保(2601.HK)、中国财险(2328.HK)、中国人寿(2628.HK)、新华保险(1336.HK)截至2026年12月18日的最新收盘价(港元)、市净率PB、股息率(TTM)，以及2026年12月18日港元兑人民币(HKDCNY.IB)汇率",
    )
    wind_queries["brokers_fy27_roe_bvps"] = query_wind_nl(
        "brokers_fy27_roe_bvps",
        "查询中信证券(600030.SH)、国泰海通(601211.SH)、广发证券(000776.SZ)、华泰证券(601688.SH)的2026年和2027年预测每股净资产平均值、2027年预测净资产收益率ROE平均值",
    )

    implied = compute_implied_pricing(wind_queries, fu, dp, fc)

    out = {
        "generated_at": datetime.now().isoformat(),
        "windpy_status": windpy_status,
        "local_cache_dates": {
            "daily_prices": dp.get("as_of_date"),
            "fundamentals_220": fu.get("updated_at"),
            "wind_forward_consensus": fc.get("as_of_date"),
        },
        "wind_mcp_queries": wind_queries,
        "implied_pricing": implied,
    }
    OUT_JSON.write_text(json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nSaved raw Wind pull + implied pricing to {OUT_JSON}")

    print("\n=== RF ===")
    print(implied.get("rf"))
    print("\n=== Focus EV / R_impl ===")
    print(json.dumps(implied.get("focus_checks"), ensure_ascii=False, indent=2))

    for k, v in wind_queries.items():
        print(f"\n=== {k} | ok={v.get('ok')} | restricted={v.get('restricted')} | tables={len(v.get('tables', []))} ===")
        if not v.get("ok"):
            print("  ERROR:", v.get("error"))
        for idx, tb in enumerate(v.get("tables", [])):
            print(f"  Table {idx} cols={tb['columns']}")
            for row in tb["rows"][:12]:
                print("   ", row)
        if not v.get("tables"):
            print("  preview:", v.get("summary_preview", "")[:350])


if __name__ == "__main__":
    main()
