#!/usr/bin/env python3
"""Parse all raw Wind MCP JSON files for 海通发展 (603162.SH) into a clean summary."""
import json
from pathlib import Path

RAW = Path("/Users/xing/Projects/行业与个股研究/06_交通运输与航运/verification/raw_wind")
OUT = Path("/Users/xing/Projects/行业与个股研究/06_交通运输与航运/verification/wind_verification_summary.md")


def load(name):
    return json.loads((RAW / f"{name}.json").read_text(encoding="utf-8"))


def fmt_tables(fname):
    data = load(fname)
    out = [f"### {fname}"]
    tables = data.get("data", {}).get("data", [])
    if not tables:
        out.append("```json\n" + json.dumps(data, ensure_ascii=False, indent=2)[:1500] + "\n```")
        return "\n".join(out)
    for i, tbl in enumerate(tables, 1):
        cols = []
        for c in tbl["columns"]:
            nm = c.get("name", "")
            u = c.get("unit", "")
            cols.append(f"{nm}({u})" if u else nm)
        out.append(f"**Table {i}**: " + " | ".join(cols))
        for r in tbl["rows"]:
            out.append("  - " + " | ".join(str(x) for x in r))
    return "\n".join(out)


def fmt_fin(fname):
    d = load(fname)
    out = [f"### {fname}"]
    for sec in d.get("summary", {}).get("sections", []):
        out.append(f"#### {sec['name']}")
        for it in sec["items"]:
            nm = it["name"]
            u = it.get("unit", "")
            vals = it.get("values", {})
            vstr = " | ".join(f"{k}:{round(v, 3) if isinstance(v, (int, float)) else v}" for k, v in vals.items())
            out.append(f"- {nm} ({u}): {vstr}")
    return "\n".join(out)


def main():
    parts = ["# 海通发展（603162.SH）Wind 实测数据核验底稿（2026-12-28）\n"]

    rt = load("haitong_realtime")
    parts.append("### haitong_realtime\n```json\n" + json.dumps(rt.get("基础行情", {}), ensure_ascii=False, indent=2) + "\n```")

    tech = load("haitong_technical")
    t = tech.get("技术面数据", tech)
    parts.append("### haitong_technical\n- 均线(最近2日): " + json.dumps(t.get("趋势分析", {}).get("均线系统", {}).get("最近5日", [])[:2], ensure_ascii=False)
                 + "\n- 区间涨跌幅: " + json.dumps(t.get("趋势分析", {}).get("区间涨跌幅", {}), ensure_ascii=False))

    val = load("haitong_valuation")
    parts.append("### haitong_valuation\n- 自身当前估值: " + json.dumps(val.get("自身当前估值", {}), ensure_ascii=False)
                 + "\n- 自身估值趋势分析: " + json.dumps(val.get("自身估值趋势分析", {}), ensure_ascii=False))

    cons = load("haitong_consensus")
    parts.append("### haitong_consensus\n- 当前机构评级: " + json.dumps(cons.get("当前机构评级", {}), ensure_ascii=False)
                 + "\n- 未来三个财年的一致预测: " + json.dumps(cons.get("未来三个财年的一致预测", {}), ensure_ascii=False))

    prof = load("haitong_profile")
    parts.append("### haitong_profile (控制权与股本)\n```json\n" + json.dumps(prof.get("控制权与治理安排", {}), ensure_ascii=False, indent=2)[:3500] + "\n```")

    for fn in ["haitong_segments", "haitong_bs_detail", "haitong_shareholders_div", "haitong_peers", "bdi_bsi"]:
        parts.append(fmt_tables(fn))

    parts.append(fmt_fin("haitong_fin_annual"))

    OUT.write_text("\n\n".join(parts), encoding="utf-8")
    print(f"Wrote {OUT} ({OUT.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
