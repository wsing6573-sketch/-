#!/usr/bin/env python3
"""
forward_edge_scorer.py — 数据与规则彻底分离的「前瞻进攻 (0–35分)」确定性审计引擎

终版权重（与 5 年复利 + 高赔率目标严丝合缝）：
  - 防守与赔率底盘 (60分)：赔率与折价 28 + 向下安全垫与盈亏比 12 + 验真硬度(PDF 3/3) 20
  - 中长期前瞻进攻 (40分)：领先指标与长期格局 18 + 里程碑催化 7 + 预期差 10 + 组合稀缺性 5
本脚本负责前瞻硬证据 35 分（18 + 7 + 10）的计算与防偷懒校验：
  1. 证据卡存于 00_索引与归档/dashboard/forward_evidence/*.yaml；
  2. 每条证据必须带非空 source 出处；
  3. 强制至少 2 条反方风险记录（penalties，允许说明理由后 0 扣分，杜绝八股凑数）；
  4. 输出 00_索引与归档/dashboard/generated/forward_audit_results.json 供看板直接消费。
"""
from __future__ import annotations

import datetime as dt
import json
import sys
from pathlib import Path
from typing import Any, Dict, List

import yaml

ROOT = Path("/Users/xing/Projects/行业与个股研究")
EVIDENCE_DIR = ROOT / "00_索引与归档/dashboard/forward_evidence"
OUT_JSON = ROOT / "00_索引与归档/dashboard/generated/forward_audit_results.json"

BUCKET_CAPS = {
    "leading_indicator": 18.0,
    "catalyst": 7.0,
    "variant_view": 10.0,
}


def validate_and_score_card(card: Dict[str, Any]) -> Dict[str, Any]:
    cid = card["id"]
    total_penalties_count = 0
    buckets_out: Dict[str, Any] = {}
    total_score = 0.0

    for bname, cap in BUCKET_CAPS.items():
        b = card.get(bname) or {}
        pos = b.get("positives") or []
        neg = b.get("penalties") or []
        for item in pos + neg:
            if not str(item.get("source") or "").strip():
                raise ValueError(f"[{cid}.{bname}] 证据缺少 source 出处: {item}")
            if not str(item.get("evidence") or "").strip():
                raise ValueError(f"[{cid}.{bname}] 证据缺少 evidence 描述: {item}")
        total_penalties_count += len(neg)
        pos_sum = sum(float(x.get("pts", 0.0)) for x in pos)
        neg_sum = sum(float(x.get("pts", 0.0)) for x in neg)
        final = round(max(0.0, min(cap, pos_sum + neg_sum)), 1)
        buckets_out[bname] = {
            "cap": cap,
            "positive_total": round(pos_sum, 1),
            "penalty_total": round(neg_sum, 1),
            "final": final,
            "positives": pos,
            "penalties": neg,
        }
        total_score += final

    if total_penalties_count < 2:
        raise ValueError(f"[{cid}] 反方风险记录不足 2 条（当前 {total_penalties_count} 条），禁止升 VERIFIED")

    return {
        "id": cid,
        "code": card["code"],
        "name": card["name"],
        "audit_status": card.get("audit_status", "VERIFIED"),
        "audited_at": str(card.get("audited_at", dt.date.today().isoformat())),
        "source_filing": card.get("source_filing", ""),
        "penalty_items_count": total_penalties_count,
        "total_forward_35": round(total_score, 1),
        **buckets_out,
    }


def main() -> None:
    if not EVIDENCE_DIR.exists():
        print(f"[ERROR] Missing {EVIDENCE_DIR}", file=sys.stderr)
        sys.exit(1)

    audits: Dict[str, Any] = {}
    for fp in sorted(EVIDENCE_DIR.glob("*.yaml")):
        card = yaml.safe_load(fp.read_text(encoding="utf-8"))
        scored = validate_and_score_card(card)
        audits[scored["id"]] = scored
        print(
            f"[VERIFIED] {scored['name']} ({scored['code']}): "
            f"leading={scored['leading_indicator']['final']}/18 | "
            f"catalyst={scored['catalyst']['final']}/7 | "
            f"variant={scored['variant_view']['final']}/10 | "
            f"TOTAL={scored['total_forward_35']}/35 (anti-cases={scored['penalty_items_count']})"
        )

    payload = {
        "schema_version": "2.0",
        "methodology": "高赔率复利终版：防守与赔率 60（赔率 28 + 安全垫 12 + PDF 20）+ 中长期前瞻 40（领先格局 18 + 里程碑催化 7 + 预期差 10 + 稀缺性 5）",
        "generated_at": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "audits": audits,
    }
    OUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    OUT_JSON.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[SAVED] {OUT_JSON} ({len(audits)} verified cards)")


if __name__ == "__main__":
    main()
