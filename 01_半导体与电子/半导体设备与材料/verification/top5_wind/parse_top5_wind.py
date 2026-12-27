#!/usr/bin/env python3
"""Parse all Wind MCP JSON files for Top 5 semiconductor equipment & components targets."""
import json
from pathlib import Path

D = Path("/Users/xing/Projects/行业与个股研究/01_半导体与电子/半导体设备与材料/verification/top5_wind")
OUT = D / "top5_wind_summary.md"

TARGETS = [
    ("zkfc", "688361.SH", "中科飞测"),
    ("kema", "301611.SZ", "珂玛科技"),
    ("yingjie", "300820.SZ", "英杰电气"),
    ("huafeng", "688200.SH", "华峰测控"),
    ("changchuan", "300604.SZ", "长川科技"),
]


def load(name):
    p = D / f"{name}.json"
    if not p.exists():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return None


def fmt_tables(d):
    if not d:
        return "_MISSING_"
    tables = d.get("data", {}).get("data", [])
    if not tables:
        return "_EMPTY_"
    lines = []
    for i, tbl in enumerate(tables, 1):
        cols = [c["name"] + (f"({c['unit']})" if c.get("unit") else "") for c in tbl["columns"]]
        lines.append(f"**T{i}**: " + " | ".join(cols))
        for r in tbl["rows"]:
            lines.append("  - " + " | ".join(str(x) for x in r))
    return "\n".join(lines)


def main():
    out = ["# 半导体设备与零部件 Top 5 Wind 实测数据总底稿（2026-12-28）\n"]
    for pref, code, name in TARGETS:
        out.append(f"---\n## {name}（{code}）")
        rt = load(f"{pref}_realtime")
        if rt:
            bh = rt.get("基础行情", {})
            out.append(f"- **实时行情**: 现价={bh.get('last')} 市值={bh.get('marketvalue')} PE_TTM={bh.get('pettm')} PB={bh.get('pb')} 股息率={bh.get('dividendyield')}% YTD={bh.get('chgpctytd')}%")
        tech = load(f"{pref}_technical")
        if tech:
            t = tech.get("技术面数据", tech)
            ma = t.get("趋势分析", {}).get("均线系统", {}).get("最近5日", [])[:1]
            chg = t.get("趋势分析", {}).get("区间涨跌幅", {})
            out.append(f"- **技术面**: MA(5/10/20/60/120/250)={ma} | 涨跌幅={json.dumps(chg, ensure_ascii=False)}")
        val = load(f"{pref}_valuation")
        if val:
            out.append(f"- **估值**: 当前={json.dumps(val.get('自身当前估值', {}), ensure_ascii=False)}")
            vt = val.get("自身估值趋势分析", {})
            pe_t = vt.get("PE", {})
            pb_t = vt.get("PB", {})
            ps_t = vt.get("PS", {})
            out.append(f"- **估值分位**: PE_3Y={pe_t.get('所处3年分位点(%)')}% | PB_3Y={pb_t.get('所处3年分位点(%)')}% | PS_3Y={ps_t.get('所处3年分位点(%)')}%")
        cons = load(f"{pref}_consensus")
        if cons:
            out.append(f"- **一致预期**: 评级={json.dumps(cons.get('当前机构评级', {}), ensure_ascii=False)}")
            c3 = cons.get("未来三个财年的一致预测", {})
            keys = ["2025年营业收入", "2026年预测营业收入", "2027年预测营业收入", "2028年预测营业收入",
                    "2025年归母净利润", "2026年预测归母净利润", "2027年预测归母净利润", "2028年预测归母净利润",
                    "2026年预测PE", "2027年预测PE", "2028年预测PE"]
            out.append("  - " + " | ".join(f"{k}:{c3.get(k)}" for k in keys))
        prof = load(f"{pref}_profile")
        if prof:
            ctrl = prof.get("控制权与治理安排", {})
            out.append(f"- **实控与股本**: {json.dumps(ctrl.get('实控人与一致行动关系', {}), ensure_ascii=False)} | 股本={json.dumps(ctrl.get('股本结构', {}).get('最新股本截面', {}), ensure_ascii=False)}")
        fin = load(f"{pref}_fin")
        if fin:
            out.append("### 历年财报 (2021-9M26)")
            keep = {"营业总收入", "营业总收入同比", "归属母公司股东的净利润", "扣非后归属母公司股东的净利润", "扣非后归属母公司股东的净利润同比",
                    "非经常性损益", "研发支出", "销售毛利率", "销售净利率", "扣非后销售净利率", "ROE(摊薄)", "ROIC",
                    "经营活动现金净流量", "购建固定无形长期资产支付的现金", "资产负债率", "归属母公司股东的权益", "每股净资产BPS"}
            for sec in fin.get("summary", {}).get("sections", []):
                for it in sec["items"]:
                    if it["name"] in keep:
                        vals = " | ".join(f"{k}:{round(v,2) if isinstance(v,(int,float)) else v}" for k, v in it.get("values", {}).items())
                        out.append(f"  - {it['name']}({it.get('unit','')}): {vals}")
        out.append("### 分产品收入\n" + fmt_tables(load(f"{pref}_segments")))
        out.append("### 资产负债表核心科目\n" + fmt_tables(load(f"{pref}_bs")))
        out.append("### 股东、质押与解禁\n" + fmt_tables(load(f"{pref}_holders")))

    OUT.write_text("\n".join(out), encoding="utf-8")
    print(f"Wrote {OUT} ({OUT.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
