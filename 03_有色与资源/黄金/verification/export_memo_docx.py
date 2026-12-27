#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
将 final/2027_贵金属金银_买方实战投资备忘录.md（v3.1 全量版）无损导出为机构级 Word 文档：
final/2027_贵金属金银_买方实战投资备忘录.docx
并将全部 8 张 PNG 图表按原文位置内嵌至 Word 文档中。
"""
from __future__ import annotations

import re
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Inches, Pt, RGBColor

PROJECT_ROOT = Path(__file__).resolve().parent.parent
MD_PATH = PROJECT_ROOT / "final" / "2027_贵金属金银_买方实战投资备忘录.md"
FINAL_DIR = PROJECT_ROOT / "final"
OUT_DOCX = FINAL_DIR / "2027_贵金属金银_买方实战投资备忘录.docx"

FONT_CN = "PingFang SC"


def set_run_font(run, name: str = FONT_CN, size_pt: float = 9.5, bold: bool = False, italic: bool = False, color: RGBColor | None = None):
    run.font.name = name
    run.font.size = Pt(size_pt)
    run.bold = bold
    run.italic = italic
    if color:
        run.font.color.rgb = color
    rpr = run._r.get_or_add_rPr()
    rfonts = rpr.get_or_add_rFonts()
    rfonts.set(qn("w:eastAsia"), name)
    rfonts.set(qn("w:ascii"), name)
    rfonts.set(qn("w:hAnsi"), name)


def clean_md_escaped(text: str) -> str:
    text = text.replace(r"\$", "$")
    # Convert markdown links [label](url) -> label
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
    text = text.replace("<br>", "\n")
    return text


def add_inline_formatted(p, text: str, base_size: float = 9.5, base_color: RGBColor = RGBColor(0x1E, 0x29, 0x3B)):
    """Parse simple **bold**, *italic*, `code` inline markdown."""
    text = clean_md_escaped(text)
    tokens = re.split(r"(\*\*[^*]+\*\*|`[^`]+`|\*[^*]+\*)", text)
    for tok in tokens:
        if not tok:
            continue
        if tok.startswith("**") and tok.endswith("**"):
            inner = tok[2:-2].replace("`", "")
            r = p.add_run(inner)
            set_run_font(r, size_pt=base_size, bold=True, color=RGBColor(0x0F, 0x17, 0x2A))
        elif tok.startswith("`") and tok.endswith("`"):
            r = p.add_run(tok[1:-1])
            set_run_font(r, size_pt=max(base_size - 0.5, 7.5), bold=False, color=RGBColor(0x0F, 0x76, 0x6E))
        elif tok.startswith("*") and tok.endswith("*") and len(tok) > 2:
            r = p.add_run(tok[1:-1])
            set_run_font(r, size_pt=base_size, italic=True, color=RGBColor(0x47, 0x55, 0x69))
        else:
            r = p.add_run(tok)
            set_run_font(r, size_pt=base_size, color=base_color)


def set_cell_shading(cell, fill_hex: str):
    shading = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{fill_hex}"/>')
    cell._tc.get_or_add_tcPr().append(shading)


def set_table_borders(table, color: str = "CBD5E1"):
    tblPr = table._tbl.tblPr
    borders = parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        f'<w:top w:val="single" w:sz="6" w:space="0" w:color="{color}"/>'
        f'<w:bottom w:val="single" w:sz="8" w:space="0" w:color="334155"/>'
        f'<w:left w:val="none"/>'
        f'<w:right w:val="none"/>'
        f'<w:insideH w:val="single" w:sz="4" w:space="0" w:color="{color}"/>'
        f'<w:insideV w:val="single" w:sz="4" w:space="0" w:color="E2E8F0"/>'
        f'</w:tblBorders>'
    )
    tblPr.append(borders)


def add_blockquote_border(p):
    pPr = p._p.get_or_add_pPr()
    pBdr = parse_xml(
        f'<w:pBdr {nsdecls("w")}>'
        f'<w:left w:val="single" w:sz="18" w:space="8" w:color="0F766E"/>'
        f'</w:pBdr>'
    )
    pPr.append(pBdr)
    shd = parse_xml(f'<w:shd {nsdecls("w")} w:fill="F1F5F9"/>')
    pPr.append(shd)


def split_md_row(line: str) -> list[str]:
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|"):
        s = s[:-1]
    return [c.strip() for c in s.split("|")]


def is_separator_row(line: str) -> bool:
    cells = split_md_row(line)
    return bool(cells) and all(re.match(r"^:?-{2,}:?$", c.strip()) for c in cells)


def main() -> None:
    lines = MD_PATH.read_text(encoding="utf-8").splitlines()
    doc = Document()

    # Page setup: A4 landscape-friendly margins? Keep Portrait A4 with tight margins for clean table fit
    section = doc.sections[0]
    section.page_width = Inches(8.27)
    section.page_height = Inches(11.69)
    section.left_margin = Inches(0.45)
    section.right_margin = Inches(0.45)
    section.top_margin = Inches(0.55)
    section.bottom_margin = Inches(0.55)

    # Normal style font
    normal = doc.styles["Normal"]
    normal.font.name = FONT_CN
    normal.font.size = Pt(9.0)
    normal._element.get_or_add_rPr().get_or_add_rFonts().set(qn("w:eastAsia"), FONT_CN)

    embedded_images = []
    i = 0
    n = len(lines)
    while i < n:
        raw = lines[i]
        line = raw.strip()

        if not line:
            i += 1
            continue

        # Horizontal rule
        if re.match(r"^-{3,}$", line):
            p = doc.add_paragraph()
            p.paragraph_format.space_before = Pt(4)
            p.paragraph_format.space_after = Pt(4)
            pBdr = parse_xml(f'<w:pBdr {nsdecls("w")}><w:bottom w:val="single" w:sz="6" w:space="1" w:color="CBD5E1"/></w:pBdr>')
            p._p.get_or_add_pPr().append(pBdr)
            i += 1
            continue

        # Image: ![caption](path)
        m_img = re.match(r"^!\[([^\]]*)\]\(([^)]+)\)$", line)
        if m_img:
            caption = m_img.group(1).strip()
            rel_path = m_img.group(2).strip()
            img_path = (FINAL_DIR / rel_path).resolve()
            if img_path.exists():
                p_img = doc.add_paragraph()
                p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
                p_img.paragraph_format.space_before = Pt(6)
                p_img.paragraph_format.space_after = Pt(2)
                p_img.paragraph_format.keep_with_next = True
                run_img = p_img.add_run()
                run_img.add_picture(str(img_path), width=Inches(7.25))
                if caption:
                    p_cap = doc.add_paragraph()
                    p_cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
                    p_cap.paragraph_format.space_before = Pt(1)
                    p_cap.paragraph_format.space_after = Pt(8)
                    r_cap = p_cap.add_run(f"图：{caption}")
                    set_run_font(r_cap, size_pt=8.2, italic=True, color=RGBColor(0x47, 0x55, 0x69))
                embedded_images.append(img_path.name)
            i += 1
            continue

        # Headings
        m_h = re.match(r"^(#{1,4})\s+(.+)$", line)
        if m_h:
            level = len(m_h.group(1))
            title_txt = clean_md_escaped(m_h.group(2).strip())
            p = doc.add_paragraph()
            p.paragraph_format.keep_with_next = True
            sizes = {1: 15.5, 2: 12.5, 3: 10.8, 4: 9.8}
            colors = {
                1: RGBColor(0x0F, 0x17, 0x2A),
                2: RGBColor(0x0F, 0x4C, 0x5C),
                3: RGBColor(0x1E, 0x3A, 0x5F),
                4: RGBColor(0x33, 0x41, 0x55),
            }
            p.paragraph_format.space_before = Pt(10 if level <= 2 else 7)
            p.paragraph_format.space_after = Pt(4 if level <= 2 else 2)
            r = p.add_run(title_txt)
            set_run_font(r, size_pt=sizes[level], bold=True, color=colors[level])
            i += 1
            continue

        # Markdown Table
        if line.startswith("|") and i + 1 < n and is_separator_row(lines[i + 1]):
            table_lines = [line]
            j = i + 2
            while j < n and lines[j].strip().startswith("|"):
                table_lines.append(lines[j].strip())
                j += 1
            header = split_md_row(table_lines[0])
            body_rows = [split_md_row(tl) for tl in table_lines[1:]]
            ncols = len(header)
            tbl = doc.add_table(rows=1 + len(body_rows), cols=ncols)
            tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
            tbl.autofit = True
            set_table_borders(tbl)

            # Font size scales gently by column count so wide tables stay readable
            t_font = 6.8 if ncols >= 9 else (7.3 if ncols >= 7 else 8.0)

            # Header row
            hdr_cells = tbl.rows[0].cells
            for c_idx, h_txt in enumerate(header):
                cell = hdr_cells[c_idx]
                set_cell_shading(cell, "0F172A")
                cp = cell.paragraphs[0]
                cp.paragraph_format.space_before = Pt(2)
                cp.paragraph_format.space_after = Pt(2)
                cp.paragraph_format.line_spacing = 1.08
                r = cp.add_run(clean_md_escaped(h_txt).replace("**", ""))
                set_run_font(r, size_pt=t_font, bold=True, color=RGBColor(0xFF, 0xFF, 0xFF))

            # Repeat header row across pages
            trPr = tbl.rows[0]._tr.get_or_add_trPr()
            trPr.append(OxmlElement("w:tblHeader"))

            # Body rows
            for r_idx, r_data in enumerate(body_rows):
                cells = tbl.rows[r_idx + 1].cells
                bg = "F8FAFC" if r_idx % 2 == 1 else "FFFFFF"
                for c_idx in range(ncols):
                    cell = cells[c_idx]
                    set_cell_shading(cell, bg)
                    cp = cell.paragraphs[0]
                    cp.paragraph_format.space_before = Pt(1.8)
                    cp.paragraph_format.space_after = Pt(1.8)
                    cp.paragraph_format.line_spacing = 1.08
                    val = r_data[c_idx] if c_idx < len(r_data) else ""
                    add_inline_formatted(cp, val, base_size=t_font)

            sp = doc.add_paragraph()
            sp.paragraph_format.space_before = Pt(2)
            sp.paragraph_format.space_after = Pt(2)
            i = j
            continue

        # Blockquote
        if line.startswith(">"):
            q_lines = []
            while i < n and lines[i].strip().startswith(">"):
                q_lines.append(lines[i].strip()[1:].strip())
                i += 1
            p = doc.add_paragraph()
            p.paragraph_format.left_indent = Inches(0.18)
            p.paragraph_format.right_indent = Inches(0.12)
            p.paragraph_format.space_before = Pt(3)
            p.paragraph_format.space_after = Pt(3)
            p.paragraph_format.line_spacing = 1.18
            add_blockquote_border(p)
            add_inline_formatted(p, "\n".join(q_lines), base_size=8.4, base_color=RGBColor(0x33, 0x41, 0x55))
            continue

        # Bullet / numbered list
        m_li = re.match(r"^(\s*[-*]|\s*\d+\.)\s+(.+)$", raw)
        if m_li:
            indent_spaces = len(raw) - len(raw.lstrip())
            p = doc.add_paragraph()
            p.paragraph_format.left_indent = Inches(0.22 + (0.18 if indent_spaces >= 2 else 0.0))
            p.paragraph_format.first_line_indent = Inches(-0.12)
            p.paragraph_format.space_before = Pt(1.5)
            p.paragraph_format.space_after = Pt(1.5)
            p.paragraph_format.line_spacing = 1.18
            prefix = "• " if m_li.group(1).strip() in ("-", "*") else f"{m_li.group(1).strip()} "
            rp = p.add_run(prefix)
            set_run_font(rp, size_pt=8.8, bold=True, color=RGBColor(0x0F, 0x76, 0x6E))
            add_inline_formatted(p, m_li.group(2).strip(), base_size=8.8)
            i += 1
            continue

        # Normal paragraph
        p = doc.add_paragraph()
        p.paragraph_format.space_before = Pt(2)
        p.paragraph_format.space_after = Pt(3)
        p.paragraph_format.line_spacing = 1.2
        add_inline_formatted(p, line, base_size=9.0)
        i += 1

    doc.save(str(OUT_DOCX))
    print(f"Saved {OUT_DOCX} ({OUT_DOCX.stat().st_size} bytes)")
    print(f"Embedded {len(embedded_images)} images:")
    for nm in embedded_images:
        print("  -", nm)


if __name__ == "__main__":
    main()
