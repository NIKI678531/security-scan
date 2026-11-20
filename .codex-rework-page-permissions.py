from __future__ import annotations

import sys
from copy import deepcopy
from pathlib import Path

from docx import Document
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor
from docx.text.paragraph import Paragraph


def find_paragraph(doc: Document, text: str):
    matches = [p for p in doc.paragraphs if p.text.strip() == text]
    if len(matches) != 1:
        raise RuntimeError(f"Expected one paragraph {text!r}, found {len(matches)}")
    return matches[0]


def replace_text_preserving_markup(paragraph, text: str):
    text_runs = [run for run in paragraph.runs if run.text]
    if text_runs:
        text_runs[0].text = text
        for run in text_runs[1:]:
            run.text = ""
    else:
        paragraph.add_run(text)


def insert_paragraph_after(paragraph, text: str):
    new_p = OxmlElement("w:p")
    paragraph._p.addnext(new_p)
    result = Paragraph(new_p, paragraph._parent)
    result.style = paragraph.style
    result.add_run(text)
    result.paragraph_format.space_after = Pt(8)
    return result


def section_clone_with_next_page(doc: Document):
    sect_pr = deepcopy(doc._element.body.sectPr)
    for child in list(sect_pr.findall(qn("w:type"))):
        sect_pr.remove(child)
    section_type = OxmlElement("w:type")
    section_type.set(qn("w:val"), "nextPage")
    sect_pr.insert(0, section_type)
    return sect_pr


def make_final_section_landscape(doc: Document, heading):
    break_paragraph = heading.insert_paragraph_before()
    break_paragraph._p.get_or_add_pPr().append(section_clone_with_next_page(doc))

    sect_pr = doc._element.body.sectPr
    pg_sz = sect_pr.find(qn("w:pgSz"))
    if pg_sz is None:
        raise RuntimeError("Missing page size")
    width = int(pg_sz.get(qn("w:w")))
    height = int(pg_sz.get(qn("w:h")))
    pg_sz.set(qn("w:w"), str(max(width, height)))
    pg_sz.set(qn("w:h"), str(min(width, height)))
    pg_sz.set(qn("w:orient"), "landscape")
    pg_mar = sect_pr.find(qn("w:pgMar"))
    if pg_mar is not None:
        pg_mar.set(qn("w:left"), "792")
        pg_mar.set(qn("w:right"), "792")
        pg_mar.set(qn("w:top"), "720")
        pg_mar.set(qn("w:bottom"), "720")


def shade_cell(cell, fill: str):
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = tc_pr.find(qn("w:shd"))
    if shd is None:
        shd = OxmlElement("w:shd")
        tc_pr.append(shd)
    shd.set(qn("w:fill"), fill)


def set_cell_borders(cell, color: str = "D9D9D9"):
    tc_pr = cell._tc.get_or_add_tcPr()
    borders = tc_pr.find(qn("w:tcBorders"))
    if borders is None:
        borders = OxmlElement("w:tcBorders")
        tc_pr.append(borders)
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        tag = qn(f"w:{edge}")
        item = borders.find(tag)
        if item is None:
            item = OxmlElement(f"w:{edge}")
            borders.append(item)
        item.set(qn("w:val"), "single")
        item.set(qn("w:sz"), "4")
        item.set(qn("w:color"), color)


def set_cell_margins(cell, top=100, start=110, bottom=100, end=110):
    tc_pr = cell._tc.get_or_add_tcPr()
    tc_mar = tc_pr.find(qn("w:tcMar"))
    if tc_mar is None:
        tc_mar = OxmlElement("w:tcMar")
        tc_pr.append(tc_mar)
    for name, value in (("top", top), ("start", start), ("bottom", bottom), ("end", end)):
        node = tc_mar.find(qn(f"w:{name}"))
        if node is None:
            node = OxmlElement(f"w:{name}")
            tc_mar.append(node)
        node.set(qn("w:w"), str(value))
        node.set(qn("w:type"), "dxa")


def set_cell_text(cell, text: str, *, header=False, align=WD_ALIGN_PARAGRAPH.CENTER):
    paragraph = cell.paragraphs[0]
    paragraph.alignment = align
    paragraph.paragraph_format.space_after = Pt(0)
    paragraph.paragraph_format.line_spacing = 1.05
    run = paragraph.add_run(text)
    run.font.size = Pt(9.5 if not header else 9)
    run.bold = header
    run.font.color.rgb = RGBColor(255, 255, 255) if header else RGBColor(0, 0, 0)
    cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
    set_cell_margins(cell)


def rebuild_permissions_table(doc: Document):
    if len(doc.tables) != 1:
        raise RuntimeError(f"Expected one table, found {len(doc.tables)}")
    old = doc.tables[0]

    headers = [
        "页面或独立入口",
        "页面包含功能",
        "IT Head",
        "Security Admin",
        "Application Owner",
        "Dashboard Admin",
    ]
    rows = [
        (
            "Overview",
            "筛选与指标：全局筛选、核心指标、整改率、整改耗时\n"
            "分析：趋势分析、Application List、热点问题、AI 风险总结\n"
            "监测：运行异常提示",
            "是",
            "是",
            "否",
            "是",
        ),
        (
            "Findings",
            "问题管理：Findings 列表、筛选与排序、Priority 与工作说明、批量更新、Finding 详情\n"
            "状态与期限：To do 与 Done、整改完成判定、SLA 与到期状态\n"
            "整改支持：整改包下载\n"
            "运行监测：Scan Runs 总览、Run 处理状态、Run 详情、Replay Run、安全门禁审批",
            "是",
            "是",
            "否",
            "是",
        ),
        (
            "Applications",
            "Owner 当前工作概览、Application 列表、整改看板、集中整改机会、Application 详情、整改包下载、Application 注册与配置",
            "否",
            "否",
            "是",
            "是",
        ),
        (
            "Reports & Audit",
            "报告生成与导出、周期报告、报告快照与保留、审计记录",
            "是",
            "是",
            "否",
            "是",
        ),
        (
            "权限管理门户\n（Auth Gateway 管理入口，四页之外）",
            "用户搜索、分配或撤销角色、配置四个页面的访问组合、维护 SSO 与角色映射、管理门户访问规则、查看权限变更审计",
            "否",
            "否",
            "否",
            "是",
        ),
    ]

    table = doc.add_table(rows=1, cols=6)
    table.autofit = False
    widths = [Inches(1.55), Inches(4.65), Inches(0.8), Inches(1.05), Inches(1.15), Inches(1.2)]

    for i, cell in enumerate(table.rows[0].cells):
        cell.width = widths[i]
        shade_cell(cell, "1F4E78")
        set_cell_borders(cell)
        set_cell_text(cell, headers[i], header=True)
    tr_pr = table.rows[0]._tr.get_or_add_trPr()
    repeat = OxmlElement("w:tblHeader")
    repeat.set(qn("w:val"), "true")
    tr_pr.append(repeat)

    for row_index, values in enumerate(rows, start=1):
        row = table.add_row()
        fill = "EAF2F8" if row_index % 2 == 0 else "FFFFFF"
        for col_index, (cell, value) in enumerate(zip(row.cells, values)):
            cell.width = widths[col_index]
            shade_cell(cell, fill)
            set_cell_borders(cell)
            align = WD_ALIGN_PARAGRAPH.LEFT if col_index in (0, 1) else WD_ALIGN_PARAGRAPH.CENTER
            set_cell_text(cell, value, align=align)
            if col_index == 0:
                cell.paragraphs[0].runs[0].bold = True

    old._tbl.addprevious(table._tbl)
    old._element.getparent().remove(old._element)


def main():
    if len(sys.argv) != 3:
        raise SystemExit("usage: rework_permissions.py INPUT_DOCX OUTPUT_DOCX")
    input_path = Path(sys.argv[1])
    output_path = Path(sys.argv[2])
    doc = Document(str(input_path))

    replace_text_preserving_markup(
        find_paragraph(
            doc,
            "Dashboard Admin 可以在权限管理入口搜索用户，为用户分配或撤销角色，并为 Application Owner 配置可访问的 Application。每次变更必须记录操作人、时间、变更前后值和原因；权限保存后立即生效。其他角色只能查看自己的当前身份和访问范围，不能修改角色或授权。",
        ),
        "四个业务页面采用页面级权限包，不再对页面内的单个功能分别授权。Dashboard Admin 通过四页之外的权限管理门户（Auth Gateway 管理入口）搜索用户，分配或撤销角色，配置 Overview、Findings、Applications、Reports & Audit 的访问组合，并维护 SSO、角色映射和门户访问规则。每次变更必须记录操作人、时间、变更前后值和原因；权限保存后立即生效。",
    )
    replace_text_preserving_markup(
        find_paragraph(
            doc,
            "Dashboard Admin 拥有全部四个业务页面和全部管理能力，负责角色与 Application 范围分配，并可执行 Priority、Replay Run、安全门禁审批及 Application、Workflow 和 SLA 配置。IT Head 和 Security Admin 访问 Overview、Findings、Reports & Audit；Application Owner 仅访问 Applications，并且只能查看和处理自己负责的 Application。",
        ),
        "权限按页面统一控制。IT Head 和 Security Admin 可访问 Overview、Findings、Reports & Audit；Application Owner 仅访问 Applications；Dashboard Admin 可访问全部四个业务页面。分配角色、配置页面访问组合和门户管理不属于四个业务页面，只能由 Dashboard Admin 在权限管理门户中执行。",
    )
    replace_text_preserving_markup(
        find_paragraph(
            doc,
            "权限 policy：Dashboard Admin 访问四个业务页面并负责全部管理功能；IT Head 和 Security Admin 访问 Overview、Findings、Reports & Audit；Application Owner 只访问 Applications，并仅查看自己负责的 Application、问题位置、整改速度、当月完成情况及整改包。",
        ),
        "权限 policy：IT Head 和 Security Admin 访问 Overview、Findings、Reports & Audit；Application Owner 只访问 Applications；Dashboard Admin 访问四个业务页面。角色分配、页面访问组合配置及门户管理通过四页之外的权限管理门户完成，仅 Dashboard Admin 可使用。",
    )

    heading = find_paragraph(doc, "5. 最终角色权限")
    make_final_section_landscape(doc, heading)
    insert_paragraph_after(
        heading,
        "权限以页面为单位打包分配，不再把页面访问与单项功能混在同一层级。获得某一页面权限后，该页面列出的功能作为同一权限包；未获得页面权限时，导航隐藏且直接访问地址被拒绝。角色分配和门户管理独立于四个业务页面。",
    )
    rebuild_permissions_table(doc)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(output_path))
    print(f"saved {output_path}")


if __name__ == "__main__":
    main()
