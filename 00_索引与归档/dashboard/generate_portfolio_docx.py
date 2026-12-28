#!/usr/bin/env python3
"""
generate_portfolio_docx.py — 生成机构级 Word 投研组合报告
输出：00_索引与归档/20261228_顶级买方实战组合构建与全库43家横比报告.docx
数据源：00_索引与归档/dashboard/generated/portfolio_snapshot.json（单一事实源）
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, List, Optional

from docx import Document
from docx.enum.section import WD_ORIENT
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Cm, Pt, RGBColor

ROOT = Path("/Users/xing/Projects/行业与个股研究")
SNAPSHOT_PATH = ROOT / "00_索引与归档/dashboard/generated/portfolio_snapshot.json"
OUT_DOCX = ROOT / "00_索引与归档/20261228_顶级买方实战组合构建与全库43家横比报告.docx"

# 配色方案（机构投研经典深海军蓝）
NAVY_HEX = "1B365D"
BLUE_SUB_HEX = "2C5282"
STRIPE_HEX = "F2F6FA"
CALLOUT_BG_HEX = "EEF4FB"
WARN_BG_HEX = "FFF7ED"
WARN_BORDER_HEX = "C05621"
BORDER_HEX = "CBD5E1"
MUTED_HEX = "64748B"

NAVY = RGBColor(0x1B, 0x36, 0x5D)
BLUE_SUB = RGBColor(0x2C, 0x52, 0x82)
DARK_TEXT = RGBColor(0x1E, 0x29, 0x3B)
MUTED = RGBColor(0x64, 0x74, 0x8B)
GREEN = RGBColor(0x15, 0x80, 0x3D)
AMBER = RGBColor(0xB4, 0x53, 0x09)
RED = RGBColor(0xB9, 0x1C, 0x1C)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)

CN_FONT = "PingFang SC"


def set_run_font(run, name: str = CN_FONT, size_pt: float = 9.5, bold: bool = False, color: RGBColor = DARK_TEXT):
    run.font.name = name
    run.font.size = Pt(size_pt)
    run.bold = bold
    run.font.color.rgb = color
    rPr = run._r.get_or_add_rPr()
    rFonts = rPr.find(qn("w:rFonts"))
    if rFonts is None:
        rFonts = OxmlElement("w:rFonts")
        rPr.insert(0, rFonts)
    rFonts.set(qn("w:ascii"), name)
    rFonts.set(qn("w:hAnsi"), name)
    rFonts.set(qn("w:eastAsia"), name)
    rFonts.set(qn("w:cs"), name)


def shade_cell(cell, fill_hex: str):
    tcPr = cell._tc.get_or_add_tcPr()
    for child in list(tcPr):
        if child.tag == qn("w:shd"):
            tcPr.remove(child)
    tcPr.append(parse_xml(f'<w:shd {nsdecls("w")} w:fill="{fill_hex}"/>'))


def set_cell_margins(cell, top=60, bottom=60, left=80, right=80):
    tcPr = cell._tc.get_or_add_tcPr()
    tcMar = tcPr.find(qn("w:tcMar"))
    if tcMar is not None:
        tcPr.remove(tcMar)
    tcMar = OxmlElement("w:tcMar")
    for side, val in (("top", top), ("bottom", bottom), ("left", left), ("right", right)):
        node = OxmlElement(f"w:{side}")
        node.set(qn("w:w"), str(val))
        node.set(qn("w:type"), "dxa")
        tcMar.append(node)
    tcPr.append(tcMar)


def set_table_borders(table, border_color: str = BORDER_HEX):
    tblPr = table._tbl.tblPr
    for child in list(tblPr):
        if child.tag == qn("w:tblBorders"):
            tblPr.remove(child)
    borders = parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        f'  <w:top w:val="single" w:sz="8" w:space="0" w:color="{NAVY_HEX}"/>'
        f'  <w:bottom w:val="single" w:sz="8" w:space="0" w:color="{NAVY_HEX}"/>'
        f'  <w:insideH w:val="single" w:sz="4" w:space="0" w:color="{border_color}"/>'
        f'  <w:left w:val="none"/>'
        f'  <w:right w:val="none"/>'
        f'  <w:insideV w:val="none"/>'
        f'</w:tblBorders>'
    )
    tblPr.append(borders)


def add_page_number_field(paragraph):
    run = paragraph.add_run("第 ")
    set_run_font(run, size_pt=8, color=MUTED)
    fld1 = parse_xml(f'<w:fldSimple {nsdecls("w")} w:instr="PAGE"/>')
    paragraph._p.append(fld1)
    run2 = paragraph.add_run(" 页 / 共 ")
    set_run_font(run2, size_pt=8, color=MUTED)
    fld2 = parse_xml(f'<w:fldSimple {nsdecls("w")} w:instr="NUMPAGES"/>')
    paragraph._p.append(fld2)
    run3 = paragraph.add_run(" 页")
    set_run_font(run3, size_pt=8, color=MUTED)


def add_h1(doc: Document, text: str):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(14)
    p.paragraph_format.space_after = Pt(6)
    p.paragraph_format.keep_with_next = True
    pBdr = parse_xml(
        f'<w:pBdr {nsdecls("w")}>'
        f'  <w:bottom w:val="single" w:sz="12" w:space="3" w:color="{NAVY_HEX}"/>'
        f'</w:pBdr>'
    )
    p._p.get_or_add_pPr().append(pBdr)
    r = p.add_run(text)
    set_run_font(r, size_pt=13.5, bold=True, color=NAVY)
    return p


def add_h2(doc: Document, text: str):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(10)
    p.paragraph_format.space_after = Pt(4)
    p.paragraph_format.keep_with_next = True
    r = p.add_run(text)
    set_run_font(r, size_pt=11, bold=True, color=BLUE_SUB)
    return p


def add_body(doc: Document, text: str, space_after: float = 5, bold_prefix: Optional[str] = None):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(space_after)
    p.paragraph_format.line_spacing = 1.25
    if bold_prefix:
        rb = p.add_run(bold_prefix)
        set_run_font(rb, size_pt=9.5, bold=True, color=DARK_TEXT)
    r = p.add_run(text)
    set_run_font(r, size_pt=9.5, color=DARK_TEXT)
    return p


def add_callout(doc: Document, title: str, lines: List[str], bg_hex: str = CALLOUT_BG_HEX, border_hex: str = NAVY_HEX):
    tbl = doc.add_table(rows=1, cols=1)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    tbl.autofit = False
    cell = tbl.cell(0, 0)
    cell.width = Cm(18.0)
    shade_cell(cell, bg_hex)
    set_cell_margins(cell, top=110, bottom=110, left=160, right=140)
    tcPr = cell._tc.get_or_add_tcPr()
    tcBorders = parse_xml(
        f'<w:tcBorders {nsdecls("w")}>'
        f'  <w:left w:val="single" w:sz="24" w:space="0" w:color="{border_hex}"/>'
        f'  <w:top w:val="none"/><w:right w:val="none"/><w:bottom w:val="none"/>'
        f'</w:tcBorders>'
    )
    tcPr.append(tcBorders)
    p = cell.paragraphs[0]
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(3)
    rt = p.add_run(title)
    set_run_font(rt, size_pt=9.8, bold=True, color=NAVY if border_hex == NAVY_HEX else RGBColor(0x9A, 0x34, 0x12))
    for i, line in enumerate(lines):
        pl = cell.add_paragraph()
        pl.paragraph_format.space_before = Pt(1)
        pl.paragraph_format.space_after = Pt(1 if i < len(lines) - 1 else 0)
        pl.paragraph_format.line_spacing = 1.22
        rl = pl.add_run(line)
        set_run_font(rl, size_pt=9.0, color=DARK_TEXT)
    spacer = doc.add_paragraph()
    spacer.paragraph_format.space_before = Pt(0)
    spacer.paragraph_format.space_after = Pt(4)


def add_styled_table(
    doc: Document,
    headers: List[str],
    rows: List[List[str]],
    col_widths_cm: List[float],
    aligns: Optional[List[Any]] = None,
    font_size: float = 8.4,
    header_font_size: float = 8.5,
    cell_color_fn=None,
):
    tbl = doc.add_table(rows=len(rows) + 1, cols=len(headers))
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    tbl.autofit = False
    set_table_borders(tbl)

    # Set tblGrid widths explicitly for reliable Word/LibreOffice rendering
    tblGrid = tbl._tbl.tblGrid
    for child in list(tblGrid):
        tblGrid.remove(child)
    for w_cm in col_widths_cm:
        gridCol = OxmlElement("w:gridCol")
        gridCol.set(qn("w:w"), str(int(w_cm * 567)))
        tblGrid.append(gridCol)

    # Repeat header row on page break
    hdr_tr = tbl.rows[0]._tr
    hdr_trPr = hdr_tr.get_or_add_trPr()
    hdr_trPr.append(OxmlElement("w:tblHeader"))
    hdr_trPr.append(OxmlElement("w:cantSplit"))

    for ci, h in enumerate(headers):
        cell = tbl.cell(0, ci)
        cell.width = Cm(col_widths_cm[ci])
        cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        shade_cell(cell, NAVY_HEX)
        set_cell_margins(cell, top=80, bottom=80, left=65, right=65)
        p = cell.paragraphs[0]
        p.paragraph_format.space_before = Pt(0)
        p.paragraph_format.space_after = Pt(0)
        p.alignment = aligns[ci] if aligns else WD_ALIGN_PARAGRAPH.CENTER
        r = p.add_run(h)
        set_run_font(r, size_pt=header_font_size, bold=True, color=WHITE)

    for ri, row in enumerate(rows):
        tr = tbl.rows[ri + 1]._tr
        trPr = tr.get_or_add_trPr()
        trPr.append(OxmlElement("w:cantSplit"))
        bg = STRIPE_HEX if ri % 2 == 1 else "FFFFFF"
        for ci, val in enumerate(row):
            cell = tbl.cell(ri + 1, ci)
            cell.width = Cm(col_widths_cm[ci])
            cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            shade_cell(cell, bg)
            set_cell_margins(cell, top=55, bottom=55, left=60, right=60)
            p = cell.paragraphs[0]
            p.paragraph_format.space_before = Pt(0)
            p.paragraph_format.space_after = Pt(0)
            p.paragraph_format.line_spacing = 1.15
            p.alignment = aligns[ci] if aligns else WD_ALIGN_PARAGRAPH.LEFT
            color, bold = DARK_TEXT, False
            if cell_color_fn:
                color, bold = cell_color_fn(ri, ci, val)
            r = p.add_run(val)
            set_run_font(r, size_pt=font_size, bold=bold, color=color)

    sp = doc.add_paragraph()
    sp.paragraph_format.space_before = Pt(0)
    sp.paragraph_format.space_after = Pt(4)
    return tbl


def fmt_cur(val: Optional[float], cur: str = "CNY") -> str:
    if val is None:
        return "UNVERIFIABLE"
    sym = "HK$" if cur == "HKD" else ("$" if cur == "USD" else "¥")
    return f"{sym}{val:.2f}"


def fmt_pct(val: Optional[float], plus: bool = True) -> str:
    if val is None:
        return "—"
    return f"{val:+.1f}%" if plus else f"{val:.1f}%"


def main():
    snap = json.loads(SNAPSHOT_PATH.read_text(encoding="utf-8"))
    stocks = snap["stocks"]
    sectors_map = {s["id"]: s["name"] for s in snap["sectors"]}

    doc = Document()
    # Set Normal style font
    normal_style = doc.styles["Normal"]
    normal_style.font.name = CN_FONT
    normal_style.font.size = Pt(9.5)

    # Page setup: A4 Portrait, narrow clean margins
    sec = doc.sections[0]
    sec.orientation = WD_ORIENT.PORTRAIT
    sec.page_width = Cm(21.0)
    sec.page_height = Cm(29.7)
    sec.top_margin = Cm(1.6)
    sec.bottom_margin = Cm(1.6)
    sec.left_margin = Cm(1.5)
    sec.right_margin = Cm(1.5)
    sec.different_first_page_header_footer = True

    # Header / Footer (pages 2+)
    hp = sec.header.paragraphs[0]
    hp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    hr = hp.add_run("行业与个股研究 · 顶级买方实战组合构建与全库 43 家横比报告（2026-12-28）")
    set_run_font(hr, size_pt=7.8, color=MUTED)

    fp = sec.footer.paragraphs[0]
    fp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    add_page_number_field(fp)

    # First page footer
    ffp = sec.first_page_footer.paragraphs[0]
    ffp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    ffr = ffp.add_run("内部投研决策备忘录 · 单一事实源：canonical_registry.yaml · 严禁编造缺失数据")
    set_run_font(ffr, size_pt=7.8, color=MUTED)

    # =========================================================================
    # COVER / TITLE BANNER (Compact executive top banner on page 1)
    # =========================================================================
    banner = doc.add_table(rows=1, cols=1)
    banner.alignment = WD_TABLE_ALIGNMENT.CENTER
    banner.autofit = False
    bc = banner.cell(0, 0)
    bc.width = Cm(18.0)
    shade_cell(bc, NAVY_HEX)
    set_cell_margins(bc, top=220, bottom=200, left=260, right=260)

    bp0 = bc.paragraphs[0]
    bp0.paragraph_format.space_after = Pt(4)
    r0 = bp0.add_run("买方实战投研决策报告 ｜ PORTFOLIO CONSTRUCTION & CROSS-SECTOR AUDIT")
    set_run_font(r0, size_pt=8.5, bold=True, color=RGBColor(0xBF, 0xDB, 0xFE))

    bp1 = bc.add_paragraph()
    bp1.paragraph_format.space_after = Pt(6)
    r1 = bp1.add_run("顶级买方实战组合构建与全库 43 家横比报告")
    set_run_font(r1, size_pt=19, bold=True, color=WHITE)

    bp2 = bc.add_paragraph()
    bp2.paragraph_format.space_after = Pt(0)
    r2 = bp2.add_run(
        "基准日期：2026-12-28　｜　覆盖标的：8 大板块 / 43 家（含 2 家 T4 排雷隔离样本）　｜　"
        "核心配置：62% 四引擎实盘目标仓位 + 38% 现金与蹲坑弹药"
    )
    set_run_font(r2, size_pt=9.0, color=RGBColor(0xE2, 0xE8, 0xF0))

    sp = doc.add_paragraph()
    sp.paragraph_format.space_after = Pt(6)

    # Executive Summary Callout
    add_callout(
        doc,
        "一页纸核心决策摘要（Executive Summary）",
        [
            "• 目标仓位架构：权益目标仓位 62%（四大独立收益引擎）+ 现金与机动弹药 38%（20% 永久安全垫 + 18% 黄金蹲坑预备金）。",
            "• 较原「核心 8 席（80%）」的三大实质升级：① 账户级静态距底回撤由 -12.3% 压降至 -9.2%；② 顺周期+券商贝塔敞口由 46% 压降至 30%；③ 未完成官方 PDF 附注穿透（0/3）的首日风险暴露由 34% 严控至 11%（半仓上限）。",
            "• 今日最大遗珠：英杰电气（300820.SZ，L3 · v2.0，PDF 3/3）入库即登顶全库「距建仓价最近」第 1 名（现价 ¥50.42 较 12% IRR 买价上限 ¥54.26 折价 -7.1%，中性 5 年年化复合回报率 +13.6%）。",
            "• 最新穿透排雷：海通发展（603162.SH）完成 L3 · v2.0 PDF 附注穿透，揭出长期应付款藏 7.07 亿元船舶售后回租租赁款（真实广义净负债升至 14.75 亿元、近翻倍，船舶受限 21.38 亿元），维持 T3 观望（0%）。",
        ],
    )

    # =========================================================================
    # CHAPTER 1: 62% 四引擎实战组合构建
    # =========================================================================
    add_h1(doc, "一、当下实盘组合构建方案（62% 四引擎目标仓位 + 38% 现金弹药）")
    add_body(
        doc,
        "本方案遵循顶级买方投资经理“先验真、再刷新价格、最后分批建仓”的三步纪律。涉及 2026-12-18 / 12-22 滞后行情的紫金矿业、广发证券、九洲药业，实盘下单前须先刷新当日收盘价与 20 日均线（MA20）；未补齐官方 PDF 附注穿透（0/3）的标的，首日严格限制在半仓上限。",
    )

    p_headers = ["收益引擎", "标的（代码）", "目标仓位", "今日可执行*", "PDF 验真", "核心角色与入场纪律"]
    p_rows = [
        ["A. 全球硬资产 (22%)", "紫金矿业 (601899.SH)", "8%", "6% (刷价)", "2/3", "铜金全球压舱石，市净率(PB) 5年分位 18.6%"],
        ["", "云铝股份 (000807.SZ)", "8%", "8%", "3/3 ✓", "估值已破建仓价 (-0.6%)，高息电解铝底仓"],
        ["", "金诚信 (603979.SH)", "6%", "6%", "3/3 ✓", "盈亏比 14.58x、幂律 +22.9%/年，紧贴前低铁底"],
        ["B. 低波现金牛 (22%)", "中国财险 (02328.HK)", "8%", "4% (限半仓)", "0/3", "含息 +12.8%/年；补齐 PDF 穿透后再加至 8%"],
        ["", "广发证券 (01776.HK)", "8%", "4% (限半仓)", "0/3", "距底仅 -3.6%，压测股息 4.53%；补 PDF 后加满"],
        ["", "思维列控 (603508.SH)", "6%", "6%", "3/3 ✓", "L3 · v2.0 已穿透，轨交维保高息现金牛"],
        ["C. 低相关防御 (10%)", "九洲药业 (603456.SH)", "4%", "2%~4% (刷价)", "v1.0", "全库唯一跌破建仓价 (-1.8%) 的医药现金牛"],
        ["", "潍柴动力 (000338.SZ)", "6%", "3% (限半仓)", "0/3", "含息 +12.7%/年 + 数据中心(AIDC)柴发期权"],
        ["D. 硬科技矛头 (8%)", "英杰电气 (300820.SZ)", "4%", "4% (分2笔)", "3/3 ✓", "半导体 11 家唯一跌穿 12% 线 (-7.1%, IRR +13.6%)"],
        ["", "炬芯科技 (688049.SH)", "4%", "2% (留2%)", "3/3 ✓", "端侧 AI 最高赔率 (+27.6%/年)，等 ¥41.50 加满"],
        ["现金弹药 (38%)", "永久安全垫", "20%", "保留", "—", "应对极端黑天鹅，原则上不动用"],
        ["", "黄金蹲坑预备金", "18%", "保留", "—", "专盯洛钼/瑞芯微/晶晨/圣邦/菲利华/乐鑫到价触发"],
    ]

    def p_color(ri, ci, val):
        if ci == 2 and ri in (10, 11):
            return NAVY, True
        if ci == 4:
            if "3/3" in val:
                return GREEN, True
            if "0/3" in val:
                return RED, True
            if "2/3" in val:
                return AMBER, True
        if ci == 3 and "限半仓" in val:
            return AMBER, True
        if ci == 0 and val:
            return NAVY, True
        return DARK_TEXT, False

    add_styled_table(
        doc,
        p_headers,
        p_rows,
        [3.1, 3.3, 1.5, 2.2, 1.6, 6.3],
        [
            WD_ALIGN_PARAGRAPH.LEFT,
            WD_ALIGN_PARAGRAPH.LEFT,
            WD_ALIGN_PARAGRAPH.CENTER,
            WD_ALIGN_PARAGRAPH.CENTER,
            WD_ALIGN_PARAGRAPH.CENTER,
            WD_ALIGN_PARAGRAPH.LEFT,
        ],
        font_size=8.2,
        cell_color_fn=p_color,
    )

    p_note = doc.add_paragraph()
    p_note.paragraph_format.space_after = Pt(6)
    rn = p_note.add_run("注：今日立即可动用的已验真权益仓位约 36%~38%（不含半仓限制预留与待补 PDF 额度）；待广发、财险、潍柴补齐 PDF 附注穿透且无隐藏雷后，解锁至满额 62%。")
    set_run_font(rn, size_pt=8.2, color=MUTED)

    # =========================================================================
    # CHAPTER 2: 组合进化对比、五维评价框架与动态切换铁律
    # =========================================================================
    add_h1(doc, "二、组合进化对比与“五维打分”评价框架")

    c_headers = ["核心评价维度", "原「核心 8 席」(80% 仓位)", "本方案四引擎组合 (62% 仓位)", "实质改进与风控意义"]
    c_rows = [
        ["账户级静态距底回撤", "-12.3%", "-9.2%（极端口径 -11.1%）*", "下行保护显著变厚，极端回撤可承受"],
        ["顺周期 + 券商贝塔占比", "46%（占权益 57.5%）", "30%（占权益 48.4%）", "降低通胀/流动性同向宏观因子共振回撤"],
        ["硬科技 + 医药独立引擎", "6%（仅炬芯；医药 0%）", "12%（英杰4%+炬芯4%+九洲4%）", "补齐低相关医药防御与半导体国产替代弹性"],
        ["未验真 (PDF 0/3) 暴露", "34%（占目标仓位 42.5%）", "首日严控在 11%（半仓上限）", "杜绝再出现“海通发展式”隐藏负债突袭"],
    ]
    add_styled_table(
        doc,
        c_headers,
        c_rows,
        [3.6, 3.8, 4.4, 6.2],
        [WD_ALIGN_PARAGRAPH.LEFT, WD_ALIGN_PARAGRAPH.CENTER, WD_ALIGN_PARAGRAPH.CENTER, WD_ALIGN_PARAGRAPH.LEFT],
        font_size=8.4,
        cell_color_fn=lambda ri, ci, val: (GREEN, True) if ci == 2 else (DARK_TEXT, False),
    )
    add_body(
        doc,
        "* 口径说明：英杰电气常规按 2031E 保守终局 ¥43.20（-14.3%）计入，账户级静态距底回撤为 -9.2%；即使极严苛地按“去概念化纯工业底盘 ¥18.13（-64.0%）”计入，账户级静态距底回撤亦仅 -11.1%。",
        space_after=6,
    )

    add_h2(doc, "组合持续体检：五维打分尺子")
    f_headers = ["评价维度", "现有 8 席痛点", "顶级买方及格线", "动态调仓触发动作"]
    f_rows = [
        ["1. 验真完备度", "仅 57.5% 仓位完成 L3", "≥ 90% 仓位完成 PDF 3/3", "未穿透标的单票严控半仓，验真无雷后解锁"],
        ["2. 行情时效一致性", "紫金/广发滞后 9 天", "全仓滞后 ≤ 3 天", "实盘下单前必重刷当日收盘价与 MA20"],
        ["3. 预期回报 / 距底回撤", "静态距底 -12.3%", "账户级距底 ≤ -15%", "保留 20% 永久现金缓冲应对系统性黑天鹅"],
        ["4. 宏观因子独立性", "顺周期+贝塔占权益 57.5%", "单一宏观因子 ≤ 45%~50%", "配置九洲药业等非顺周期现金牛对冲"],
        ["5. 赔率不对称来源", "科技弹性过于集中小盘", "≥ 2 个独立成长阿尔法", "英杰电气 + 炬芯科技组成双科技矛头"],
    ]
    add_styled_table(
        doc,
        f_headers,
        f_rows,
        [3.3, 3.8, 3.8, 7.1],
        [WD_ALIGN_PARAGRAPH.LEFT, WD_ALIGN_PARAGRAPH.LEFT, WD_ALIGN_PARAGRAPH.CENTER, WD_ALIGN_PARAGRAPH.LEFT],
        font_size=8.3,
    )

    add_callout(
        doc,
        "组合动态切换 3 条铁律",
        [
            "1. 验真加仓开关：广发证券、中国财险、潍柴动力补齐官方 PDF 完成“附注 4 黄金页”穿透且无重大隐藏雷后，立即由半仓解锁至目标全仓。",
            "2. 蹲坑触发替换：18% 蹲坑弹药被触发（如圣邦 ¥57.5、乐鑫 ¥125、菲利华 ¥49.82、洛钼 ¥11.51、华峰测控 ¥154.8）时，直接用现金吃进，绝不卖出主升浪赢家去补亏损仓。",
            "3. 绝对禁区：严守 0% 碰 T4 隔离黑名单（铜陵有色、纳芯微）以及中性 5 年年化复合回报率（IRR）< 5% 的高估透支标的。",
        ],
        bg_hex=WARN_BG_HEX,
        border_hex=WARN_BORDER_HEX,
    )

    # =========================================================================
    # CHAPTER 3: 最值得等待的“黄金蹲坑名单”
    # =========================================================================
    add_h1(doc, "三、最值得等待的“黄金蹲坑名单”（按回调概率 × 质地确定性分层）")
    add_h2(doc, "第一梯队：一脚踩在门边（回撤 6% ~ 20% 即可重手出击 · 7 家）")
    w1_headers = ["标的（代码）", "现价 → 主建仓价", "需回撤", "验真", "核心护城河与 2031E 赔率亮点"]
    w1_rows = [
        ["炬芯科技 (688049.SH)", "¥44.10 → ¥41.50", "-5.9%", "v2.0", "端侧低功耗 AI 音频龙头；幂律 +27.6%/年、乐观 +238.6%"],
        ["晶晨股份 (688099.SH)", "¥83.33 → ¥78.00", "-6.4%", "v2.0", "端侧多媒体芯片(SoC)全球稳健龙头；幂律 +14.5%/年"],
        ["洛阳钼业 (603993.SH)", "¥12.53 → ¥11.51", "-8.1%", "v2.0", "资源端最强右侧弹性矛头(82分)；含息 +13.8%/年、乐观 +111.5%"],
        ["瑞芯微 (603893.SH)", "¥213.21 → ¥195.00", "-8.5%", "v2.0", "国产端侧高算力芯片核心卡位；赔率比 6.52x"],
        ["圣邦股份 (300661.SZ)", "¥66.13 → ¥57.50", "-13.0%", "v2.0", "模拟集成电路(IC)赛道标杆(74.5分)；乐观 +99.6%"],
        ["菲利华 (300395.SZ)", "¥58.89 → ¥49.82*", "-15.4%", "v2.1", "半导体石英+军工+AI 石英布三重壁垒；乐观 +178.5%（*12%线 ¥56.86）"],
        ["乐鑫科技 (688018.SH)", "¥156.30 → ¥125.00", "-20.0%", "v2.0", "全球开发者生态护城河 Wi-Fi 微控制器龙头；幂律 +16.6%/年"],
    ]
    add_styled_table(
        doc,
        w1_headers,
        w1_rows,
        [3.4, 3.2, 1.5, 1.3, 8.6],
        [WD_ALIGN_PARAGRAPH.LEFT, WD_ALIGN_PARAGRAPH.CENTER, WD_ALIGN_PARAGRAPH.CENTER, WD_ALIGN_PARAGRAPH.CENTER, WD_ALIGN_PARAGRAPH.LEFT],
        font_size=8.3,
        cell_color_fn=lambda ri, ci, val: (AMBER, True) if ci == 2 else ((GREEN, True) if ci == 3 else (DARK_TEXT, False)),
    )

    add_h2(doc, "第二梯队：半导体设备/材料“皇冠明珠”（设闹钟等黑天鹅深蹲 -30% ~ -35% · 3 家）")
    w2_headers = ["标的（代码）", "现价 → 主建仓价", "需回撤", "验真", "值得设闹钟等深蹲的原因"]
    w2_rows = [
        ["华峰测控 (688200.SH)", "¥220.74 → ¥154.80", "-29.9%", "v2.0", "模拟测试机盈利皇冠+厚实股权投资池；跌到位白拿 STS8600 期权"],
        ["鼎龙股份 (300054.SZ)", "¥56.35 → ¥38.77", "-31.2%", "v2.1", "国产化学机械抛光(CMP)抛光垫/液平台王者；乐观 +120.8%"],
        ["安集科技 (688019.SH)", "¥212.60 → ¥139.25", "-34.5%", "v1.0", "国产 CMP 抛光液龙头；乐观 +113.6%（动手前须补 PDF 穿透）"],
    ]
    add_styled_table(
        doc,
        w2_headers,
        w2_rows,
        [3.4, 3.2, 1.5, 1.3, 8.6],
        [WD_ALIGN_PARAGRAPH.LEFT, WD_ALIGN_PARAGRAPH.CENTER, WD_ALIGN_PARAGRAPH.CENTER, WD_ALIGN_PARAGRAPH.CENTER, WD_ALIGN_PARAGRAPH.LEFT],
        font_size=8.3,
    )

    add_body(
        doc,
        "中科飞测（需跌 -60.9% 至 ¥102.90）、中国稀土（需跌 -60.4% 至 ¥16.93）、珂玛科技（需跌 -51.4% 至 ¥31.22）、长川科技（需跌 -44.9% 至 ¥97.58）、海通发展（需跌 -42.7% 至 ¥5.72）当前透支幅度过深，列为远观池即可，无需花精力死盯。",
        bold_prefix="远观池提示（不建议死盯）：",
        space_after=6,
    )

    # =========================================================================
    # CHAPTER 4: 本次新增验真与风险纠偏亮点
    # =========================================================================
    add_h1(doc, "四、最新附注穿透纠偏与数据告警核查记录（2026-12-28）")
    add_body(
        doc,
        "基于 06_交通运输与航运/drafts/ 归位的 2025 年报（252 页）、2026 半年报（209 页）、2026 三季报（13 页）官方 PDF 原文完成“附注 4 黄金页”穿透。重大纠偏：2026Q3 长期应付款（非流动）达 7.07 亿元，2026H1 附注 48 确认 100% 为船舶售后回租应付租赁款；补入后真实广义有息及租赁总负债由 18.24 亿修正为 25.32 亿，真实广义净负债由 7.68 亿修正为 14.75 亿（近翻倍），且 21.38 亿固定资产已受限用于售后回租及抵押借款。结论维持 T3 观望（0%），重仓击球区 ≤ ¥5.72。",
        bold_prefix="1. 海通发展 (603162.SH) 升级 L3 · v2.0：",
    )
    add_body(
        doc,
        "已全部写入 canonical_registry.yaml 并推送 GitHub main（fe29aa2）。其中英杰电气、华峰测控、珂玛科技、中科飞测均已完成 PDF 3/3 穿透（L3 · v2.0），仅长川科技为 v1.0（PDF 0/3，待核查 61.8 亿存货跌价风险）。英杰电气是 11 家中唯一跌穿 12% IRR 击球线的标的。",
        bold_prefix="2. 新增 5 家半导体设备材料标的正式入库（38 家 → 43 家）：",
    )
    add_body(
        doc,
        "看板 Alerts: 1 为正常的 price_date_tear（价格基准日撕裂）提示：跨度 2026-12-18 ~ 2026-12-27，共 7 家滞后最新日 >3 天——2026-12-18（广发证券、中国平安、铜陵有色、紫金矿业）、2026-12-22（九洲药业、泽璟制药）、2026-12-23（赤峰黄金）。上述数据均源自各板块最后一次 Wind 实测快照，严禁用免费源静默冒充覆盖。",
        bold_prefix="3. 看板告警 Alerts: 1 核查结论：",
        space_after=4,
    )

    # =========================================================================
    # CHAPTER 5: 全库 43 家横向对比总表（动态直出单一事实源）
    # =========================================================================
    doc.add_page_break()
    add_h1(doc, "五、全库 43 家横向对比总表（按「距建仓价最近」通排）")
    add_body(
        doc,
        "口径说明：① 离底部 = (底部锚 / 现价 − 1)，负数越接近 0 安全垫越厚；② 距建仓价 = (现价 / 主建仓价 − 1)，≤ 0% 表示已落入或低于建仓价；③ 未来空间 = (中性目标价 / 现价 − 1)；④ 数据自动直出 portfolio_snapshot.json，与网页看板 index.html 100% 同源。",
    )

    def sort_key(s: dict):
        if s.get("is_t4_blacklist"):
            return (2, 9999.0)
        l0 = (s.get("listings") or [{}])[0]
        px = l0.get("price")
        b1 = (s.get("valuation_anchor") or {}).get("buy_price_primary")
        if px is not None and b1:
            return (0, px / b1 - 1.0)
        return (1, 9999.0)

    t_headers = ["标的（代码）", "板块", "现价(日期)", "底部锚", "离底部", "建仓价", "距建仓价", "中性目标价", "未来空间", "验真"]
    t_rows = []
    row_status_tags = []

    for s in sorted(stocks, key=sort_key):
        l0 = (s.get("listings") or [{}])[0]
        va = s.get("valuation_anchor") or {}
        cur = l0.get("currency", "CNY")
        px = l0.get("price")
        pd_short = (l0.get("price_date") or "")[5:]
        b1 = va.get("buy_price_primary")
        fl = va.get("floor_price")
        base_tp = ((va.get("scenarios") or {}).get("base") or {}).get("target_price")

        dist_floor = (fl / px - 1.0) * 100.0 if px and fl else None
        dist_buy = (px / b1 - 1.0) * 100.0 if px and b1 else None
        upside = (base_tp / px - 1.0) * 100.0 if px and base_tp else None

        sec_name = sectors_map.get(s.get("sector_id", ""), s.get("sector_id", ""))
        sec_short = sec_name.replace("（铜/铝/金/稀土）", "")
        is_t4 = bool(s.get("is_t4_blacklist"))
        ver = s.get("research_version", "")

        t_rows.append([
            f"{s['name']} {l0.get('code', '')}",
            sec_short,
            f"{fmt_cur(px, cur)} ({pd_short})" if px else "UNVERIF.",
            fmt_cur(fl, cur) if fl else ("T4禁买" if is_t4 else "—"),
            fmt_pct(dist_floor) if dist_floor is not None else "—",
            fmt_cur(b1, cur) if b1 else "—",
            fmt_pct(dist_buy) if dist_buy is not None else ("⛔T4" if is_t4 else "—"),
            fmt_cur(base_tp, cur) if base_tp else "—",
            fmt_pct(upside) if upside is not None else "—",
            ver,
        ])
        row_status_tags.append((is_t4, dist_buy))

    def all_color(ri, ci, val):
        is_t4, db = row_status_tags[ri]
        if is_t4:
            return RED, ci in (0, 6)
        if ci == 6 and db is not None:
            if db <= 0:
                return GREEN, True
            if db <= 10:
                return AMBER, True
            if db >= 40:
                return RED, False
        if ci == 8 and val.startswith("-"):
            return RED, False
        if ci == 8 and val.startswith("+"):
            return GREEN, False
        return DARK_TEXT, ci == 0

    add_styled_table(
        doc,
        t_headers,
        t_rows,
        [3.15, 2.15, 2.25, 1.45, 1.35, 1.45, 1.45, 1.65, 1.50, 1.10],
        [
            WD_ALIGN_PARAGRAPH.LEFT,
            WD_ALIGN_PARAGRAPH.LEFT,
            WD_ALIGN_PARAGRAPH.RIGHT,
            WD_ALIGN_PARAGRAPH.RIGHT,
            WD_ALIGN_PARAGRAPH.RIGHT,
            WD_ALIGN_PARAGRAPH.RIGHT,
            WD_ALIGN_PARAGRAPH.RIGHT,
            WD_ALIGN_PARAGRAPH.RIGHT,
            WD_ALIGN_PARAGRAPH.RIGHT,
            WD_ALIGN_PARAGRAPH.CENTER,
        ],
        font_size=7.0,
        header_font_size=7.4,
        cell_color_fn=all_color,
    )

    # =========================================================================
    # CHAPTER 6: 常驻术语词典
    # =========================================================================
    add_h1(doc, "六、常驻术语词典（高可读性速查）")
    g_headers = ["英文缩写 / 术语", "中文全称", "通俗含义与实战用法"]
    g_rows = [
        ["IRR", "内部收益率（年化复合回报率）", "按现价买入持有至 T+5（2031E）对应的每年复利回报率，本库以 12%/15% 为安全买价锚"],
        ["PB", "市净率", "总市值除以净资产，重资产周期股与金融股的核心估值锚"],
        ["DCF", "自由现金流折现", "把公司未来多年赚到的真金白银折算成今天的合理价值"],
        ["SOTP", "分部加总估值法", "对多业务平台型公司按“一业务一估值锚”拆开相加"],
        ["MA20", "20 日均线", "过去 20 个交易日平均收盘价，用来判断短期趋势强弱与右侧企稳信号"],
        ["CMP / SoC / IC", "化学机械抛光 / 系统级芯片 / 集成电路", "半导体核心制造工艺与芯片品类"],
        ["AIDC", "人工智能数据中心", "拉动大缸径柴油发电机组等高端备用电源需求的新增场景"],
        ["T4 排雷隔离", "硬熔断黑名单（0% 仓位）", "对“低毛利+连续扣非亏损+经营现金流大额失血”标的强制禁买"],
    ]
    add_styled_table(
        doc,
        g_headers,
        g_rows,
        [3.1, 4.9, 10.0],
        [WD_ALIGN_PARAGRAPH.LEFT, WD_ALIGN_PARAGRAPH.LEFT, WD_ALIGN_PARAGRAPH.LEFT],
        font_size=8.2,
    )

    OUT_DOCX.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(OUT_DOCX))
    print(f"[DOCX BUILT] {OUT_DOCX} ({OUT_DOCX.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
