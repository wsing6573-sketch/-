#!/usr/bin/env python3
"""Parse key financial metrics and red-flag footnotes from extracted 2026Q3/2026H1/2025AR text."""
import re
from pathlib import Path

EXT = Path(__file__).resolve().parent / "extracted_filings"

COMPANIES = [
    ("300054.SZ", "鼎龙股份"),
    ("688012.SH", "中微公司"),
    ("300666.SZ", "江丰电子"),
    ("002371.SZ", "北方华创"),
    ("688361.SH", "中科飞测"),
    ("688409.SH", "富创精密"),
]

def find_file(code, kind):
    for p in sorted(EXT.glob(f"*{code}*.txt")):
        if kind in p.name:
            return p
    return None

def dump_matching_lines(text, keywords, context=1, max_hits=60):
    lines = text.splitlines()
    hits = []
    seen = set()
    for i, line in enumerate(lines):
        if any(k in line for k in keywords):
            start = max(0, i - context)
            end = min(len(lines), i + context + 1)
            for j in range(start, end):
                if j not in seen:
                    seen.add(j)
                    hits.append(f"L{j+1}: {lines[j]}")
            if len(hits) >= max_hits:
                break
    return "\n".join(hits)

def main():
    out = []
    for code, name in COMPANIES:
        out.append("=" * 80)
        out.append(f"## {name} ({code})")
        q3 = find_file(code, "三季度报告")
        if q3:
            txt = q3.read_text(encoding="utf-8")
            out.append(f"\n### [Q3] {q3.name}")
            # First 4 pages usually have main financial data + non-recurring
            pages = txt.split("=== PAGE ")
            for p in pages[1:5]:
                pnum = p.split(" ===")[0]
                out.append(f"--- Q3 PAGE {pnum} ---")
                out.append(p.split("===\n", 1)[-1][:2500])
            # Balance sheet / Income statement / Cash flow key lines
            out.append("--- Q3 KEY STATEMENT LINES ---")
            out.append(dump_matching_lines(
                txt,
                ["合同负债", "存货", "应收账款", "开发支出", "研发费用", "资产减值损失",
                 "公允价值变动收益", "营业总成本", "营业成本", "经营活动产生的现金流量净额",
                 "非经常性损益合计"],
                context=0, max_hits=45
            ))
        h1 = find_file(code, "半年度报告")
        if h1:
            txt = h1.read_text(encoding="utf-8")
            out.append(f"\n### [H1] {h1.name} (存货分类 / 研发投入)")
            # Find inventory classification table ("发出商品" / "库存商品" / "存货跌价准备")
            out.append("--- H1 存货/发出商品 ---")
            for m in re.finditer(r"发出商品", txt):
                s = max(0, m.start() - 350)
                e = min(len(txt), m.end() + 500)
                snippet = txt[s:e]
                if "原材料" in snippet or "库存商品" in snippet or "跌价准备" in snippet:
                    out.append(snippet)
                    break
            out.append("--- H1 研发投入/资本化 ---")
            for m in re.finditer(r"研发投入资本化|资本化研发投入|研发支出合计|费用化研发投入", txt):
                s = max(0, m.start() - 200)
                e = min(len(txt), m.end() + 450)
                snippet = txt[s:e]
                if "%" in snippet or "合计" in snippet:
                    out.append(snippet)
                    break
    report_path = Path(__file__).resolve().parent / "raw_pdf_audit_dump.txt"
    report_path.write_text("\n".join(out), encoding="utf-8")
    print(f"Wrote {report_path} ({len(report_path.read_text(encoding='utf-8'))} chars)")

if __name__ == "__main__":
    main()
