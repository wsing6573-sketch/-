#!/usr/bin/env python3
"""Comprehensive golden-footnote & MD&A extractor for 华峰测控 (688200.SH) and 珂玛科技 (301611.SZ)."""
import re
from pathlib import Path

EXT = Path("/Users/xing/Projects/行业与个股研究/01_半导体与电子/半导体设备与材料/verification/extracted_filings")
OUT_DIR = Path("/Users/xing/Projects/行业与个股研究/01_半导体与电子/半导体设备与材料/verification/top5_wind")

def find_all_hits(txt: str, patterns: list[str], before: int = 120, after: int = 2400, max_hits: int = 4) -> str:
    # Build page index
    page_pos = [(m.start(), m.group(1)) for m in re.finditer(r"=== PAGE (\d+) ===", txt)]
    def get_page(pos: int) -> str:
        p = "1"
        for s, num in page_pos:
            if s <= pos:
                p = num
            else:
                break
        return p

    chunks = []
    seen_ranges = []
    for pat in patterns:
        count = 0
        for m in re.finditer(pat, txt):
            start = max(0, m.start() - before)
            end = min(len(txt), m.end() + after)
            # avoid heavy overlap
            if any(abs(start - s) < 600 for s, _ in seen_ranges):
                continue
            seen_ranges.append((start, end))
            chunks.append(f"[PAGE ~{get_page(m.start())} | MATCH: {pat}]\n{txt[start:end]}")
            count += 1
            if count >= max_hits:
                break
    return "\n\n---\n\n".join(chunks) if chunks else "_NO_MATCH_"

def extract_company(label: str, files: dict[str, Path], section_map: list[tuple[str, list[str], int, int, int]], out_name: str):
    parts = [f"# {label} 官方 PDF 附注穿透审计提取底稿\n"]
    for doc_name, path in files.items():
        txt = path.read_text(encoding="utf-8")
        parts.append(f"\n\n======================================================\n## FILE: {doc_name} ({len(txt)} chars)\n======================================================")
        for title, pats, before, after, mh in section_map:
            parts.append(f"\n### [{doc_name}] {title}\n" + find_all_hits(txt, pats, before, after, mh))
    out_path = OUT_DIR / out_name
    out_path.write_text("\n".join(parts), encoding="utf-8")
    print(f"Wrote {out_path} ({out_path.stat().st_size} bytes)")

def main():
    huafeng_files = {
        "2026H1": EXT / "2026-08-31-688200.SH-华峰测控-688200华峰测控2026年半年度报告.txt",
        "2025AR": EXT / "2026-04-29-688200.SH-华峰测控-688200华峰测控2025年度报告.txt",
    }
    huafeng_sections = [
        ("1. 非经常性损益项目和金额", [r"非经常性损益项目和金额", r"非经常性损益"], 100, 1800, 3),
        ("2. 可转债/向不特定对象发行可转换公司债券/应付债券", [r"应付债券", r"转股价格", r"可转换公司债券"], 150, 2600, 4),
        ("3. 股本变动/资本公积转增/定增/股权激励", [r"转增股本", r"股份变动情况", r"股权激励", r"限制性股票", r"授予价格"], 150, 2400, 4),
        ("4. STS8600 / STS8300 / SoC / 客户进展", [r"STS8600", r"8600", r"STS8300"], 150, 1200, 5),
        ("5. 主要控股参股公司分析", [r"主要控股参股公司分析", r"在子公司中的权益", r"天津华峰", r"华峰芯源", r"华峰美国|AccoTEST"], 150, 2600, 4),
        ("6. 存货分类与跌价准备", [r"存货分类", r"存货跌价准备"], 100, 2600, 3),
        ("7. 应收账款按账龄披露与坏账准备", [r"按账龄披露", r"应收账款账龄", r"按坏账计提方法分类披露"], 100, 2600, 3),
        ("8. 广义现金/交易性金融资产/其他非流动金融资产/受限资产", [r"交易性金融资产", r"其他非流动金融资产", r"所有权或使用权受到限制", r"货币资金"], 100, 2000, 3),
        ("9. 研发投入/开发支出/资产减值/信用减值", [r"研发投入合计", r"开发支出", r"信用减值损失", r"资产减值损失"], 100, 1800, 3),
        ("10. 主营业务分产品/分地区/合同负债/预付款项", [r"主营业务分行业、分产品", r"分产品", r"合同负债", r"其他非流动资产"], 100, 2400, 3),
        ("11. 增减持/回购/分红/质押", [r"减持", r"增持", r"股份回购", r"利润分配"], 100, 1600, 3),
    ]
    extract_company("华峰测控 (688200.SH)", huafeng_files, huafeng_sections, "huafeng_pdf_audit.txt")

    kema_files = {
        "2026H1": EXT / "2026-08-20-301611.SZ-珂玛科技-珂玛科技2026年半年度报告.txt",
        "2025AR": EXT / "2026-04-28-301611.SZ-珂玛科技-珂玛科技2025年年度报告.txt",
    }
    kema_sections = [
        ("1. 主营业务分产品/分行业/毛利率变动原因", [r"营业收入构成", r"占公司营业收入或营业利润10%以上", r"营业成本构成", r"毛利率"], 150, 2800, 4),
        ("2. 陶瓷加热器/静电卡盘/ESC/产品进展", [r"静电卡盘", r"陶瓷加热器", r"ESC", r"功能・模块|模块产品|功能模块"], 150, 1400, 5),
        ("3. 珂玛转债/应付债券/募投项目", [r"应付债券", r"珂玛转债", r"转股价格", r"向不特定对象发行可转换"], 150, 2600, 4),
        ("4. 主要控股参股公司分析/子公司盈利/商誉/沈阳晶润/苏州", [r"主要控股参股公司分析", r"商誉", r"晶润", r"半导体设备部件"], 150, 2600, 4),
        ("5. 存货分类与跌价准备", [r"存货分类", r"存货跌价准备"], 100, 2600, 3),
        ("6. 应收账款按账龄披露与坏账准备", [r"按账龄披露", r"按坏账计提方法分类披露"], 100, 2600, 3),
        ("7. 固定资产/折旧/在建工程/转固", [r"固定资产情况", r"本期计提", r"折旧", r"重大在建工程"], 100, 2600, 4),
        ("8. 广义现金/交易性金融资产/有息负债/短期借款/长期借款", [r"货币资金", r"交易性金融资产", r"短期借款", r"长期借款", r"一年内到期的非流动负债"], 100, 2000, 3),
        ("9. 研发投入/开发支出/资产减值/信用减值", [r"研发投入", r"开发支出", r"信用减值损失", r"资产减值损失"], 100, 1800, 3),
        ("10. 股东/解禁/限售/股权激励/增减持/质押", [r"限售股份变动", r"解除限售", r"股权激励", r"质押"], 150, 2200, 4),
    ]
    extract_company("珂玛科技 (301611.SZ)", kema_files, kema_sections, "kema_pdf_audit.txt")

if __name__ == "__main__":
    main()
