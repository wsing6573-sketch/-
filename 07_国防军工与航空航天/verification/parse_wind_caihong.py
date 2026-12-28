#!/usr/bin/env python3
"""Parse raw Wind JSON files for 航天彩虹 (002389.SZ) into a readable summary markdown."""
import json
from pathlib import Path

RAW = Path("/Users/xing/Projects/行业与个股研究/07_国防军工与航空航天/verification/raw_wind")
OUT = Path("/Users/xing/Projects/行业与个股研究/07_国防军工与航空航天/verification/wind_verification_summary.md")


def load(name: str):
    p = RAW / f"{name}.json"
    if not p.exists():
        return None
    return json.loads(p.read_text(encoding="utf-8"))


def fmt_table(block: dict) -> list[str]:
    lines = []
    cols = [c["name"] + (f"({c['unit']})" if c.get("unit") else "") for c in block.get("columns", [])]
    lines.append(" | ".join(cols))
    for row in block.get("rows", []):
        lines.append("  - " + " | ".join("" if v is None else str(v) for v in row))
    return lines


def main():
    out = ["# 航天彩虹（002389.SZ）Wind 官方实测数据总底稿\n"]
    rt = load("caihong_realtime")
    if rt:
        out.append("## 1. 实时行情\n```json\n" + json.dumps(rt, ensure_ascii=False, indent=2)[:4000] + "\n```\n")
    tech = load("caihong_technical")
    if tech:
        out.append("## 2. 技术面（前复权）\n```json\n" + json.dumps(tech, ensure_ascii=False, indent=2)[:4500] + "\n```\n")
    val = load("caihong_valuation")
    if val:
        out.append("## 3. 估值与分位\n```json\n" + json.dumps(val, ensure_ascii=False, indent=2)[:5000] + "\n```\n")
    con = load("caihong_consensus")
    if con:
        out.append("## 4. 一致预期\n```json\n" + json.dumps(con, ensure_ascii=False, indent=2)[:5000] + "\n```\n")
    prof = load("caihong_profile")
    if prof:
        out.append("## 5. 公司概况与实控人/股本\n```json\n" + json.dumps(prof, ensure_ascii=False, indent=2)[:5000] + "\n```\n")
    fin = load("caihong_fin")
    if fin:
        out.append("## 6. 历年财报 (2020-9M26)\n```json\n" + json.dumps(fin, ensure_ascii=False, indent=2)[:12000] + "\n```\n")

    for label, fname in [
        ("7. 分产品收入与毛利率", "caihong_segments"),
        ("8. 分地区收入与毛利率", "caihong_geo"),
        ("9. 资产负债表核心科目", "caihong_bs"),
        ("10. 现金流与减值/研发质量", "caihong_cf_quality"),
        ("11. 股东、质押与解禁", "caihong_holders"),
        ("12. 分红与历史定增", "caihong_div_cap"),
        ("13. 国防无人机同行对比", "peers_defense"),
        ("14. 海外无人机龙头对比", "peers_overseas"),
        ("15. 电科蓝天 (688818.SH) 实时", "dianke_realtime"),
    ]:
        d = load(fname)
        if not d:
            continue
        out.append(f"## {label}")
        tables = d.get("data", {}).get("data", []) if isinstance(d, dict) and isinstance(d.get("data"), dict) else []
        if tables:
            for i, t in enumerate(tables, 1):
                out.append(f"**T{i}**: " + "\n".join(fmt_table(t)))
        else:
            out.append("```json\n" + json.dumps(d, ensure_ascii=False, indent=2)[:4000] + "\n```")
        out.append("")

    OUT.write_text("\n".join(out), encoding="utf-8")
    print(f"Wrote {OUT} ({OUT.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
