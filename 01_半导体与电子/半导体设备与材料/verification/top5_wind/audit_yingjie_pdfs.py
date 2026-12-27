#!/usr/bin/env python3
"""Extract the 4 Golden Footnote Pages + segment breakdown from Yingjie Electric 2025AR, 2026H1, 2026Q3."""
import re
from pathlib import Path

EXT = Path("/Users/xing/Projects/行业与个股研究/01_半导体与电子/半导体设备与材料/verification/extracted_filings")
OUT = Path("/Users/xing/Projects/行业与个股研究/01_半导体与电子/半导体设备与材料/verification/top5_wind/yingjie_pdf_audit.txt")

FILES = {
    "2025AR": EXT / "2026-04-28-300820.SZ-英杰电气-英杰电气2025年年度报告.txt",
    "2026H1": EXT / "2026-08-28-300820.SZ-英杰电气-英杰电气2026年半年度报告.txt",
    "2026Q3": EXT / "2026-10-28-300820.SZ-英杰电气-英杰电气2026年三季度报告.txt",
}


def find_snippets(txt: str, patterns: list[str], window: int = 2600, max_hits: int = 2) -> list[str]:
    hits = []
    for pat in patterns:
        for m in re.finditer(pat, txt):
            start = max(0, m.start() - 200)
            end = min(len(txt), m.end() + window)
            hits.append(f"[MATCH: {pat}]\n" + txt[start:end])
            if len(hits) >= max_hits:
                return hits
    return hits


def main():
    out = ["# 英杰电气（300820.SZ）官方 PDF 附注 4 黄金页穿透审计底稿\n"]
    # 1. Full 2026Q3 (it's short!)
    q3 = FILES["2026Q3"].read_text(encoding="utf-8")
    out.append("## 一、2026 三季报全文关键摘要（资产减值、信用减值、现金流、非经、股东）\n" + q3[:18000])

    # 2. 2026H1 & 2025AR targeted golden pages
    for label in ["2026H1", "2025AR"]:
        txt = FILES[label].read_text(encoding="utf-8")
        out.append(f"\n========================================\n## 二、{label} 穿透提取\n========================================")
        sections = [
            ("1. 分行业/分产品营业收入与毛利率", [r"营业收入构成", r"占公司营业收入或营业利润10%以上", r"光伏.*半导体"], 3500, 2),
            ("2. 主要控股参股公司分析", [r"主要控股参股公司分析", r"英杰晨晖", r"蔚宇电气"], 3500, 3),
            ("3. 存货分类与跌价准备（附注）", [r"存货分类", r"发出商品.*跌价准备", r"存货跌价准备"], 3500, 2),
            ("4. 应收账款按账龄披露（附注）", [r"按账龄披露", r"1年以内.*1至2年"], 3000, 2),
            ("5. 合同负债与信用/资产减值损失", [r"信用减值损失", r"资产减值损失", r"合同负债"], 2600, 3),
            ("6. 研发投入资本化与开发支出", [r"研发投入情况", r"资本化研发投入", r"开发支出"], 2400, 2),
            ("7. 股权激励/增减持/回购/分红", [r"股权激励", r"限制性股票", r"股份回购"], 2600, 2),
        ]
        for title, pats, win, mh in sections:
            out.append(f"\n### [{label}] {title}")
            snips = find_snippets(txt, pats, window=win, max_hits=mh)
            out.extend(snips if snips else ["_NO_MATCH_"])

    OUT.write_text("\n\n".join(out), encoding="utf-8")
    print(f"Wrote {OUT} ({OUT.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
