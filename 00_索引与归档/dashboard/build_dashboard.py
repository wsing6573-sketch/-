#!/usr/bin/env python3
"""
build_dashboard.py — 全库个股横比总表 & 作战看板编译引擎 (v2.1)

单一事实源 canonical_registry.yaml + 可选 market_snapshot.json，一键同步生成：
1. /Users/xing/Projects/行业与个股研究/全库个股横比总表.md（极简横向对比总表 + Top 5 速览榜）
2. /Users/xing/Projects/行业与个股研究/00_索引与归档/全库个股横比总表.csv（UTF-8-SIG，Excel/Numbers 直开）
3. /Users/xing/Projects/行业与个股研究/00_索引与归档/dashboard/generated/portfolio_snapshot.json
4. /Users/xing/Projects/行业与个股研究/00_索引与归档/dashboard/index.html（离线双击秒开）
"""

import argparse
import csv
import datetime as dt
import json
import os
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import yaml

DASHBOARD_DIR = Path(__file__).resolve().parent
ARCHIVE_DIR = DASHBOARD_DIR.parent
WORKSPACE_ROOT = ARCHIVE_DIR.parent
REGISTRY_PATH = DASHBOARD_DIR / "canonical_registry.yaml"
MARKET_SNAPSHOT_PATH = DASHBOARD_DIR / "market_snapshot.json"
TEMPLATE_PATH = DASHBOARD_DIR / "template.html"
GENERATED_DIR = DASHBOARD_DIR / "generated"
SNAPSHOT_OUT_PATH = GENERATED_DIR / "portfolio_snapshot.json"
INDEX_OUT_PATH = DASHBOARD_DIR / "index.html"
MASTER_MD_PATH = WORKSPACE_ROOT / "全库个股横比总表.md"
MASTER_CSV_PATH = ARCHIVE_DIR / "全库个股横比总表.csv"


def normalize_code(code: str) -> str:
    base = code.split(".")[0].strip()
    stripped = base.lstrip("0")
    return stripped if stripped else base


def scan_all_filings(workspace: Path) -> List[Dict[str, str]]:
    pdfs: List[Dict[str, str]] = []
    for root, dirs, files in os.walk(workspace):
        dirs[:] = [d for d in dirs if not d.startswith(".") and d != "00_索引与归档"]
        for fn in files:
            if not fn.lower().endswith(".pdf"):
                continue
            full = Path(root) / fn
            pdfs.append({"name": fn, "rel_path": str(full.relative_to(workspace)), "abs_path": str(full)})
    return pdfs


def match_stock_filings(listings: List[Dict[str, Any]], stock_name: str, all_pdfs: List[Dict[str, str]]) -> Dict[str, Any]:
    norm_codes = {normalize_code(l["code"]) for l in listings if l.get("code")}
    raw_bases = {l["code"].split(".")[0] for l in listings if l.get("code")}

    def belongs_to_stock(fn: str) -> bool:
        if stock_name and stock_name in fn:
            return True
        for b in raw_bases:
            if b in fn:
                return True
        for nc in norm_codes:
            if re.search(rf"(?<!\d)0*{re.escape(nc)}(?!\d)", fn):
                return True
        return False

    matched = [p for p in all_pdfs if belongs_to_stock(p["name"])]

    def find_period(patterns: List[str]) -> Optional[Dict[str, str]]:
        for p in matched:
            if any(re.search(pat, p["name"]) for pat in patterns):
                return {"file": p["name"], "rel_path": p["rel_path"]}
        return None

    periods = {
        "fy2025": find_period([r"2025年?年度[报報]告", r"二零二五年.*年[报報]", r"2025.*Annual"]),
        "h1_2026": find_period([r"2026年?半年度[报報]告", r"2026.*中期[报報]告", r"二零二六年.*中期[报報]告"]),
        "q3_2026": find_period([r"2026年?第?三季度[报報]告", r"2026.*三季[报報]"]),
    }
    return {
        "periods": periods,
        "present_count": sum(1 for v in periods.values() if v is not None),
        "total_expected": 3,
        "all_matched_count": len(matched),
    }


def compute_dynamic_irr(current_price: Optional[float], target_price: Optional[float], price_date_str: str, target_date_str: str) -> Tuple[Optional[float], Optional[float]]:
    if not current_price or not target_price or current_price <= 0 or target_price <= 0:
        return None, None
    try:
        d0 = dt.date.fromisoformat(price_date_str[:10])
        d1 = dt.date.fromisoformat(target_date_str[:10])
        years = max((d1 - d0).days / 365.25, 0.25)
    except Exception:
        years = 5.0
    upside_pct = round((target_price / current_price - 1.0) * 100.0, 1)
    irr_pct = round(((target_price / current_price) ** (1.0 / years) - 1.0) * 100.0, 2)
    return irr_pct, upside_pct


def classify_composite_light(stock: Dict[str, Any], ma20_dev_pct: Optional[float], buy_gap_pct: Optional[float]) -> Dict[str, str]:
    if stock.get("is_t4_blacklist"):
        return {
            "code": "BLACK",
            "label": "T4 排雷禁买",
            "reason": "触发财务/现金流/低毛利排雷红线，零配置隔离",
        }

    va = stock.get("valuation_anchor", {})
    gate = stock.get("gate", {})
    val_met = bool(va.get("valuation_met"))
    macro_open = bool(gate.get("macro_gate_open", True))

    trend_sweet = ma20_dev_pct is not None and (-1.5 <= ma20_dev_pct <= 12.0)
    trend_broken = ma20_dev_pct is not None and ma20_dev_pct < -1.5
    trend_overheated = ma20_dev_pct is not None and ma20_dev_pct > 15.0

    if trend_overheated:
        return {
            "code": "RED",
            "label": "偏贵/过热禁追",
            "reason": f"偏离 MA20 达 +{ma20_dev_pct:.1f}%（超 +15% 禁追红线）",
        }

    if val_met:
        if trend_sweet and macro_open:
            return {
                "code": "GREEN",
                "label": "可建仓",
                "reason": "估值达标 + 站稳 MA20 甜蜜带 + 宏观门禁放行",
            }
        wait_reasons = []
        if trend_broken:
            wait_reasons.append(f"破 MA20（{ma20_dev_pct:.1f}%）")
        elif ma20_dev_pct is None:
            wait_reasons.append("待补 MA20 右侧确认")
        if not macro_open:
            wait_reasons.append("宏观/事件闸门未放行")
        return {
            "code": "AMBER",
            "label": "估值便宜·等趋势/事件",
            "reason": "估值已具安全垫，但" + ("且".join(wait_reasons) if wait_reasons else "待右侧确认"),
        }

    if buy_gap_pct is not None and buy_gap_pct > 25.0:
        return {
            "code": "RED",
            "label": "偏贵透支",
            "reason": f"现价高出主建仓锚 +{buy_gap_pct:.1f}%，等待估值消化",
        }
    if buy_gap_pct is not None and buy_gap_pct <= 10.0:
        return {
            "code": "AMBER",
            "label": "接近建仓位",
            "reason": f"距主建仓锚仅 +{buy_gap_pct:.1f}%，密切盯盘",
        }
    return {
        "code": "SLATE",
        "label": "观察等待",
        "reason": "基本面优质但尚未到左侧击球区或右侧放量确认位",
    }


def detect_unregistered_reports(workspace: Path, registered_paths: set) -> List[str]:
    unregistered = []
    for root, dirs, files in os.walk(workspace):
        dirs[:] = [d for d in dirs if not d.startswith(".") and d != "00_索引与归档"]
        if Path(root).name != "final":
            continue
        for fn in sorted(files):
            if not fn.endswith(".md"):
                continue
            rel = str((Path(root) / fn).relative_to(workspace))
            if rel not in registered_paths:
                unregistered.append(rel)
    return unregistered


def fmt_num(v: Optional[float], prefix: str = "", suffix: str = "", signed: bool = False, digits: int = 1) -> str:
    if v is None:
        return "UNVERIFIABLE"
    sign = "+" if (signed and v > 0) else ""
    return f"{prefix}{sign}{v:.{digits}f}{suffix}"


def light_emoji(code: str) -> str:
    return {"GREEN": "🟢", "AMBER": "🟡", "SLATE": "⚪", "RED": "🔴", "BLACK": "⛔"}.get(code, "⚪")


def compute_bubble_leaderboard(stocks: List[Dict[str, Any]], sectors: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    动态活水池「攻守双引擎」冒泡评分引擎（0–100 分，防守 55 + 前瞻进攻 45）：
    - 防守底盘 (55)：赔率与折价 20 + 向下安全垫与盈亏比 15 + 验真硬度(PDF 3/3 门禁) 20
    - 前瞻进攻 (45)：领先指标二阶导 15 + 催化清晰度与时间窗 15 + 预期差(Variant View) 10 + 组合稀缺性 5
    - MA20 趋势从总分中解绑，作为独立“时机闸门”展示（区分好标的 vs 好买点）
    - 防纸老虎门禁：未过 PDF 3/3 的标的不得直接冒泡挤走 L3 已穿透持仓，先入“待验真挑战席”
    - 换仓滞回阈值：挑战者总分领先末位核心席位 >= 6.0 分才触发正式替换建议
    """
    def _clamp(v: float, lo: float = 0.0, hi: float = 100.0) -> float:
        return max(lo, min(hi, v))

    sec_name_map = {s["id"]: s["name"] for s in sectors}
    CORE_8_IDS = {"zijin", "gfsec", "picc_pc", "siwei", "yunlv", "jchx", "weichai", "actions"}
    LOW_CORR_SECTORS = {"pharma", "machinery", "semi_equip", "aiot", "analog"}
    HURDLE_PTS = 6.0
    today = dt.date.today()

    flh_upcoming: List[Dict[str, Any]] = []
    brier_items: List[float] = []

    for s in stocks:
        c = s["computed"]
        if s.get("is_t4_blacklist"):
            c["bubble"] = {
                "total_score": 0.0,
                "defense_score": 0.0,
                "forward_score": 0.0,
                "odds_score": 0.0,
                "floor_score": 0.0,
                "audit_score": 0.0,
                "leading_score": 0.0,
                "catalyst_score": 0.0,
                "variant_score": 0.0,
                "diversify_score": 0.0,
                "has_forward_card": False,
                "timing_gate": "T4 禁买",
                "pdf_gate_pass": False,
                "bubble_rank": 999,
                "bubble_tier": "T4_ISOLATED",
            }
            continue

        # === 防守底盘 (55 分) ===
        # 1. 赔率与折价 (0-20)
        gap = c.get("buy_gap_pct")
        if gap is None:
            odds = 4.5
        elif gap <= -5.0:
            odds = 20.0
        elif gap <= 0.0:
            odds = 17.0 + (-gap / 5.0) * 3.0
        elif gap <= 10.0:
            odds = 12.5 + ((10.0 - gap) / 10.0) * 4.5
        elif gap <= 25.0:
            odds = 7.0 + ((25.0 - gap) / 15.0) * 5.5
        elif gap <= 50.0:
            odds = 2.0 + ((50.0 - gap) / 25.0) * 5.0
        else:
            odds = _clamp(2.0 - (gap - 50.0) / 25.0 * 2.0, 0.0, 2.0)

        # 2. 向下安全垫与盈亏比 (0-15)
        dd = c.get("downside_to_floor_pct")
        if dd is None:
            dd_pts = 2.0
        else:
            dd_abs = abs(dd)
            if dd_abs <= 5.0:
                dd_pts = 7.5
            elif dd_abs >= 45.0:
                dd_pts = 0.0
            else:
                dd_pts = (45.0 - dd_abs) / 40.0 * 7.5

        rr = c.get("reward_risk_ratio")
        if rr is None:
            rr_pts = 2.0
        elif rr >= 10.0:
            rr_pts = 7.5
        elif rr <= 0.5:
            rr_pts = 0.0
        else:
            rr_pts = _clamp(rr / 10.0 * 7.5, 0.0, 7.5)
        floor_sc = round(dd_pts + rr_pts, 1)

        # 3. 验真硬度 (0-20)
        pdf_cnt = (c.get("filings") or {}).get("present_count", 0)
        ver_str = str(s.get("research_version") or "").lower()
        is_v2 = ("v2" in ver_str) or ("v3" in ver_str)
        if pdf_cnt >= 3 and is_v2:
            audit_sc = 20.0
        elif pdf_cnt >= 3:
            audit_sc = 18.0
        elif pdf_cnt == 2:
            audit_sc = 14.0
        elif pdf_cnt == 1:
            audit_sc = 8.0
        elif is_v2:
            audit_sc = 6.0
        else:
            audit_sc = 2.0
        pdf_gate_pass = pdf_cnt >= 3

        defense_sc = round(odds + floor_sc + audit_sc, 1)

        # === 前瞻进攻 (45 分) ===
        fe = s.get("forward_edge") or {}
        has_fe = bool(fe)
        if has_fe:
            leading_sc = float(_clamp(float(fe.get("leading_indicator_score", 6.0)), 0.0, 15.0))
            catalyst_sc = float(_clamp(float(fe.get("catalyst_score", 6.0)), 0.0, 15.0))
            variant_sc = float(_clamp(float(fe.get("variant_view_score", 4.0)), 0.0, 10.0))
            for bet in fe.get("flh_bets") or []:
                outcome = bet.get("outcome")
                prob = float(bet.get("prob_pct", 50)) / 100.0
                if outcome in (0, 1):
                    brier_items.append((prob - float(outcome)) ** 2)
                else:
                    due_str = str(bet.get("due_date") or "")
                    days_left = None
                    try:
                        days_left = (dt.date.fromisoformat(due_str) - today).days
                    except Exception:
                        pass
                    flh_upcoming.append({
                        "name": s["name"],
                        "code": c["primary_code"],
                        "due_date": due_str,
                        "days_left": days_left,
                        "statement": bet.get("statement", ""),
                        "prob_pct": bet.get("prob_pct", 50),
                    })
        else:
            # 未填前瞻卡的标的给保守中性基准（不编造），激励逐只补齐
            leading_sc, catalyst_sc, variant_sc = 6.0, 6.0, 4.0

        sec_id = s.get("sector_id", "")
        if sec_id in LOW_CORR_SECTORS:
            div_sc = 5.0
        elif sec_id == "nonbank":
            div_sc = 3.0
        else:
            div_sc = 2.5

        forward_sc = round(leading_sc + catalyst_sc + variant_sc + div_sc, 1)

        # 独立时机闸门（不计入总分，解耦“好标的”与“好买点”）
        ma_dev = c.get("ma20_dev_pct")
        if ma_dev is None:
            timing_gate = "待补MA20"
        elif ma_dev >= 0.0:
            timing_gate = f"站上MA20 ({ma_dev:+.1f}%)"
        elif ma_dev >= -5.0:
            timing_gate = f"贴近MA20 ({ma_dev:+.1f}%)"
        else:
            timing_gate = f"破MA20 ({ma_dev:+.1f}%)"

        total = round(defense_sc + forward_sc, 1)
        tier = "VERIFIED_POOL" if pdf_gate_pass else "CHALLENGER_NEED_PDF"
        c["bubble"] = {
            "total_score": total,
            "defense_score": defense_sc,
            "forward_score": forward_sc,
            "odds_score": round(odds, 1),
            "floor_score": floor_sc,
            "audit_score": audit_sc,
            "leading_score": round(leading_sc, 1),
            "catalyst_score": round(catalyst_sc, 1),
            "variant_score": round(variant_sc, 1),
            "diversify_score": div_sc,
            "has_forward_card": has_fe,
            "forward_audit_status": fe.get("audit_status", "DRAFT") if has_fe else "MISSING",
            "timing_gate": timing_gate,
            "pdf_gate_pass": pdf_gate_pass,
            "bubble_rank": 0,
            "bubble_tier": tier,
        }

    ranked = sorted(
        [s for s in stocks if not s.get("is_t4_blacklist")],
        key=lambda x: (-x["computed"]["bubble"]["total_score"], x["computed"]["buy_gap_pct"] if x["computed"]["buy_gap_pct"] is not None else 999.0),
    )
    for idx, s in enumerate(ranked, 1):
        s["computed"]["bubble"]["bubble_rank"] = idx

    verified_top = [s for s in ranked if s["computed"]["bubble"]["pdf_gate_pass"]][:10]
    pending_pdf_top = [s for s in ranked if not s["computed"]["bubble"]["pdf_gate_pass"]][:6]

    core_verified = sorted(
        [s for s in ranked if s["id"] in CORE_8_IDS and s["computed"]["bubble"]["pdf_gate_pass"]],
        key=lambda x: x["computed"]["bubble"]["total_score"],
    )
    swap_signals = []
    if core_verified:
        weakest = core_verified[0]
        weakest_sc = weakest["computed"]["bubble"]["total_score"]
        for cand in verified_top:
            if cand["id"] not in CORE_8_IDS:
                delta = round(cand["computed"]["bubble"]["total_score"] - weakest_sc, 1)
                if delta >= HURDLE_PTS:
                    swap_signals.append({
                        "in_name": cand["name"],
                        "in_code": cand["computed"]["primary_code"],
                        "in_score": cand["computed"]["bubble"]["total_score"],
                        "out_name": weakest["name"],
                        "out_code": weakest["computed"]["primary_code"],
                        "out_score": weakest_sc,
                        "delta": delta,
                    })

    flh_upcoming.sort(key=lambda x: (x["days_left"] if x["days_left"] is not None else 9999, x["due_date"]))
    brier_score = round(sum(brier_items) / len(brier_items), 4) if brier_items else None

    def _pack(s: Dict[str, Any]) -> Dict[str, Any]:
        b = s["computed"]["bubble"]
        return {
            "rank": b["bubble_rank"],
            "id": s["id"],
            "name": s["name"],
            "code": s["computed"]["primary_code"],
            "sector": sec_name_map.get(s["sector_id"], s["sector_id"]),
            "in_core_8": s["id"] in CORE_8_IDS,
            "pdf_count": (s["computed"].get("filings") or {}).get("present_count", 0),
            "version": s.get("research_version", ""),
            "total_score": b["total_score"],
            "defense_score": b["defense_score"],
            "forward_score": b["forward_score"],
            "odds_score": b["odds_score"],
            "floor_score": b["floor_score"],
            "audit_score": b["audit_score"],
            "leading_score": b["leading_score"],
            "catalyst_score": b["catalyst_score"],
            "variant_score": b["variant_score"],
            "diversify_score": b["diversify_score"],
            "has_forward_card": b["has_forward_card"],
            "forward_audit_status": b.get("forward_audit_status", "MISSING"),
            "timing_gate": b["timing_gate"],
            "buy_gap_pct": s["computed"]["buy_gap_pct"],
            "light": s["computed"]["light"]["code"],
        }

    return {
        "mode": "defense_55_forward_45",
        "hurdle_pts": HURDLE_PTS,
        "forward_cards_filled": sum(1 for s in stocks if not s.get("is_t4_blacklist") and s["computed"]["bubble"]["has_forward_card"]),
        "brier_score": brier_score,
        "brier_settled_count": len(brier_items),
        "flh_upcoming": flh_upcoming,
        "verified_top10": [_pack(s) for s in verified_top],
        "challengers_need_pdf": [_pack(s) for s in pending_pdf_top],
        "swap_signals": swap_signals,
    }


def write_master_comparison_outputs(snapshot: Dict[str, Any]) -> None:
    """Generate root 全库个股横比总表.md and 00_索引与归档/全库个股横比总表.csv from the exact same snapshot."""
    stocks = snapshot["stocks"]
    sec_name_map = {s["id"]: s["name"] for s in snapshot["sectors"]}

    # Sort all non-T4 stocks by buy_gap_pct ascending (closest to buy price first); T4 at bottom
    def sort_key(s: Dict[str, Any]) -> Tuple[int, float, float]:
        if s.get("is_t4_blacklist"):
            return (2, 9999.0, 9999.0)
        gap = s["computed"]["buy_gap_pct"]
        if gap is None:
            return (1, 9999.0, s["computed"]["downside_to_floor_pct"] or -999.0)
        return (0, gap, -(s["computed"]["reward_risk_ratio"] or -999.0))

    sorted_stocks = sorted(stocks, key=sort_key)

    # Top 6 quick leaderboards (excluding T4)
    active = [s for s in stocks if not s.get("is_t4_blacklist")]
    top_buy = sorted([s for s in active if s["computed"]["buy_gap_pct"] is not None], key=lambda x: x["computed"]["buy_gap_pct"])[:6]
    top_floor = sorted([s for s in active if s["computed"]["downside_to_floor_pct"] is not None], key=lambda x: abs(x["computed"]["downside_to_floor_pct"]))[:6]
    top_rr = sorted([s for s in active if s["computed"]["reward_risk_ratio"] is not None], key=lambda x: x["computed"]["reward_risk_ratio"], reverse=True)[:6]

    span = snapshot.get("stats", {}).get("price_date_span", "—")
    lag_cnt = snapshot.get("stats", {}).get("price_lag_count", 0)
    lag_note = f"（其中 **`{lag_cnt}` 家** 价格基准日滞后最新交易日 >3 天，已标 `⏳`）" if lag_cnt else "（全部对齐）"

    lines: List[str] = []
    lines.append("# 全库个股「离底部 · 建仓价 · 空间」横向对比总表")
    lines.append("")
    lines.append(f"> **自动编译时间**：`{snapshot['built_at']}` ｜ **覆盖标的**：`{len(stocks)} 家`（含 `{snapshot['stats']['t4_count']} 家` T4 排雷隔离样本）")
    lines.append(f"> **价格基准日跨度**：`{span}` {lag_note}")
    lines.append("> **同源入口**：[网页版作战看板 index.html](00_索引与归档/dashboard/index.html) ｜ [Excel/Numbers 版 CSV](00_索引与归档/全库个股横比总表.csv) ｜ [全库总索引 README.md](README.md)")
    lines.append("> **口径说明**：① **离底部** = `(底部锚 / 现价 - 1)`，负数越小说明安全垫越厚；② **距建仓价** = `(现价 / 主建仓价 - 1)`，`≤ 0%` 表示已落入或低于建仓价；③ **未来空间** = `(中性目标价 / 现价 - 1)`，旁注期限（`2031E` 5年终局 / `12M` 1年目标 / `2027E`）；④ **盈亏比** = `未来空间 ÷ |离底部|`；缺失项标 `UNVERIFIABLE`。")
    lines.append("")

    # Pinned Core 8 Section
    core8 = sorted(
        [s for s in stocks if s.get("core_8")],
        key=lambda x: (0 if "第一梯队" in x.get("core_tier", "") else 1, x["computed"]["buy_gap_pct"] if x["computed"]["buy_gap_pct"] is not None else 999),
    )
    if core8:
        total_budget = sum(int(x.get("core_budget_pct") or 0) for x in core8)
        res_budget = sum(int(x.get("core_budget_pct") or 0) for x in core8 if x.get("sector_id") == "resources")
        lines.append(f"## 零、⭐ 核心 8 席实战作战区（置顶必盯 · 目标总仓 `{total_budget}%` / 现金缓冲 `{100 - total_budget}%` / 资源合计 `{res_budget}% ≤ 33.3%`）")
        lines.append("")
        lines.append("| 梯队 | 标的（点进研报） | 目标仓位 | 现价（基准） | 距建仓价 | 离底部 | 未来空间 / 隐含年化 | PDF | 状态 |")
        lines.append("| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |")
        for s in core8:
            c = s["computed"]
            sym = c["currency_symbol"]
            rep_rel = s.get("canonical_report", "").replace(" ", "%20")
            lag_flag = " ⏳" if c.get("price_date_lag_days", 0) > 3 else ""
            px_str = f"`{fmt_num(c['current_price'], sym, digits=2)}` ({c['price_date'][5:]}{lag_flag})"
            pdf_str = f"`{c['filings']['present_count']}/3`" + (" ✓" if c["filings"]["present_count"] == 3 else "")
            lines.append(
                f"| {s.get('core_tier', '')} | ⭐ [{s['name']}]({rep_rel}) `{c['primary_code']}` | **`{s.get('core_budget_pct', 0)}%`** | "
                f"{px_str} | **`{fmt_num(c['buy_gap_pct'], suffix='%', signed=True)}`** | "
                f"`{fmt_num(c['downside_to_floor_pct'], suffix='%', signed=True)}` | "
                f"{fmt_num(c['base_upside_pct'], suffix='%', signed=True)}（{c['upside_brief']}） | {pdf_str} | "
                f"{light_emoji(c['light']['code'])} {c['light']['label']} |"
            )
        lines.append("")

    # Dynamic Bubble Leaderboard (活水池攻守双引擎冒泡榜)
    bubble = snapshot.get("bubble_leaderboard")
    if bubble:
        brier_txt = f"`{bubble['brier_score']:.4f}`（已结算 {bubble['brier_settled_count']} 条）" if bubble.get("brier_score") is not None else "待到期结算（试点 10 家已挂钩 FLH）"
        lines.append(f"## 零之二、活水池「攻守双引擎」冒泡排行榜（防守 55 + 前瞻 45｜`PDF 3/3` 门禁｜阈值 `≥ {bubble['hurdle_pts']} 分`）")
        lines.append("")
        lines.append(f"> **前瞻卡覆盖**：`{bubble.get('forward_cards_filled', 0)}` 家已填（其余给保守中性 `16/40` 待补卡） ｜ **Brier 校准分**：{brier_txt}")
        if bubble.get("swap_signals"):
            for sw in bubble["swap_signals"]:
                lines.append(
                    f"> **🔥 触发冒泡替换建议**：`{sw['in_name']}` (`{sw['in_code']}`，**{sw['in_score']} 分**) "
                    f"领先核心末位 `{sw['out_name']}` (`{sw['out_code']}`，{sw['out_score']} 分) **`+{sw['delta']} 分`**"
                )
        else:
            lines.append(f"> 当前无非核心 `PDF 3/3` 标的领先核心末位达到 `+{bubble['hurdle_pts']} 分` 替换阈值。")
        lines.append("")
        lines.append("### 1. 已穿透活水池 `Top 10`（`PDF 3/3` 正式在桌席位）")
        lines.append("| 席位 | 标的 | **总分** | 防守(55) | 前瞻(45) | 领先/催化/预期差 | 前瞻卡 | 时机闸门（独立） | 核心8席 |")
        lines.append("| :---: | :--- | :---: | :---: | :---: | :---: | :---: | :--- | :---: |")
        for i, row in enumerate(bubble.get("verified_top10", []), 1):
            c8 = "⭐" if row["in_core_8"] else "新挑战"
            st_fe = row.get("forward_audit_status", "MISSING")
            fc = "✓硬审计" if st_fe == "VERIFIED" else ("初稿" if st_fe == "DRAFT" else "待补")
            lines.append(
                f"| {i} | **{row['name']}** (`{row['code']}`) | **`{row['total_score']:.1f}`** | "
                f"{row['defense_score']:.1f} | {row['forward_score']:.1f} | "
                f"`{row['leading_score']:.1f}/{row['catalyst_score']:.1f}/{row['variant_score']:.1f}` | {fc} | "
                f"{row.get('timing_gate', '—')} | {c8} |"
            )
        lines.append("")
        lines.append("### 2. 待验真挑战席（高分但缺 `PDF 3/3`，补齐后方可正式冒泡上桌）")
        lines.append("| 全库排名 | 标的 | **总分** | 防守(55) | 前瞻(45) | PDF | 距建仓价 | 时机闸门 |")
        lines.append("| :---: | :--- | :---: | :---: | :---: | :---: | :---: | :--- |")
        for row in bubble.get("challengers_need_pdf", []):
            lines.append(
                f"| #{row['rank']} | **{row['name']}** (`{row['code']}`) | **`{row['total_score']:.1f}`** | "
                f"{row['defense_score']:.1f} | {row['forward_score']:.1f} | `{row['pdf_count']}/3` | "
                f"`{fmt_num(row['buy_gap_pct'], suffix='%', signed=True)}` | {row.get('timing_gate', '—')} |"
            )
        lines.append("")
        flh_list = bubble.get("flh_upcoming", [])
        if flh_list:
            lines.append("### 3. 未来前瞻假设（FLH）到期复盘清单（Brier 校准闭环）")
            lines.append("| 到期日 | 剩余天数 | 标的 | 可证伪前瞻假设 | 事前概率 |")
            lines.append("| :---: | :---: | :--- | :--- | :---: |")
            for b in flh_list[:14]:
                dl = f"{b['days_left']}天" if b.get("days_left") is not None else "—"
                lines.append(f"| `{b['due_date']}` | {dl} | **{b['name']}** (`{b['code']}`) | {b['statement']} | `{b['prob_pct']}%` |")
            lines.append("")

    # Quick Top 6 Leaderboards
    lines.append("## 一、30 秒速览榜（跨行业直比）")
    lines.append("")
    lines.append("### 1. 离建仓价最近（最先关注动手）")
    lines.append("| 排名 | 标的 | 板块 | 现价 | 主建仓价 | **距建仓价** | 离底部 | 未来空间 | 状态 |")
    lines.append("| :---: | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :--- |")
    for idx, s in enumerate(top_buy, 1):
        c = s["computed"]
        va = s["valuation_anchor"]
        sym = c["currency_symbol"]
        lines.append(
            f"| {idx} | **{s['name']}** (`{c['primary_code']}`) | {sec_name_map.get(s['sector_id'], '')} | "
            f"`{fmt_num(c['current_price'], sym, digits=2)}` | `{fmt_num(va.get('buy_price_primary'), sym, digits=2)}` | "
            f"**`{fmt_num(c['buy_gap_pct'], suffix='%', signed=True)}`** | `{fmt_num(c['downside_to_floor_pct'], suffix='%', signed=True)}` | "
            f"`{fmt_num(c['base_upside_pct'], suffix='%', signed=True)}` | {light_emoji(c['light']['code'])} {c['light']['label']} |"
        )
    lines.append("")

    lines.append("### 2. 离底部最近（向下安全垫最厚）")
    lines.append("| 排名 | 标的 | 板块 | 现价 | 底部锚（口径） | **离底部** | 距建仓价 | 未来空间 | 盈亏比 |")
    lines.append("| :---: | :--- | :--- | :---: | :--- | :---: | :---: | :---: | :---: |")
    for idx, s in enumerate(top_floor, 1):
        c = s["computed"]
        va = s["valuation_anchor"]
        sym = c["currency_symbol"]
        rr = f"`{c['reward_risk_ratio']:.2f}x`" if c["reward_risk_ratio"] is not None else "—"
        lines.append(
            f"| {idx} | **{s['name']}** (`{c['primary_code']}`) | {sec_name_map.get(s['sector_id'], '')} | "
            f"`{fmt_num(c['current_price'], sym, digits=2)}` | `{fmt_num(va.get('floor_price'), sym, digits=2)}` ({va.get('floor_note', '')}) | "
            f"**`{fmt_num(c['downside_to_floor_pct'], suffix='%', signed=True)}`** | `{fmt_num(c['buy_gap_pct'], suffix='%', signed=True)}` | "
            f"`{fmt_num(c['base_upside_pct'], suffix='%', signed=True)}` | {rr} |"
        )
    lines.append("")

    lines.append("### 3. 盈亏比最高（向上空间 ÷ 向下距底）")
    lines.append("| 排名 | 标的 | 板块 | 离底部 | 未来空间（期限） | **盈亏比** | 隐含年化 / 赔率 | 距建仓价 | 状态 |")
    lines.append("| :---: | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :--- |")
    for idx, s in enumerate(top_rr, 1):
        c = s["computed"]
        va = s["valuation_anchor"]
        hz = va.get("target_horizon", "")
        lines.append(
            f"| {idx} | **{s['name']}** (`{c['primary_code']}`) | {sec_name_map.get(s['sector_id'], '')} | "
            f"`{fmt_num(c['downside_to_floor_pct'], suffix='%', signed=True)}` | `{fmt_num(c['base_upside_pct'], suffix='%', signed=True)}` ({hz}) | "
            f"**`{c['reward_risk_ratio']:.2f}x`** | {c['upside_brief']} | `{fmt_num(c['buy_gap_pct'], suffix='%', signed=True)}` | "
            f"{light_emoji(c['light']['code'])} {c['light']['label']} |"
        )
    lines.append("")

    # Full Master Table (Sorted by closest to buy price across all sectors)
    lines.append(f"## 二、全库 {len(stocks)} 家横向对比总表（默认按「距建仓价最近」全市场通排）")
    lines.append("")
    lines.append("| 标的（点进研报） | 板块 | 现价（基准） | 底部锚（口径） | **离底部** | 主建仓价 | **距建仓价** | 目标价（期限） | **未来空间** | 隐含年化 / 赔率 | 状态 |")
    lines.append("| :--- | :--- | :---: | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |")
    for s in sorted_stocks:
        c = s["computed"]
        va = s["valuation_anchor"]
        sym = c["currency_symbol"]
        rep_rel = s.get("canonical_report", "").replace(" ", "%20")
        lag_flag = " ⏳" if c.get("price_date_lag_days", 0) > 3 and not s.get("is_t4_blacklist") else ""
        px_str = f"`{fmt_num(c['current_price'], sym, digits=2)}` ({c['price_date'][5:]}{lag_flag})" if c["current_price"] is not None else "`UNVERIFIABLE`"
        fl_str = f"`{fmt_num(va.get('floor_price'), sym, digits=2)}` ({va.get('floor_note', '')})" if va.get("floor_price") is not None else f"`{va.get('floor_note', 'UNVERIFIABLE')}`"
        down_str = f"**`{fmt_num(c['downside_to_floor_pct'], suffix='%', signed=True)}`**" if c["downside_to_floor_pct"] is not None else "—"
        buy_str = f"`{fmt_num(va.get('buy_price_primary'), sym, digits=2)}`" if va.get("buy_price_primary") is not None else "—"
        gap_str = f"**`{fmt_num(c['buy_gap_pct'], suffix='%', signed=True)}`**" if c["buy_gap_pct"] is not None else "—"
        base_tp = c.get("base_target_price")
        hz = va.get("target_horizon", "")
        tp_str = f"`{fmt_num(base_tp, sym, digits=2)}` ({hz})" if base_tp is not None else "—"
        up_str = f"**`{fmt_num(c['base_upside_pct'], suffix='%', signed=True)}`**" if c["base_upside_pct"] is not None else "—"
        lines.append(
            f"| [{s['name']}]({rep_rel}) `{c['primary_code']}` | {sec_name_map.get(s['sector_id'], '')} | "
            f"{px_str} | {fl_str} | {down_str} | {buy_str} | {gap_str} | {tp_str} | {up_str} | "
            f"{c['upside_brief']} | {light_emoji(c['light']['code'])} {c['light']['label']} |"
        )
    lines.append("")

    # Sector Grouping Quick Index
    lines.append("## 三、按板块速查小计")
    lines.append("")
    lines.append("| 板块 | 覆盖数 | 可建仓 🟢 | 估值便宜/接近 🟡 | 观察/偏贵 ⚪🔴 | 排雷 ⛔ | 核心一句话 |")
    lines.append("| :--- | :---: | :---: | :---: | :---: | :---: | :--- |")
    for sec in snapshot["sectors"]:
        sec_stocks = [x for x in stocks if x["sector_id"] == sec["id"]]
        g_cnt = sum(1 for x in sec_stocks if x["computed"]["light"]["code"] == "GREEN")
        a_cnt = sum(1 for x in sec_stocks if x["computed"]["light"]["code"] == "AMBER")
        t4_cnt = sum(1 for x in sec_stocks if x["computed"]["light"]["code"] == "BLACK")
        other_cnt = len(sec_stocks) - g_cnt - a_cnt - t4_cnt
        lines.append(f"| **{sec['name']}** | {len(sec_stocks)} | {g_cnt} | {a_cnt} | {other_cnt} | {t4_cnt} | {sec['summary']} |")
    lines.append("")

    MASTER_MD_PATH.write_text("\n".join(lines), encoding="utf-8")

    # Write UTF-8-SIG CSV for Excel / Numbers
    with open(MASTER_CSV_PATH, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow([
            "核心8席", "目标仓位%", "标的", "代码", "板块", "细分赛道", "币种", "现价", "基准日", "MA20", "MA20偏离%",
            "底部锚价", "底部锚口径", "离底部%", "主建仓价", "距建仓价%", "中性目标价", "目标期限",
            "未来空间%", "盈亏比", "隐含年化/赔率摘要", "复合灯号", "状态说明", "角色定位", "研究版本", "本地PDF完备"
        ])
        for s in sorted_stocks:
            c = s["computed"]
            va = s["valuation_anchor"]
            w.writerow([
                "是" if s.get("core_8") else "", s.get("core_budget_pct") or "",
                s["name"], c["primary_code"], sec_name_map.get(s["sector_id"], ""), s["sub_sector"],
                c["currency"], c["current_price"], c["price_date"], c["ma20"], c["ma20_dev_pct"],
                va.get("floor_price"), va.get("floor_note", ""), c["downside_to_floor_pct"],
                va.get("buy_price_primary"), c["buy_gap_pct"], c.get("base_target_price"),
                va.get("target_horizon", ""), c["base_upside_pct"], c["reward_risk_ratio"],
                c["upside_brief"], c["light"]["label"], c["light"]["reason"], s["portfolio_role"],
                s["research_version"], f"{c['filings']['present_count']}/3"
            ])


def build(check_only: bool = False) -> int:
    if not REGISTRY_PATH.exists():
        print(f"ERROR: Missing registry {REGISTRY_PATH}", file=sys.stderr)
        return 1

    registry = yaml.safe_load(REGISTRY_PATH.read_text(encoding="utf-8"))
    market_override: Dict[str, Any] = {}
    if MARKET_SNAPSHOT_PATH.exists():
        try:
            market_override = json.loads(MARKET_SNAPSHOT_PATH.read_text(encoding="utf-8"))
        except Exception as e:
            print(f"WARNING: Failed to parse market_snapshot.json: {e}", file=sys.stderr)

    all_pdfs = scan_all_filings(WORKSPACE_ROOT)
    today = dt.date.today()
    alerts: List[Dict[str, str]] = []
    errors: List[str] = []
    registered_reports = set()
    seen_ids = set()

    macro_anchors = dict(registry.get("macro_anchors", {}))
    if market_override.get("macro_anchors"):
        macro_anchors.update(market_override["macro_anchors"])

    enriched_stocks: List[Dict[str, Any]] = []
    price_overrides = market_override.get("prices", {})

    for s in registry.get("stocks", []):
        stock = json.loads(json.dumps(s))
        if stock["id"] in seen_ids:
            errors.append(f"Duplicate stock id: {stock['id']}")
        seen_ids.add(stock["id"])

        rep_rel = stock.get("canonical_report", "")
        rep_abs = WORKSPACE_ROOT / rep_rel
        registered_reports.add(rep_rel)

        drift_warning = None
        if not rep_abs.exists():
            errors.append(f"[{stock['name']}] Canonical report missing: {rep_rel}")
        else:
            mtime_date = dt.date.fromtimestamp(rep_abs.stat().st_mtime)
            synced_str = stock.get("report_synced_date", "")
            if synced_str:
                try:
                    synced_date = dt.date.fromisoformat(synced_str[:10])
                    if mtime_date > synced_date:
                        drift_warning = f"主报告修改于 {mtime_date}，晚于卡片同步日 {synced_date}"
                        alerts.append({"type": "drift", "stock": stock["name"], "msg": drift_warning})
                except Exception:
                    pass
            stock["canonical_report_abs"] = str(rep_abs)
            stock["report_mtime"] = mtime_date.isoformat()

        if stock.get("model_json"):
            m_abs = WORKSPACE_ROOT / stock["model_json"]
            if not m_abs.exists():
                errors.append(f"[{stock['name']}] Model JSON missing: {stock['model_json']}")

        # Apply live price overrides ONLY if override date is strictly newer than registry date
        listings = stock.get("listings", [])
        for lst in listings:
            code = lst["code"]
            if code in price_overrides:
                ov = price_overrides[code]
                ov_date = ov.get("price_date") or ""
                cur_date = lst.get("price_date") or ""
                if ov_date and ov_date > cur_date:
                    if ov.get("price") is not None:
                        lst["price"] = ov["price"]
                    if ov.get("ma20") is not None:
                        lst["ma20"] = ov["ma20"]
                    lst["price_date"] = ov_date
                    if ov.get("price_source"):
                        lst["price_source"] = ov["price_source"]

        pref_mkt = stock.get("preferred_market", "A")
        primary_listing = next((l for l in listings if l.get("market") == pref_mkt), listings[0] if listings else {})
        cur_px = primary_listing.get("price")
        ma20 = primary_listing.get("ma20")
        px_date = primary_listing.get("price_date") or macro_anchors.get("as_of", today.isoformat())

        ma20_dev_pct = None
        if cur_px is not None and ma20 is not None and ma20 > 0:
            ma20_dev_pct = round((cur_px / ma20 - 1.0) * 100.0, 2)

        assumption_stale = False
        assump_date_str = stock.get("assumptions_as_of", "")
        if assump_date_str and px_date:
            try:
                gap_days = (dt.date.fromisoformat(px_date[:10]) - dt.date.fromisoformat(assump_date_str[:10])).days
                if gap_days > 14:
                    assumption_stale = True
                    alerts.append({"type": "stale_assumption", "stock": stock["name"], "msg": f"定价假设停留在 {assump_date_str}，落后现价 {gap_days} 天"})
            except Exception:
                pass

        va = stock.get("valuation_anchor", {})
        buy_primary = va.get("buy_price_primary")
        buy_gap_pct = None
        if cur_px is not None and buy_primary is not None and buy_primary > 0:
            buy_gap_pct = round((cur_px / buy_primary - 1.0) * 100.0, 1)

        # Floor downside %
        floor_px = va.get("floor_price")
        downside_to_floor_pct = None
        if cur_px is not None and floor_px is not None and cur_px > 0:
            downside_to_floor_pct = round((floor_px / cur_px - 1.0) * 100.0, 1)

        # Dynamic T+5 IRR & scenarios
        computed_scenarios = {}
        t5_date = va.get("t5_target_date", "2031-12-31")
        if va.get("scenarios"):
            for sc_key, sc_val in va["scenarios"].items():
                tp = sc_val.get("target_price")
                irr, up = compute_dynamic_irr(cur_px, tp, px_date, t5_date)
                computed_scenarios[sc_key] = {
                    "target_price": tp,
                    "label": sc_val.get("label", ""),
                    "irr_pct": irr,
                    "upside_pct": up,
                }

        base_sc = computed_scenarios.get("base", {})
        base_tp = base_sc.get("target_price")
        base_upside_pct = base_sc.get("upside_pct")

        # Reward / Risk Ratio = upside / |downside_to_floor|
        reward_risk_ratio = None
        if base_upside_pct is not None and downside_to_floor_pct is not None and downside_to_floor_pct < -0.5 and base_upside_pct > 0:
            reward_risk_ratio = round(base_upside_pct / abs(downside_to_floor_pct), 2)

        light = classify_composite_light(stock, ma20_dev_pct, buy_gap_pct)
        filings = match_stock_filings(listings, stock["name"], all_pdfs)

        paradigm = stock.get("paradigm")
        irr_ov = va.get("irr_override_pct")
        pw_irr = va.get("power_law_irr_pct")
        if stock.get("is_t4_blacklist"):
            upside_brief = "T4 排雷黑名单"
            upside_sub = "财务/现金流红线"
        elif pw_irr is not None:
            upside_brief = f"幂律 +{pw_irr:.1f}%/年"
            upside_sub = f"赔率比 {va.get('odds_ratio', '—')}x" if va.get("odds_ratio") else f"线性 {base_sc.get('irr_pct', '—')}%"
        elif irr_ov is not None:
            upside_brief = f"含息 +{irr_ov:.1f}%/年"
            upside_sub = f"空间 {fmt_num(base_upside_pct, suffix='%', signed=True)}"
        elif paradigm == "growth":
            if base_sc.get("irr_pct") is not None and va.get("target_horizon") in ("2031E", "2030E"):
                upside_brief = f"5年IRR {fmt_num(base_sc['irr_pct'], suffix='%', signed=True)}"
                upside_sub = f"空间 {fmt_num(base_upside_pct, suffix='%', signed=True)}"
            elif base_upside_pct is not None:
                upside_brief = f"空间 {fmt_num(base_upside_pct, suffix='%', signed=True)}"
                upside_sub = va.get("target_horizon", "")
            elif va.get("odds_ratio") is not None:
                upside_brief = f"赔率比 {va['odds_ratio']}x"
                upside_sub = "PE低分位+MA20右侧"
            else:
                upside_brief = "UNVERIFIABLE"
                upside_sub = "待补终局模型"
        elif paradigm == "cyclical":
            cm = va.get("cyclical_metrics", {})
            upside_brief = f"PB 5Y分位 {cm.get('pb_5y_pct', '—')}%"
            upside_sub = cm.get("implied_metal_price", "")
        elif paradigm == "nonbank":
            nm = va.get("nonbank_metrics", {})
            upside_brief = f"压测息 {nm.get('stress_div_yield_pct', '—')}%"
            upside_sub = nm.get("target_12m_anchor", "")
        else:
            upside_brief = "—"
            upside_sub = ""

        stock["computed"] = {
            "primary_code": primary_listing.get("code", ""),
            "primary_market": primary_listing.get("market", ""),
            "currency": primary_listing.get("currency", "CNY"),
            "currency_symbol": "HK$" if primary_listing.get("currency") == "HKD" else "¥",
            "current_price": cur_px,
            "ma20": ma20,
            "ma20_dev_pct": ma20_dev_pct,
            "price_date": px_date,
            "price_source": primary_listing.get("price_source", "研报基准"),
            "buy_gap_pct": buy_gap_pct,
            "downside_to_floor_pct": downside_to_floor_pct,
            "base_target_price": base_tp,
            "base_upside_pct": base_upside_pct,
            "reward_risk_ratio": reward_risk_ratio,
            "scenarios": computed_scenarios,
            "light": light,
            "upside_brief": upside_brief,
            "upside_sub": upside_sub,
            "drift_warning": drift_warning,
            "assumption_stale": assumption_stale,
            "filings": filings,
        }
        enriched_stocks.append(stock)

    # Detect cross-portfolio price date spread (anti date-tear)
    all_px_dates = []
    for x in enriched_stocks:
        if x.get("is_t4_blacklist") or x["computed"]["current_price"] is None:
            continue
        pd = x["computed"].get("price_date", "")
        if len(pd) >= 10:
            all_px_dates.append(pd[:10])
    latest_px_date = max(all_px_dates) if all_px_dates else today.isoformat()
    oldest_px_date = min(all_px_dates) if all_px_dates else latest_px_date
    price_date_span = f"{oldest_px_date} ~ {latest_px_date}" if oldest_px_date != latest_px_date else latest_px_date
    price_lag_count = 0
    for x in enriched_stocks:
        pd = x["computed"].get("price_date", "")
        lag_days = 0
        if len(pd) >= 10:
            try:
                lag_days = max(0, (dt.date.fromisoformat(latest_px_date) - dt.date.fromisoformat(pd[:10])).days)
            except Exception:
                lag_days = 0
        x["computed"]["price_date_lag_days"] = lag_days
        if lag_days > 3 and not x.get("is_t4_blacklist"):
            price_lag_count += 1
    if price_lag_count > 0:
        alerts.append({
            "type": "price_date_tear",
            "stock": "全库基准日",
            "msg": f"价格基准日跨度 {price_date_span}，共 {price_lag_count} 家标的滞后最新日 >3 天（建议在本地运行 refresh_prices.py 对齐）",
        })

    unregistered = detect_unregistered_reports(WORKSPACE_ROOT, registered_reports)

    sectors_out = []
    for sec in registry.get("sectors", []):
        sec_stocks = [x for x in enriched_stocks if x["sector_id"] == sec["id"]]
        sectors_out.append({
            **sec,
            "total_count": len(sec_stocks),
            "green_count": sum(1 for x in sec_stocks if x["computed"]["light"]["code"] == "GREEN"),
            "amber_count": sum(1 for x in sec_stocks if x["computed"]["light"]["code"] == "AMBER"),
        })

    upcoming_events = []
    for ev in macro_anchors.get("upcoming_macro_events", []):
        try:
            days_left = (dt.date.fromisoformat(ev["date"]) - today).days
            upcoming_events.append({**ev, "days_left": days_left})
        except Exception:
            upcoming_events.append({**ev, "days_left": None})

    bubble_leaderboard = compute_bubble_leaderboard(enriched_stocks, sectors_out)

    snapshot = {
        "schema_version": registry.get("schema_version", "2.1"),
        "built_at": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "pilot_note": registry.get("pilot_note", ""),
        "macro_anchors": macro_anchors,
        "upcoming_events": upcoming_events,
        "sectors": sectors_out,
        "stocks": enriched_stocks,
        "bubble_leaderboard": bubble_leaderboard,
        "alerts": alerts,
        "unregistered_final_reports": unregistered,
        "stats": {
            "total_issuers": len(enriched_stocks),
            "green_count": sum(1 for x in enriched_stocks if x["computed"]["light"]["code"] == "GREEN"),
            "amber_count": sum(1 for x in enriched_stocks if x["computed"]["light"]["code"] == "AMBER"),
            "t4_count": sum(1 for x in enriched_stocks if x["computed"]["light"]["code"] == "BLACK"),
            "alert_count": len(alerts),
            "price_date_span": price_date_span,
            "latest_price_date": latest_px_date,
            "price_lag_count": price_lag_count,
            "missing_pdf_issuers": sum(1 for x in enriched_stocks if not x.get("is_t4_blacklist") and x["computed"]["filings"]["present_count"] < 3),
        },
    }

    if errors:
        print("VALIDATION ERRORS:", file=sys.stderr)
        for e in errors:
            print("  -", e, file=sys.stderr)
        return 1

    print(
        f"[CHECK OK] {snapshot['stats']['total_issuers']} issuers verified | "
        f"GREEN: {snapshot['stats']['green_count']} | AMBER: {snapshot['stats']['amber_count']} | "
        f"T4: {snapshot['stats']['t4_count']} | Alerts: {snapshot['stats']['alert_count']} | "
        f"Missing PDF: {snapshot['stats']['missing_pdf_issuers']}"
    )

    if check_only:
        return 0

    GENERATED_DIR.mkdir(parents=True, exist_ok=True)
    SNAPSHOT_OUT_PATH.write_text(json.dumps(snapshot, ensure_ascii=False, indent=2), encoding="utf-8")

    # Write Markdown + CSV master comparison tables
    write_master_comparison_outputs(snapshot)

    if not TEMPLATE_PATH.exists():
        print(f"WARNING: Template not found at {TEMPLATE_PATH}", file=sys.stderr)
        return 1

    tpl = TEMPLATE_PATH.read_text(encoding="utf-8")
    placeholder = "__PORTFOLIO_SNAPSHOT_JSON__"
    if placeholder not in tpl:
        print(f"ERROR: Placeholder {placeholder} not found in template.html", file=sys.stderr)
        return 1

    safe_json = json.dumps(snapshot, ensure_ascii=False).replace("</", "<\\/")
    INDEX_OUT_PATH.write_text(tpl.replace(placeholder, safe_json), encoding="utf-8")
    print(f"[BUILT] {MASTER_MD_PATH.name} + {MASTER_CSV_PATH.name} + {INDEX_OUT_PATH.name}")
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description="Build Master Comparison Table & Equity Dashboard")
    parser.add_argument("--check", action="store_true", help="Validate registry and calculations only")
    args = parser.parse_args()
    sys.exit(build(check_only=args.check))


if __name__ == "__main__":
    main()
