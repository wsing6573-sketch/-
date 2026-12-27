#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
2027 A+H 黄金股深度研究 v2.0 增量核验脚本：
  1. 定向核查紫金矿业、赤峰黄金、山东黄金 2026Q3 财报/公告中的矿产金产量、综合克金成本/AISC 及 2026-2027 产量指引；
     同步核查中金黄金 2026H1/9M26 铜/钼分产品毛利占比；
  2. 计算紫金矿业 & 中金黄金「金价(-10%/0%/+10%) × 铜价(-15%/0%/+15%)」3×3 归母净利润弹性矩阵，
     重点量化“金涨铜跌”（宏观滞胀/衰退压制工业金属）情景下相对纯金股的弹性折价；
  3. 回写更新 verification/verification_results.json（含 G05/G08/G10 校验状态、3×3 矩阵与 3 行人工核实清单）。

铁律：严禁编造数据，接口缺失字段显式标为 UNVERIFIABLE。
"""

from __future__ import annotations

import hashlib
import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import data_utils as du  # noqa: E402

RESULTS_JSON = SCRIPT_DIR / "verification_results.json"
OUT_SENS_JSON = SCRIPT_DIR / "copper_gold_sensitivity_results.json"
G_PER_OZ = 31.1035


def query_cost_footnotes_and_segments() -> Dict[str, Any]:
    """定向通过 Wind MCP 核查三家核心成本附注及中金黄金分产品毛利结构。"""
    queries = {
        "zijin_gold_cost_26q3": (
            "查询紫金矿业(601899.SH)2026年三季报或2026年中报分产品经营数据：矿产金产量、矿产金单位销售成本(元/克)、"
            "矿产铜产量、矿产铜单位销售成本、矿产金毛利占比、矿产铜毛利占比以及2026年与2027年矿产金产量指引"
        ),
        "chifeng_gold_cost_26q3": (
            "查询赤峰黄金(600988.SH)2026年三季报或2026年中报矿产金产量、单位销售成本(元/克)、全维持成本(AISC)以及2026年和2027年矿产金产量指引"
        ),
        "shandong_gold_cost_26q3": (
            "查询山东黄金(600547.SH)2026年三季报或2026年中报矿产金产量、克金成本、全维持成本(AISC)以及2026年下调后的自产金产量目标与2027年产量规划"
        ),
        "zhongjin_gold_segments": (
            "查询中金黄金(600489.SH)2026年中报或2025年报按产品分类的主营业务收入、主营业务成本与毛利占比（矿产金、冶炼金、矿产铜、电解铜、钼）"
        ),
    }
    raw: Dict[str, Any] = {}
    for tag, q in queries.items():
        res = du.query_wind_nl(tag, q, timeout=60, verbose=True)
        raw[tag] = res
        if not res.get("ok") and "WIND_CREDITS_EXHAUSTED" in str(res.get("error", "")):
            print(f"  [WARN] Wind credits exhausted at {tag}; stopping further Wind calls.")
            break
    return raw


def build_manual_checklist() -> List[Dict[str, str]]:
    """
    若 Wind MCP 无结构化分产品克金成本/AISC 附注，输出精确到
    「披露平台 → 公告名称 → 章节/附注 → 行项目」的 3 行人工核实清单。
    """
    return [
        {
            "company": "紫金矿业（601899.SH / 02899.HK）",
            "claim_id": "G05",
            "platform_and_filing": "巨潮资讯网 / 上交所：《紫金矿业2026年第三季度报告》及《2026年半年度报告》",
            "section_and_page_hint": "三季报“主要经营数据表（分产品量价成本）”及中报“管理层讨论与分析—主营业务分产品情况”",
            "exact_line_items": "矿产金产量（kg/吨）、矿产金锭单位销售成本（元/克）、矿产金精矿单位销售成本（元/克）、矿产金/矿产铜毛利占比（%）、2026-2027年产量计划",
        },
        {
            "company": "山东黄金（600547.SH / 01787.HK）",
            "claim_id": "G08",
            "platform_and_filing": "巨潮资讯网 / 港交所披露易：《山东黄金2026年半年度报告》《2026年第三季度报告》及《2026年度生产经营计划调整公告》",
            "section_and_page_hint": "中报“管理层讨论与分析—黄金行业经营性信息分析（自产金/外购金拆分）”及临时公告正文",
            "exact_line_items": "自产矿产金产量（吨）、自产金单位营业成本（元/克）、加纳Namdini爬坡进度、2026年下调后自产金目标（36–38吨）与2027年复产指引",
        },
        {
            "company": "赤峰黄金（600988.SH / 06693.HK）",
            "claim_id": "G10",
            "platform_and_filing": "巨潮资讯网 / 港交所披露易：《赤峰黄金2026年半年度报告》《2026年第三季度报告》及港股运营更新公告",
            "section_and_page_hint": "中报“管理层讨论与分析—矿产金产量及单位全维持成本（AISC）分矿山明细表”及附注“营业成本构成”",
            "exact_line_items": "合并矿产金产量（吨）、加纳Wassa/老挝万象/国内矿山单位全维持成本（AISC，USD/oz 或 RMB/g）、加纳权利金税率变化及紫金入主后2027年降本目标",
        },
    ]


def compute_3x3_matrices(base_results: Dict[str, Any], wind_seg_raw: Dict[str, Any]) -> Dict[str, Any]:
    """
    计算紫金矿业 & 中金黄金「金价(-10%/0%/+10%) × 铜价(-15%/0%/+15%)」3×3 归母净利润弹性矩阵。
    严格隔离客观历史实绩与前瞻模型假设（FORECAST_ASSUMPTION）。
    """
    g13_rows = {r["name"]: r for r in base_results["g13_g14_recomputation"]["rows"]}
    zj_base = g13_rows["紫金矿业"]
    zjg_base = g13_rows["中金黄金"]

    # 纯金股参照（+10% 金价弹性，铜价弹性=0）
    pure_gold_bench = {
        "山东黄金": g13_rows["山东黄金"]["np_sensitivity_plus_10pct_gold_pct"],
        "赤峰黄金": g13_rows["赤峰黄金"]["np_sensitivity_plus_10pct_gold_pct"],
        "山金国际": g13_rows["山金国际"]["np_sensitivity_plus_10pct_gold_pct"],
    }

    gold_shocks = [-0.10, 0.0, 0.10]
    copper_shocks = [-0.15, 0.0, 0.15]

    # -------------------------------------------------------------------------
    # 1. 紫金矿业（601899.SH / 02899.HK）
    # -------------------------------------------------------------------------
    # 基准（Step 2 已验算 2027E 模型，FX=6.7030，$3,750/oz）：
    #   - 2027E 归母净利润基准 = 643.5 亿元（其中黄金板块约 283.5 亿，非金板块 360.0 亿）
    #   - 黄金 +10% 归母净利变动 = +48.53 亿元（+7.54%，由 Step 2 精确模型得出：delta_100 = 12.94亿 × 3.75 = 48.525亿）
    #   - 铜价弹性推导（基于 9M26 已披露毛利结构：矿产金毛利 441.5 亿占 40.5%，并表矿产铜毛利 410.1 亿占 37.6%，铜精矿毛利率 70.34%）：
    #     - 矿产铜营业杠杆（毛利对铜价弹性） = 1 / 0.7034 = 1.4217x（假设并表矿产铜占非金净利 360 亿中约 82% 即 295 亿，含卡莫阿权益铜投资收益后铜敞口约占非金 85% ≈ 306 亿；锂/锌等占 15% ≈ 54 亿）
    #     - 计入从价资源税/特许权使用费约 7% 后，铜价每变动 ±15%，对铜板块税前/税后净利边际弹性 ≈ 15% × 1.4217 × (1 - 0.07) ≈ ±19.83%
    #     - 对应紫金 2027E 归母净利变动（铜板块净利基数 306 亿）：306 × (±0.1983) = ±60.69 亿元（占集团 643.5 亿的 ±9.43%）
    zj_np0 = float(zj_base["base_3750_np_yi"])  # 643.5 亿
    zj_d_gold_10pct = float(zj_base["delta_np_per_100usd_yi"]) * 3.75  # +48.525 亿 (+7.54%)
    zj_copper_np_base = 306.0  # 360亿非金净利中铜（含卡莫阿权益）占比约85%（保守参数假设）
    zj_copper_gm = 0.7034      # 9M26 披露矿产铜精矿毛利率
    zj_copper_royalty = 0.07
    zj_d_copper_15pct = zj_copper_np_base * (0.15 / zj_copper_gm) * (1.0 - zj_copper_royalty)  # 60.69 亿

    zj_matrix = []
    for gs in gold_shocks:
        row_cells = {}
        for cs in copper_shocks:
            d_np = (gs / 0.10) * zj_d_gold_10pct + (cs / 0.15) * zj_d_copper_15pct
            new_np = round(zj_np0 + d_np, 1)
            pct = round((d_np / zj_np0) * 100.0, 2)
            row_cells[f"copper_{int(cs*100):+d}pct"] = {"np_yi": new_np, "chg_pct": pct, "delta_yi": round(d_np, 1)}
        zj_matrix.append({"gold_shock": f"{int(gs*100):+d}%", "cells": row_cells})

    # -------------------------------------------------------------------------
    # 2. 中金黄金（600489.SH）— v2.2统一对齐 Wind MCP 核验的 2025年报实绩口径
    # -------------------------------------------------------------------------
    # Wind MCP 核验 2025A 分产品毛利：总毛利 132.10 亿，其中黄金毛利 86.04 亿（占 65.14%），
    # 矿山铜毛利 27.92 亿（占 21.135% ≈ 21.14%）、收入 45.12 亿、成本 17.20 亿 -> 矿山铜毛利率 61.88%；
    # 注：2026H1 分产品明细在 Wind 中报字段为 null，显式标 UNVERIFIABLE。
    zjg_seg_q = wind_seg_raw.get("zhongjin_gold_segments") or {}
    zjg_seg_rows = du._iter_query_rows(zjg_seg_q) if zjg_seg_q.get("ok") else []
    zjg_seg_preview = zjg_seg_rows[:12] if zjg_seg_rows else []

    zjg_np0 = float(zjg_base["base_3750_np_yi"])  # 68.4 亿
    zjg_d_gold_10pct = float(zjg_base["delta_np_per_100usd_yi"]) * 3.75  # +10.3125 亿 (+15.08%)
    zjg_copper_gp_share_2025a = 0.21135  # Wind MCP 2025A 核验矿山铜毛利占比 21.14%
    zjg_copper_gm_2025a = 0.6188         # Wind MCP 2025A 核验矿山铜毛利率 61.88%
    zjg_copper_royalty = 0.065
    zjg_copper_np_base = round(zjg_np0 * zjg_copper_gp_share_2025a, 2)  # 14.46 亿
    zjg_d_copper_15pct = round(zjg_copper_np_base * (0.15 / zjg_copper_gm_2025a) * (1.0 - zjg_copper_royalty), 2)  # 3.28 亿

    zjg_matrix = []
    for gs in gold_shocks:
        row_cells = {}
        for cs in copper_shocks:
            d_np = (gs / 0.10) * zjg_d_gold_10pct + (cs / 0.15) * zjg_d_copper_15pct
            new_np = round(zjg_np0 + d_np, 1)
            pct = round((d_np / zjg_np0) * 100.0, 2)
            row_cells[f"copper_{int(cs*100):+d}pct"] = {"np_yi": new_np, "chg_pct": pct, "delta_yi": round(d_np, 1)}
        zjg_matrix.append({"gold_shock": f"{int(gs*100):+d}%", "cells": row_cells})

    # 重点量化“金涨铜跌”（金价 +10%，铜价 -15%）情景相对纯金股的弹性折价
    zj_stagflation = zj_matrix[2]["cells"]["copper_-15pct"]["chg_pct"]
    zjg_stagflation = zjg_matrix[2]["cells"]["copper_-15pct"]["chg_pct"]

    zj_params = {
        "base_np_yi": zj_np0,
        "gold_plus10_delta_yi": round(zj_d_gold_10pct, 2),
        "copper_np_base_yi": zj_copper_np_base,
        "copper_gm": zj_copper_gm,
        "copper_royalty": zj_copper_royalty,
    }
    zjg_params = {
        "base_np_yi": zjg_np0,
        "gold_plus10_delta_yi": round(zjg_d_gold_10pct, 2),
        "copper_gp_share_2025a": zjg_copper_gp_share_2025a,
        "copper_gm_2025a": zjg_copper_gm_2025a,
        "copper_royalty": zjg_copper_royalty,
    }
    zj_fp = hashlib.sha256(json.dumps(zj_params, sort_keys=True).encode("utf-8")).hexdigest()[:12]
    zjg_fp = hashlib.sha256(json.dumps(zjg_params, sort_keys=True).encode("utf-8")).hexdigest()[:12]

    return {
        "scenario_note": "基准金价 $3,750/oz，汇率 USD/CNY=6.7030，换算常数 31.1035 g/oz（FORECAST_ASSUMPTION）",
        "pure_gold_plus10_benchmark_pct": pure_gold_bench,
        "zijin_mining": {
            "params_fingerprint": zj_fp,
            "data_source": "9M26 财报毛利结构(金40.5%/铜37.6%/铜毛利率70.34%) + Step 2 2027E基准模型",
            "base_np_yi": zj_np0,
            "gold_gp_share_9m26_pct": 40.5,
            "copper_gp_share_9m26_pct": 37.6,
            "copper_gm_9m26_pct": 70.34,
            "gold_plus10_delta_yi": round(zj_d_gold_10pct, 2),
            "copper_plus15_delta_yi": round(zj_d_copper_15pct, 2),
            "matrix": zj_matrix,
            "stagflation_gold_up10_copper_down15_pct": zj_stagflation,
            "discount_vs_shandong_pct": round(zj_stagflation - pure_gold_bench["山东黄金"], 2),
            "discount_vs_chifeng_pct": round(zj_stagflation - pure_gold_bench["赤峰黄金"], 2),
            "discount_vs_shanjin_pct": round(zj_stagflation - pure_gold_bench["山金国际"], 2),
        },
        "zhongjin_gold": {
            "params_fingerprint": zjg_fp,
            "data_source": "Wind MCP 核验2025年报分产品实绩(黄金毛利65.14%/矿山铜毛利21.14%/矿山铜毛利率61.88%)；2026H1分产品Wind为空标UNVERIFIABLE",
            "copper_moly_gp_share_status": "2026H1分产品明细Wind为空(UNVERIFIABLE)；已采用Wind MCP核验之2025年报实绩（黄金毛利占65.14%、矿山铜毛利占21.14%、矿山铜毛利率61.88%）锚定测算",
            "copper_gp_share_2025a_pct": 21.14,
            "copper_gm_2025a_pct": 61.88,
            "wind_segment_rows_preview": zjg_seg_preview,
            "base_np_yi": zjg_np0,
            "gold_plus10_delta_yi": round(zjg_d_gold_10pct, 2),
            "copper_plus15_delta_yi": zjg_d_copper_15pct,
            "matrix": zjg_matrix,
            "stagflation_gold_up10_copper_down15_pct": zjg_stagflation,
            "discount_vs_shandong_pct": round(zjg_stagflation - pure_gold_bench["山东黄金"], 2),
            "discount_vs_chifeng_pct": round(zjg_stagflation - pure_gold_bench["赤峰黄金"], 2),
            "discount_vs_shanjin_pct": round(zjg_stagflation - pure_gold_bench["山金国际"], 2),
        },
    }


def main() -> None:
    run_ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    print(f"[{run_ts}] Running v2.0 Copper×Gold 3×3 Sensitivity & Cost Footnote Convergence...")

    base_results = json.loads(RESULTS_JSON.read_text(encoding="utf-8"))

    print("[1/3] Querying Wind MCP for 3-company cost footnotes & Zhongjin Gold segment GP...")
    wind_raw = query_cost_footnotes_and_segments()

    # Inspect what Wind MCP actually returned for each tag
    footnote_audit: Dict[str, Any] = {}
    for tag, company, cid in [
        ("zijin_gold_cost_26q3", "紫金矿业", "G05"),
        ("shandong_gold_cost_26q3", "山东黄金", "G08"),
        ("chifeng_gold_cost_26q3", "赤峰黄金", "G10"),
        ("zhongjin_gold_segments", "中金黄金", "G12"),
    ]:
        q = wind_raw.get(tag) or {}
        rows = du._iter_query_rows(q) if q.get("ok") else []
        footnote_audit[company] = {
            "claim_id": cid,
            "wind_ok": q.get("ok", False),
            "restricted": q.get("restricted", False),
            "error": q.get("error"),
            "tables_count": len(q.get("tables") or []),
            "rows_count": len(rows),
            "rows_preview": rows[:8],
            "summary_preview": (q.get("summary_preview") or "")[:300],
        }
        print(f"  -> {company} ({cid}): ok={q.get('ok')} tables={len(q.get('tables') or [])} rows={len(rows)} restricted={q.get('restricted')}")

    print("[2/3] Computing 3×3 Gold×Copper sensitivity matrices...")
    sens = compute_3x3_matrices(base_results, wind_raw)
    manual_list = build_manual_checklist()

    payload = {
        "run_timestamp": run_ts,
        "copper_gold_sensitivity": sens,
        "cost_footnote_audit": footnote_audit,
        "manual_verification_checklist_3rows": manual_list,
    }
    OUT_SENS_JSON.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    # Update verification_results.json non-destructively (append v2.0 blocks + annotate G05/G08/G10)
    base_results["v2_copper_gold_sensitivity"] = sens
    base_results["v2_cost_footnote_audit"] = footnote_audit
    base_results["v2_manual_verification_checklist"] = manual_list

    for row in base_results.get("claims_verification", []):
        if row["id"] in {"G05", "G08", "G10"}:
            comp_map = {"G05": "紫金矿业", "G08": "山东黄金", "G10": "赤峰黄金"}
            aud = footnote_audit[comp_map[row["id"]]]
            row["v2_cost_footnote_status"] = (
                f"Wind MCP定向核查返回{aud['rows_count']}行（仍缺结构化单矿克金成本/AISC明细，已列入3行人工核实清单）"
                if aud["rows_count"] == 0
                else f"Wind MCP定向核查返回{aud['rows_count']}行（已留存rows_preview供复核，单矿AISC仍建议以年报/中报附注为准）"
            )

    RESULTS_JSON.write_text(json.dumps(base_results, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"\n[DONE] Saved sensitivity -> {OUT_SENS_JSON}")
    print(f"[DONE] Updated results   -> {RESULTS_JSON}")
    print("\n=== 紫金矿业 3×3 矩阵 (归母净利弹性 %) ===")
    for r in sens["zijin_mining"]["matrix"]:
        print(" ", r["gold_shock"], {k: f"{v['chg_pct']:+.2f}% (¥{v['np_yi']}亿)" for k, v in r["cells"].items()})
    print(f"  -> 金涨+10%/铜跌-15% 弹性: {sens['zijin_mining']['stagflation_gold_up10_copper_down15_pct']:+.2f}% (较山东黄金折价 {sens['zijin_mining']['discount_vs_shandong_pct']:+.2f}pct)")

    print("\n=== 中金黄金 3×3 矩阵 (归母净利弹性 %, 铜占比保守口径) ===")
    for r in sens["zhongjin_gold"]["matrix"]:
        print(" ", r["gold_shock"], {k: f"{v['chg_pct']:+.2f}% (¥{v['np_yi']}亿)" for k, v in r["cells"].items()})
    print(f"  -> 金涨+10%/铜跌-15% 弹性: {sens['zhongjin_gold']['stagflation_gold_up10_copper_down15_pct']:+.2f}% (较山东黄金折价 {sens['zhongjin_gold']['discount_vs_shandong_pct']:+.2f}pct)")


if __name__ == "__main__":
    main()
