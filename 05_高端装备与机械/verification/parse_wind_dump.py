#!/usr/bin/env python3
"""Parse all raw Wind MCP JSON files into a clean, auditable summary."""
import json
from pathlib import Path

RAW_DIR = Path("/Users/xing/Projects/行业与个股研究/05_高端装备与机械/verification/raw_wind")
OUT_MD = Path("/Users/xing/Projects/行业与个股研究/05_高端装备与机械/verification/wind_verification_summary.md")


def load(name):
    return json.loads((RAW_DIR / f"{name}.json").read_text(encoding="utf-8"))


def fmt_tables(fname):
    data = load(fname)
    out = [f"### {fname}"]
    tables = data.get("data", {}).get("data", [])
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
    data = load(fname)
    out = [f"### {fname}"]
    for k, v in data.items():
        if k in ("tool", "windCode", "币种", "报告类型", "报告期"):
            out.append(f"- {k}: {v}")
        elif isinstance(v, dict):
            out.append(f"#### {k}")
            for sk, sv in v.items():
                if isinstance(sv, (dict, list)):
                    s = json.dumps(sv, ensure_ascii=False)
                    if len(s) > 1800:
                        s = s[:1800] + "..."
                    out.append(f"  - **{sk}**: `{s}`")
                else:
                    out.append(f"  - **{sk}**: {sv}")
    return "\n".join(out)


def main():
    sections = ["# Wind 实测数据核验底稿（2026-12-27）\n"]

    for fname in [
        "siwei_segments", "siwei_bs_detail", "siwei_shareholders_div", "siwei_peers",
        "weichai_segments", "weichai_bs_detail", "weichai_shareholders_div", "weichai_peers",
    ]:
        sections.append(fmt_tables(fname))

    for fname in ["siwei_fin_annual", "siwei_fin_quarterly", "weichai_a_fin_annual", "weichai_a_fin_quarterly"]:
        sections.append(fmt_fin(fname))

    OUT_MD.write_text("\n\n".join(sections), encoding="utf-8")
    print(f"Wrote {OUT_MD} ({OUT_MD.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
