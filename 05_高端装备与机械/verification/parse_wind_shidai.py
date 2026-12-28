#!/usr/bin/env python3
"""Parse raw Wind JSON files for 时代电气 (688187.SH / 3898.HK) into a summary markdown."""
import json
from pathlib import Path

RAW = Path("/Users/xing/Projects/行业与个股研究/05_高端装备与机械/verification/shidai_raw_wind")
OUT = Path("/Users/xing/Projects/行业与个股研究/05_高端装备与机械/verification/shidai_wind_verification_summary.md")


def load(name: str):
    p = RAW / f"{name}.json"
    if not p.exists():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return None


def fmt_table(block: dict) -> list[str]:
    cols = [c["name"] + (f"({c['unit']})" if c.get("unit") else "") for c in block.get("columns", [])]
    lines = [" | ".join(cols)]
    for row in block.get("rows", []):
        lines.append("  - " + " | ".join("" if v is None else str(v) for v in row))
    return lines


def main():
    out = ["# 时代电气（688187.SH / 3898.HK）Wind 官方实测数据总底稿\n"]
    for title, fn, lim in [
        ("1. A股实时行情 (688187.SH)", "shidai_realtime_a", 4000),
        ("2. H股实时行情 (3898.HK)", "shidai_realtime_h", 2500),
        ("3. A股技术面（前复权）", "shidai_technical_a", 4000),
        ("4. A股估值与分位", "shidai_valuation_a", 4500),
        ("5. H股估值与分位", "shidai_valuation_h", 3500),
        ("6. A股一致预期", "shidai_consensus_a", 4500),
        ("7. 公司概况", "shidai_profile_a", 4500),
    ]:
        d = load(fn)
        if d:
            out.append(f"## {title}\n```json\n" + json.dumps(d, ensure_ascii=False, indent=2)[:lim] + "\n```\n")

    for title, fn in [
        ("8. 分产品收入与毛利率", "shidai_segments"),
        ("9. 资产负债表核心科目", "shidai_bs"),
        ("10. 现金流与减值/研发质量", "shidai_cf_quality"),
        ("11. 股东、质押与解禁", "shidai_holders"),
        ("12. 分红与回购", "shidai_div"),
        ("13. 轨交与功率半导体同行对比", "peers_rail_semi"),
        ("14. 汇率", "fx_rates"),
    ]:
        d = load(fn)
        if not d:
            continue
        out.append(f"## {title}")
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
