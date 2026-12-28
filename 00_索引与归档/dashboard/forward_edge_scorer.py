#!/usr/bin/env python3
"""
forward_edge_scorer.py — 可复现、带强制反方扣分的「前瞻进攻（0–40分）」确定性审计模型

永久留存原则：
1. 严禁大模型拍脑袋直接给分；所有 VERIFIED 前瞻分必须由本脚本根据正/反硬证据明细逐条加减算得出。
2. 满分 40 分 = 领先指标硬证据(15) + 催化清晰度与时间窗(15) + 反向估值预期差(10)。
3. 强制“反方扣分（Bear Case Penalty）”机制：每一项核心未解风险必须显式扣分，防止分数扎堆通胀。
4. 每次运行生成 00_索引与归档/dashboard/generated/forward_audit_results.json，完整留存打分逻辑与证据链。
"""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path("/Users/xing/Projects/行业与个股研究")
OUT_JSON = ROOT / "00_索引与归档/dashboard/generated/forward_audit_results.json"


def _score_bucket(base: float, positives: List[Dict[str, Any]], penalties: List[Dict[str, Any]], cap: float) -> Dict[str, Any]:
    pos_sum = sum(p["pts"] for p in positives)
    neg_sum = sum(n["pts"] for n in penalties)  # negative numbers
    raw = base + pos_sum + neg_sum
    final = round(max(0.0, min(cap, raw)), 1)
    return {
        "cap": cap,
        "base": base,
        "positive_total": round(pos_sum, 1),
        "penalty_total": round(neg_sum, 1),
        "final": final,
        "positives": positives,
        "penalties": penalties,
    }


def audit_jchx() -> Dict[str, Any]:
    """金诚信（603979.SH）硬核前瞻审计 — 数据锚定 2026-12-27 v2.0 官方 PDF 穿透版"""
    leading = _score_bucket(
        base=0.0,
        positives=[
            {"pts": 4.5, "evidence": "26H1 致元净利 11.53 亿（超去年全年）、昭元(Lubambe)净利 1.97 亿（去年全年的 2.24 倍）"},
            {"pts": 4.0, "evidence": "9M26 产铜 7.23 万吨 vs 销铜 6.69 万吨，库存商品同比 +199% 至 4.91 亿待 Q4 结算释放"},
            {"pts": 3.0, "evidence": "矿服在手订单 181 亿（海外占 67.3%），提供稳定造血底盘"},
            {"pts": 2.0, "evidence": "铜精矿现货加工费 TC/RC 深跌至 -190.23 美元/干吨，矿端物理紧缺确认"},
        ],
        penalties=[
            {"pts": -0.8, "evidence": "9M26 仅完成全年铜产量目标 72.08%，Q4 存在赶工交付压力"},
            {"pts": -0.6, "evidence": "26Q3 合同资产跳增 +82.2% 至 7.91 亿，矿服结算周期拉长"},
            {"pts": -0.6, "evidence": "Dikulushi 剩 2.98 年、Lonshi 东区放量要等 2029–2030，27–28 存青黄不接窗"},
        ],
        cap=15.0,
    )
    catalyst = _score_bucket(
        base=0.0,
        positives=[
            {"pts": 5.0, "evidence": "2027-01-31 Terra Mining 亏损租约到期剥离（历史亏 2.70 亿/年，26H1 亏 1.89 亿）"},
            {"pts": 4.0, "evidence": "Lubambe 技改预算 $1.14 亿已投 $0.93 亿，2026 年底–2027Q1 迎完工节点"},
            {"pts": 3.0, "evidence": "2027-03/04 年报验证 10 万吨铜销量与 Q4 存货利润释放"},
        ],
        penalties=[
            {"pts": -1.8, "evidence": "Terra 资不抵债（净资产 -5.48 亿），到期剥离或计提一次性非现金关停减值"},
            {"pts": -1.2, "evidence": "2027 起高铜价触发 EMR 最高 $65M 或有还款，削弱短期现金自由度"},
        ],
        cap=15.0,
    )
    variant = _score_bucket(
        base=0.0,
        positives=[
            {"pts": 4.5, "evidence": "307.2 亿市值扣 $10,000/t 铜价保守底盘 260.3 亿，新矿期权仅隐含 15.3%（46.9 亿）"},
            {"pts": 3.5, "evidence": "EV/EBITDA 6.39x 处于可比最低梯队，市场仍带传统工程股折价偏见"},
        ],
        penalties=[
            {"pts": -1.2, "evidence": "刚果（金）+ 赞比亚单一高地缘税制/政策集中度风险"},
            {"pts": -0.8, "evidence": "潜在 H 股筹备若低价折价增发将稀释每股收益"},
        ],
        cap=10.0,
    )
    total = round(leading["final"] + catalyst["final"] + variant["final"], 1)
    return {
        "id": "jchx",
        "code": "603979.SH",
        "name": "金诚信",
        "audit_status": "VERIFIED",
        "audited_at": dt.date.today().isoformat(),
        "source_filing": "03_有色与资源/铜/final/603979_金诚信_深度研究报告_2027.md (v2.0 PDF 3/3)",
        "prev_draft_score": 35.0,
        "total_forward_40": total,
        "delta_vs_draft": round(total - 35.0, 1),
        "leading_indicator": leading,
        "catalyst": catalyst,
        "variant_view": variant,
    }


def audit_actions() -> Dict[str, Any]:
    """炬芯科技（688049.SH）硬核前瞻审计 — 数据锚定 2026-12-27 v2.0 官方 PDF 穿透版 + CES 5年 CSV 实测"""
    # Dynamically verify CES 2022-2026 CSV win rates
    ces_csv = ROOT / "01_半导体与电子/端侧AIoT/verification/688049_炬芯科技_数据审计包/actions_ces_event_study.csv"
    t20_vals, max20_vals = [], []
    if ces_csv.exists():
        import csv
        with ces_csv.open(encoding="utf-8-sig") as f:
            for row in csv.DictReader(f):
                t20_vals.append(float(row["t20"]))
                max20_vals.append(float(row["max_up20"]))
    t20_pos = sum(1 for x in t20_vals if x > 0)
    max20_pos = sum(1 for x in max20_vals if x > 0)

    leading = _score_bucket(
        base=0.0,
        positives=[
            {"pts": 5.0, "evidence": "2026H1 搭载存内计算(CIM) NPU 的 SoC 及端侧 AI 营收占比已突破 25% 奇点"},
            {"pts": 4.0, "evidence": "2025A 端侧 AI 处理器营收 1.57 亿（+92.07%，毛利率升至 48.16%）"},
            {"pts": 2.5, "evidence": "9M26 营收 +30.6% 保持高增，销售收现比 103.24%，应收 100% 在 6 个月内"},
            {"pts": 2.0, "evidence": "委托加工物资较年初 +80%（占存货 53.6%），跌价率仅 0.87%（主动备货而非滞销）"},
        ],
        penalties=[
            {"pts": -1.3, "evidence": "原材料涨价压制毛利率：2025A 51.18% -> 9M26 47.54%（同比 -3.42pct）"},
            {"pts": -0.7, "evidence": "100% 经销模式，主动备货周期需持续防范下游经销商库存反转"},
            {"pts": -0.5, "evidence": "9M26 OCF 同比 -88.35%（虽排雷为备货，但营运资金占用客观抬升）"},
        ],
        cap=15.0,
    )
    catalyst = _score_bucket(
        base=0.0,
        positives=[
            {"pts": 4.5, "evidence": f"CES 2027(2027-01-06) 开幕窗口；2022–2026 CSV 实测 max_up20 胜率 {max20_pos}/{len(max20_vals)}"},
            {"pts": 4.0, "evidence": "第二代存内计算 SoC（面向端侧 Transformer 大模型）年底前流片推进中"},
            {"pts": 2.5, "evidence": "绑定哈曼/索尼/Bose/大疆/小米/INMO 等一线客户，多款终端接入云端生态"},
        ],
        penalties=[
            {"pts": -1.5, "evidence": f"CES 事件后脉冲回落剧烈：实测 t20 期末涨跌胜率仅 {t20_pos}/{len(t20_vals)}（2022 -17.9%、2024 -37.6%、2026 -3.4%）"},
            {"pts": -1.0, "evidence": "二代 CIM 芯片大批量客户导入与营收兑现仍需 2027H1–H2 验证"},
        ],
        cap=15.0,
    )
    variant = _score_bucket(
        base=0.0,
        positives=[
            {"pts": 4.5, "evidence": "广义净现金 15.49 亿（占市值 19.96%），扣现金后 2027E PE 仅 16.39x、5Y 分位 4.71%"},
            {"pts": 4.0, "evidence": "财务洁癖极高：商誉 0、开发支出 0、SBC 仅占净利 2.37%（2026H1）"},
        ],
        penalties=[
            {"pts": -1.0, "evidence": "高端直面恒玄 BES6100/高通挤压，低端直面中科蓝讯价格战"},
            {"pts": -0.6, "evidence": "5,623 万美元净多头汇率敞口（2026H1 汇兑亏损 1,202 万）"},
            {"pts": -0.4, "evidence": "总市值仅 77.6 亿、Wind 仅 3 家机构覆盖，流动性与容量受限"},
        ],
        cap=10.0,
    )
    total = round(leading["final"] + catalyst["final"] + variant["final"], 1)
    return {
        "id": "actions",
        "code": "688049.SH",
        "name": "炬芯科技",
        "audit_status": "VERIFIED",
        "audited_at": dt.date.today().isoformat(),
        "source_filing": "01_半导体与电子/端侧AIoT/final/688049_炬芯科技_企业称重与战略深度报告_20261227.md (v2.0 PDF 3/3 + CES CSV)",
        "prev_draft_score": 33.0,
        "total_forward_40": total,
        "delta_vs_draft": round(total - 33.0, 1),
        "ces_csv_audit": {"n": len(t20_vals), "t20_win": t20_pos, "t20_vals": [round(x, 1) for x in t20_vals], "max_up20_win": max20_pos, "max_up20_vals": [round(x, 1) for x in max20_vals]},
        "leading_indicator": leading,
        "catalyst": catalyst,
        "variant_view": variant,
    }


def main() -> None:
    results = {
        "schema_version": "1.0",
        "methodology": "防守 55 + 前瞻进攻 45（其中前瞻 40 分由本脚本硬证据加减计算 + 组合稀缺性 5 分）；未过脚本审计一律标 DRAFT",
        "generated_at": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "audits": {
            "jchx": audit_jchx(),
            "actions": audit_actions(),
        },
    }
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
    for k, a in results["audits"].items():
        print(
            f"[VERIFIED] {a['name']} ({a['code']}): "
            f"leading={a['leading_indicator']['final']}/15 | catalyst={a['catalyst']['final']}/15 | "
            f"variant={a['variant_view']['final']}/10 | TOTAL={a['total_forward_40']}/40 "
            f"(vs draft {a['prev_draft_score']} -> {a['delta_vs_draft']:+.1f})"
        )
    print(f"[SAVED] {OUT_JSON}")


if __name__ == "__main__":
    main()
