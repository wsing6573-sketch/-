#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Export final/2027_非银金融_买方实战投资备忘录.md -> final/2027_非银金融_买方实战投资备忘录.docx
Supports:
  - Chinese-friendly typography (PingFang SC / Arial)
  - Headings H1-H4 with clean spacing & subtle bottom rule for H2
  - Markdown tables with shaded header row, alternating tint, and thin borders
  - Embedded PNG charts from final/charts/
  - Blockquotes, bullet/numbered lists, horizontal rules, code/mermaid blocks
  - Inline formatting: **bold**, *italic*, `code`, [text](url)
"""

import re
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_ALIGN_VERTICAL
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Inches, Pt, RGBColor

BASE_DIR = Path("/Users/xing/Projects/04_非银金融")
SRC_MD = BASE_DIR / "final" / "2027_非银金融_买方实战投资备忘录.md"
OUT_DOCX = BASE_DIR / "final" / "2027_非银金融_买方实战投资备忘录.docx"

FONT_CN = "PingFang SC"
FONT_EN = "Arial"
COLOR_NAVY = RGBColor(0x1B, 0x36, 0x5D)
COLOR_BLUE = RGBColor(0x2B, 0x5C, 0x8F)
COLOR_DARK = RGBColor(0x22, 0x22, 0x22)
COLOR_MUTED = RGBColor(0x55, 0x5F, 0x6D)


def set_run_font(run, font_name=FONT_CN, size_pt=9.5, bold=False, italic=False, color=COLOR_DARK):
    run.font.name = FONT_EN
    run.font.size = Pt(size_pt)
    run.bold = bold
    run.italic = italic
    run.font.color.rgb = color
    rPr = run._r.get_or_add_rPr()
    rFonts = rPr.find(qn("w:rFonts"))
    if rFonts is None:
        rFonts = OxmlElement("w:rFonts")
        rPr.insert(0, rFonts)
    rFonts.set(qn("w:ascii"), FONT_EN)
    rFonts.set(qn("w:hAnsi"), FONT_EN)
    rFonts.set(qn("w:eastAsia"), font_name)


def set_cell_shading(cell, fill_hex: str):
    shading = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{fill_hex}"/>')
    cell._tc.get_or_add_tcPr().append(shading)


def set_cell_margins(cell, top=60, bottom=60, left=90, right=90):
    tcPr = cell._tc.get_or_add_tcPr()
    tcMar = OxmlElement("w:tcMar")
    for m, val in [("top", top), ("bottom", bottom), ("left", left), ("right", right)]:
        node = OxmlElement(f"w:{m}")
        node.set(qn("w:w"), str(val))
        node.set(qn("w:type"), "dxa")
        tcMar.append(node)
    tcPr.append(tcMar)


def set_table_borders(table, color="D0D7DE", sz="4"):
    tblPr = table._tbl.tblPr
    borders = parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        f'<w:top w:val="single" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'<w:bottom w:val="single" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'<w:insideH w:val="single" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'<w:left w:val="none"/>'
        f'<w:right w:val="none"/>'
        f'<w:insideV w:val="single" w:sz="{sz}" w:space="0" w:color="E5E9F0"/>'
        f'</w:tblBorders>'
    )
    tblPr.append(borders)


def add_p_shading_and_left_border(p, fill_hex="F4F6F9", border_color="1B365D", sz="18"):
    pPr = p._p.get_or_add_pPr()
    pPr.append(parse_xml(f'<w:shd {nsdecls("w")} w:fill="{fill_hex}"/>'))
    pPr.append(
        parse_xml(
            f'<w:pBdr {nsdecls("w")}>'
            f'<w:left w:val="single" w:sz="{sz}" w:space="8" w:color="{border_color}"/>'
            f'<w:top w:val="none"/><w:bottom w:val="none"/><w:right w:val="none"/>'
            f'</w:pBdr>'
        )
    )


def add_p_bottom_border(p, border_color="1B365D", sz="8"):
    pPr = p._p.get_or_add_pPr()
    pPr.append(
        parse_xml(
            f'<w:pBdr {nsdecls("w")}>'
            f'<w:bottom w:val="single" w:sz="{sz}" w:space="3" w:color="{border_color}"/>'
            f'</w:pBdr>'
        )
    )


INLINE_TOKEN_RE = re.compile(
    r"(\*\*.*?\*\*|`[^`]+`|\[[^\]]+\]\([^)]+\)|\*[^*\n]+\*)"
)


def clean_br(text: str) -> str:
    return text.replace("<br/>", "\n").replace("<br>", "\n")


def add_inline_runs(p, text: str, base_size=9.5, base_color=COLOR_DARK, base_bold=False):
    text = clean_br(text)
    parts = INLINE_TOKEN_RE.split(text)
    for part in parts:
        if not part:
            continue
        if part.startswith("**") and part.endswith("**") and len(part) > 4:
            inner = part[2:-2]
            # Handle nested backticks/italic inside bold simply
            sub = re.split(r"(`[^`]+`)", inner)
            for s in sub:
                if not s:
                    continue
                if s.startswith("`") and s.endswith("`"):
                    r = p.add_run(s[1:-1])
                    set_run_font(r, font_name="Menlo", size_pt=max(base_size - 0.5, 7.0), bold=True, color=COLOR_NAVY)
                else:
                    r = p.add_run(s)
                    set_run_font(r, size_pt=base_size, bold=True, color=base_color)
        elif part.startswith("`") and part.endswith("`"):
            r = p.add_run(part[1:-1])
            set_run_font(r, font_name="Menlo", size_pt=max(base_size - 0.5, 7.0), bold=base_bold, color=COLOR_NAVY)
        elif part.startswith("[") and "](" in part and part.endswith(")"):
            m = re.match(r"^\[([^\]]+)\]\(([^)]+)\)$", part)
            if m:
                r = p.add_run(m.group(1))
                set_run_font(r, size_pt=base_size, bold=base_bold, color=COLOR_BLUE)
            else:
                r = p.add_run(part)
                set_run_font(r, size_pt=base_size, bold=base_bold, color=base_color)
        elif part.startswith("*") and part.endswith("*") and len(part) > 2:
            r = p.add_run(part[1:-1])
            set_run_font(r, size_pt=base_size, bold=base_bold, italic=True, color=COLOR_MUTED)
        else:
            r = p.add_run(part)
            set_run_font(r, size_pt=base_size, bold=base_bold, color=base_color)


def is_table_sep(line: str) -> bool:
    s = line.strip()
    if not s.startswith("|") and not s.endswith("|"):
        return False
    cells = [c.strip() for c in s.strip("|").split("|")]
    return all(re.match(r"^:?-{2,}:?$", c) for c in cells if c != "")


def split_md_row(line: str):
    return [c.strip() for c in line.strip().strip("|").split("|")]


def main():
    doc = Document()
    # Page setup: A4 landscape-friendly margins? Keep standard portrait A4 with compact margins for rich tables
    for sec in doc.sections:
        sec.page_width = Inches(8.27)
        sec.page_height = Inches(11.69)
        sec.top_margin = Inches(0.65)
        sec.bottom_margin = Inches(0.65)
        sec.left_margin = Inches(0.55)
        sec.right_margin = Inches(0.55)

        # Header & Footer
        hdr = sec.header.paragraphs[0]
        hdr.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        hr = hdr.add_run("2027年非银金融买方实战投资备忘录（v3.0 审定更新版）")
        set_run_font(hr, size_pt=8.0, color=COLOR_MUTED)

        ftr = sec.footer.paragraphs[0]
        ftr.alignment = WD_ALIGN_PARAGRAPH.CENTER
        fr = ftr.add_run("内部投研备忘录 · 数据基准 2026-12-18 / 2026-12-21 · Wind MCP 验真底稿对齐")
        set_run_font(fr, size_pt=7.5, color=COLOR_MUTED)

    lines = SRC_MD.read_text(encoding="utf-8").splitlines()
    i = 0
    n = len(lines)
    img_count = 0
    tbl_count = 0

    while i < n:
        line = lines[i]
        stripped = line.strip()

        # Blank line
        if not stripped:
            i += 1
            continue

        # Code / Mermaid block
        if stripped.startswith("```"):
            lang = stripped[3:].strip()
            code_lines = []
            i += 1
            while i < n and not lines[i].strip().startswith("```"):
                code_lines.append(lines[i])
                i += 1
            i += 1  # consume closing fence
            p = doc.add_paragraph()
            p.paragraph_format.space_before = Pt(4)
            p.paragraph_format.space_after = Pt(6)
            p.paragraph_format.left_indent = Inches(0.1)
            p.paragraph_format.right_indent = Inches(0.1)
            add_p_shading_and_left_border(p, fill_hex="F6F8FA", border_color="2B5C8F", sz="12")
            title_txt = "【逻辑全景流程图 / 结构代码】\n" if lang == "mermaid" else (f"【{lang}】\n" if lang else "")
            if title_txt:
                tr = p.add_run(title_txt)
                set_run_font(tr, size_pt=8.5, bold=True, color=COLOR_BLUE)
            cr = p.add_run("\n".join(code_lines))
            set_run_font(cr, font_name="Menlo", size_pt=7.5, color=COLOR_DARK)
            continue

        # Horizontal rule
        if re.match(r"^-{3,}$", stripped):
            p = doc.add_paragraph()
            p.paragraph_format.space_before = Pt(2)
            p.paragraph_format.space_after = Pt(4)
            add_p_bottom_border(p, border_color="D0D7DE", sz="6")
            i += 1
            continue

        # Image line ![caption](path)
        img_m = re.match(r"^!\[([^\]]*)\]\(([^)]+)\)$", stripped)
        if img_m:
            cap, rel_path = img_m.group(1), img_m.group(2)
            img_path = (SRC_MD.parent / rel_path).resolve()
            if img_path.exists():
                p = doc.add_paragraph()
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                p.paragraph_format.space_before = Pt(6)
                p.paragraph_format.space_after = Pt(2)
                r = p.add_run()
                r.add_picture(str(img_path), width=Inches(7.0))
                cp = doc.add_paragraph()
                cp.alignment = WD_ALIGN_PARAGRAPH.CENTER
                cp.paragraph_format.space_after = Pt(6)
                cr = cp.add_run(cap)
                set_run_font(cr, size_pt=8.5, italic=True, color=COLOR_MUTED)
                img_count += 1
            else:
                p = doc.add_paragraph()
                rr = p.add_run(f"[图片未找到: {rel_path}] {cap}")
                set_run_font(rr, size_pt=8.5, color=COLOR_MUTED)
            i += 1
            continue

        # Headings
        hm = re.match(r"^(#{1,4})\s+(.*)$", stripped)
        if hm:
            lvl = len(hm.group(1))
            htxt = hm.group(2).strip()
            p = doc.add_paragraph()
            p.paragraph_format.keep_with_next = True
            if lvl == 1:
                p.paragraph_format.space_before = Pt(2)
                p.paragraph_format.space_after = Pt(10)
                add_inline_runs(p, htxt, base_size=17.0, base_color=COLOR_NAVY, base_bold=True)
                add_p_bottom_border(p, border_color="1B365D", sz="16")
            elif lvl == 2:
                p.paragraph_format.space_before = Pt(14)
                p.paragraph_format.space_after = Pt(6)
                add_inline_runs(p, htxt, base_size=13.0, base_color=COLOR_NAVY, base_bold=True)
                add_p_bottom_border(p, border_color="2B5C8F", sz="8")
            elif lvl == 3:
                p.paragraph_format.space_before = Pt(10)
                p.paragraph_format.space_after = Pt(4)
                add_inline_runs(p, htxt, base_size=11.0, base_color=COLOR_BLUE, base_bold=True)
            else:
                p.paragraph_format.space_before = Pt(8)
                p.paragraph_format.space_after = Pt(3)
                add_inline_runs(p, htxt, base_size=10.0, base_color=COLOR_NAVY, base_bold=True)
            i += 1
            continue

        # Markdown Table
        if stripped.startswith("|") and (i + 1 < n) and is_table_sep(lines[i + 1]):
            header = split_md_row(stripped)
            align_cells = split_md_row(lines[i + 1])
            aligns = []
            for ac in align_cells:
                if ac.startswith(":") and ac.endswith(":"):
                    aligns.append(WD_ALIGN_PARAGRAPH.CENTER)
                elif ac.endswith(":"):
                    aligns.append(WD_ALIGN_PARAGRAPH.RIGHT)
                else:
                    aligns.append(WD_ALIGN_PARAGRAPH.LEFT)
            i += 2
            data_rows = []
            while i < n and lines[i].strip().startswith("|"):
                data_rows.append(split_md_row(lines[i]))
                i += 1
            ncols = len(header)
            table = doc.add_table(rows=1 + len(data_rows), cols=ncols)
            table.alignment = WD_TABLE_ALIGNMENT.CENTER
            table.autofit = True
            set_table_borders(table)
            font_sz = 7.3 if ncols >= 7 else (7.8 if ncols >= 5 else 8.3)

            # Header row
            hdr_cells = table.rows[0].cells
            trPr = table.rows[0]._tr.get_or_add_trPr()
            trPr.append(OxmlElement("w:tblHeader"))
            for c_idx in range(ncols):
                cell = hdr_cells[c_idx]
                cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
                set_cell_shading(cell, "1B365D")
                set_cell_margins(cell, top=70, bottom=70, left=65, right=65)
                cp = cell.paragraphs[0]
                cp.paragraph_format.space_before = Pt(0)
                cp.paragraph_format.space_after = Pt(0)
                cp.alignment = aligns[c_idx] if c_idx < len(aligns) else WD_ALIGN_PARAGRAPH.LEFT
                add_inline_runs(cp, header[c_idx], base_size=font_sz, base_color=RGBColor(0xFF, 0xFF, 0xFF), base_bold=True)

            # Data rows
            for r_idx, row_vals in enumerate(data_rows):
                row_cells = table.rows[r_idx + 1].cells
                bg = "F8FAFC" if r_idx % 2 == 1 else "FFFFFF"
                for c_idx in range(ncols):
                    val = row_vals[c_idx] if c_idx < len(row_vals) else ""
                    cell = row_cells[c_idx]
                    cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
                    set_cell_shading(cell, bg)
                    set_cell_margins(cell, top=55, bottom=55, left=65, right=65)
                    cp = cell.paragraphs[0]
                    cp.paragraph_format.space_before = Pt(0)
                    cp.paragraph_format.space_after = Pt(0)
                    cp.alignment = aligns[c_idx] if c_idx < len(aligns) else WD_ALIGN_PARAGRAPH.LEFT
                    add_inline_runs(cp, val, base_size=font_sz, base_color=COLOR_DARK)

            sp = doc.add_paragraph()
            sp.paragraph_format.space_before = Pt(0)
            sp.paragraph_format.space_after = Pt(4)
            tbl_count += 1
            continue

        # Blockquote (group consecutive '>' lines)
        if stripped.startswith(">"):
            bq_lines = []
            while i < n and lines[i].strip().startswith(">"):
                bq_lines.append(re.sub(r"^>\s?", "", lines[i].strip()))
                i += 1
            p = doc.add_paragraph()
            p.paragraph_format.space_before = Pt(3)
            p.paragraph_format.space_after = Pt(5)
            p.paragraph_format.left_indent = Inches(0.12)
            p.paragraph_format.right_indent = Inches(0.08)
            add_p_shading_and_left_border(p, fill_hex="F4F6F9", border_color="1B365D", sz="18")
            for idx_b, bl in enumerate(bq_lines):
                if idx_b > 0:
                    p.add_run("\n")
                add_inline_runs(p, bl, base_size=8.8, base_color=COLOR_MUTED)
            continue

        # Bullet or numbered list
        lm = re.match(r"^(\s*)([-*]|\d+\.)\s+(.*)$", line)
        if lm:
            indent_spaces = len(lm.group(1))
            marker = lm.group(2)
            txt = lm.group(3).strip()
            p = doc.add_paragraph()
            p.paragraph_format.space_before = Pt(1.5)
            p.paragraph_format.space_after = Pt(2.5)
            p.paragraph_format.line_spacing = 1.25
            base_in = 0.18 + (indent_spaces // 2) * 0.18
            p.paragraph_format.left_indent = Inches(base_in)
            prefix = "•  " if marker in ("-", "*") else f"{marker} "
            mr = p.add_run(prefix)
            set_run_font(mr, size_pt=9.2, bold=True, color=COLOR_BLUE)
            add_inline_runs(p, txt, base_size=9.2, base_color=COLOR_DARK)
            i += 1
            continue

        # Normal paragraph
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(2)
        p.paragraph_format.space_after = Pt(4.5)
        p.paragraph_format.line_spacing = 1.3
        add_inline_runs(p, stripped, base_size=9.5, base_color=COLOR_DARK)
        i += 1

    doc.save(str(OUT_DOCX))
    print(f"Exported {OUT_DOCX} ({OUT_DOCX.stat().st_size / 1024:.1f} KB) | {tbl_count} tables | {img_count} charts")


if __name__ == "__main__":
    main()
