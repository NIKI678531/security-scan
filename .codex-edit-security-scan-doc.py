from __future__ import annotations

import sys
from copy import deepcopy
from pathlib import Path

from docx import Document
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt


def find_paragraph(doc: Document, text: str):
    matches = [p for p in doc.paragraphs if p.text.strip() == text]
    if len(matches) != 1:
        raise RuntimeError(f"Expected one paragraph {text!r}, found {len(matches)}")
    return matches[0]


def replace_text_preserving_comment_markup(paragraph, text: str, *, bold: bool | None = None):
    text_runs = [run for run in paragraph.runs if run.text]
    if text_runs:
        target = text_runs[0]
        target.text = text
        for run in text_runs[1:]:
            run.text = ""
    else:
        target = paragraph.add_run(text)
    if bold is not None:
        target.bold = bold
    return paragraph


def add_before(anchor, text: str = "", *, bold_lead: str | None = None, style: str | None = None):
    paragraph = anchor.insert_paragraph_before()
    if style:
        paragraph.style = style
    if bold_lead and text.startswith(bold_lead):
        paragraph.add_run(bold_lead).bold = True
        paragraph.add_run(text[len(bold_lead) :])
    else:
        paragraph.add_run(text)
    paragraph.paragraph_format.space_after = Pt(5)
    return paragraph


def section_properties_clone(doc: Document, *, landscape: bool):
    sect_pr = deepcopy(doc._element.body.sectPr)
    for child in list(sect_pr.findall(qn("w:type"))):
        sect_pr.remove(child)
    section_type = OxmlElement("w:type")
    section_type.set(qn("w:val"), "nextPage")
    sect_pr.insert(0, section_type)

    pg_sz = sect_pr.find(qn("w:pgSz"))
    if pg_sz is None:
        raise RuntimeError("Document section has no page size")
    width = int(pg_sz.get(qn("w:w")))
    height = int(pg_sz.get(qn("w:h")))
    if landscape:
        pg_sz.set(qn("w:w"), str(max(width, height)))
        pg_sz.set(qn("w:h"), str(min(width, height)))
        pg_sz.set(qn("w:orient"), "landscape")
        pg_mar = sect_pr.find(qn("w:pgMar"))
        if pg_mar is not None:
            for side in ("left", "right"):
                pg_mar.set(qn(f"w:{side}"), "792")  # 0.55 in
            for side in ("top", "bottom"):
                pg_mar.set(qn(f"w:{side}"), "720")  # 0.50 in
    return sect_pr


def add_section_break_before(anchor, sect_pr):
    paragraph = anchor.insert_paragraph_before()
    p_pr = paragraph._p.get_or_add_pPr()
    p_pr.append(sect_pr)
    return paragraph


def remove_paragraph(paragraph):
    element = paragraph._element
    element.getparent().remove(element)


def set_cell_shading(cell, fill: str):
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
        element = borders.find(tag)
        if element is None:
            element = OxmlElement(f"w:{edge}")
            borders.append(element)
        element.set(qn("w:val"), "single")
        element.set(qn("w:sz"), "4")
        element.set(qn("w:color"), color)


def set_cell_text(cell, text: str, *, bold: bool = False, color: str = "000000"):
    paragraph = cell.paragraphs[0]
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    paragraph.paragraph_format.space_after = Pt(0)
    run = paragraph.add_run(text)
    run.bold = bold
    run.font.size = Pt(8.5)
    run.font.color.rgb = __import__("docx").shared.RGBColor.from_string(color)
    cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER


def rebuild_permissions_table(doc: Document):
    if len(doc.tables) != 1:
        raise RuntimeError(f"Expected one table, found {len(doc.tables)}")
    old = doc.tables[0]
    rows = [
        ("查看 Overview", "是", "是", "否", "是"),
        ("查看 Findings", "是", "是", "否", "是"),
        ("查看 Applications", "否", "否", "仅自己的", "是"),
        ("查看 Reports & Audit", "是", "是", "否", "是"),
        ("查看全部 Application 数据", "是", "是", "否，仅自己的", "是"),
        ("修改 Priority", "是", "是", "否", "是"),
        ("更新整改工作说明", "是", "是", "自己的应用", "是"),
        ("下载整改包", "是", "是", "自己的应用", "是"),
        ("Replay Run", "是", "是", "否", "是"),
        ("执行安全门禁审批", "是", "是", "否", "是"),
        ("注册和配置 Application", "否", "否", "否", "是"),
        ("修改 Application Owners", "否", "否", "否", "是"),
        ("配置 Workflow/SLA", "否", "否", "否", "是"),
        ("导出报告", "是", "是", "否", "是"),
        ("查看审计", "是", "是", "否", "是"),
        ("分配角色与 Application 范围", "否", "否", "否", "是"),
    ]
    table = doc.add_table(rows=1, cols=5)
    table.autofit = False
    widths = [Inches(1.68), Inches(0.82), Inches(0.95), Inches(1.05), Inches(1.18)]
    headers = ["功能", "IT Head", "Security Admin", "Application Owner", "Dashboard Admin"]
    for index, cell in enumerate(table.rows[0].cells):
        cell.width = widths[index]
        set_cell_shading(cell, "1F4E78")
        set_cell_borders(cell)
        set_cell_text(cell, headers[index], bold=True, color="FFFFFF")
    tr_pr = table.rows[0]._tr.get_or_add_trPr()
    tbl_header = OxmlElement("w:tblHeader")
    tbl_header.set(qn("w:val"), "true")
    tr_pr.append(tbl_header)

    for row_index, row_data in enumerate(rows, start=1):
        row = table.add_row()
        fill = "EAF2F8" if row_index % 2 == 0 else "FFFFFF"
        for col_index, (cell, value) in enumerate(zip(row.cells, row_data)):
            cell.width = widths[col_index]
            set_cell_shading(cell, fill)
            set_cell_borders(cell)
            set_cell_text(cell, value, bold=(col_index == 0))

    old._tbl.addprevious(table._tbl)
    old._element.getparent().remove(old._element)


def main() -> None:
    if len(sys.argv) != 4:
        raise SystemExit("usage: edit_doc.py INPUT_DOCX IMAGE_PNG OUTPUT_DOCX")
    input_doc = Path(sys.argv[1])
    image_path = Path(sys.argv[2])
    output_doc = Path(sys.argv[3])

    doc = Document(str(input_doc))

    replace_text_preserving_comment_markup(find_paragraph(doc, "1. Goals:"), "1. 目标与范围", bold=True)
    replace_text_preserving_comment_markup(
        find_paragraph(
            doc,
            "汇总各个 Application 的安全扫描结果，按日期查看筛选，方便管理层看整体、安全运维盯运行、应用负责人快速响应整改。",
        ),
        "对范围内的应用系统，在开发阶段配置安全检测。每个 Application 必须接入 CI Security Build、CD Security Scan Release 和 Daily UAT Security Scan and Pentest 三条 GitHub Actions Pipeline，在代码变更、发布候选和发布后复核三个阶段持续产生可追溯的安全检测结果。",
    )
    replace_text_preserving_comment_markup(
        find_paragraph(doc, "系统读取 GitHub Actions 产生的 SARIF / JSON 原始结果，并汇总和跟踪后续处理。"),
        "系统以只读方式读取三条 Pipeline 产生的 Run 元数据、SARIF / JSON 原始结果及 Artifact，统一监测运行状态、产物完整性、数据质量和整改结果。系统不执行扫描、不修改代码、不重跑 Workflow，也不将缺失或解析失败的数据显示为 0。",
    )

    page_design = find_paragraph(doc, "2. 具体功能页面设计")
    heading = add_before(page_design, "1.1 三条 Pipeline 安全检测要求")
    heading.runs[0].bold = True
    heading.paragraph_format.keep_with_next = True
    add_before(
        page_design,
        "CI Security Build Pipeline。面向 main 的 Pull Request、Push 及授权的人工触发执行静态安全检测，至少覆盖 Secret、SAST 和依赖或文件系统漏洞扫描，并输出标准化 SARIF、Manifest 和摘要 Artifact。Dashboard 必须展示触发时间、代码版本、运行结论、扫描器执行情况和产物完整性；Workflow 显示成功不等于零漏洞，Finding 数必须从可解析的原始结果计算。",
        bold_lead="CI Security Build Pipeline。",
    )
    add_before(
        page_design,
        "CD Security Scan Release Pipeline。每次发布候选通过人工触发，复用 CI 静态报告，完成 UAT 构建和部署、UAT 环境动态扫描、AI 或人工安全复核、发布门禁及目标环境部署。Dashboard 必须关联 Release、Commit、Environment、Run ID、审批状态和各类报告；等待审批、执行失败和扫描通过必须分别显示，不能合并为同一状态。",
        bold_lead="CD Security Scan Release Pipeline。",
    )
    add_before(
        page_design,
        "Daily UAT Security Scan and Pentest Pipeline。按香港时间每日 00:00 检查过去 24 小时是否存在成功的 PRD 发布；有发布时重新执行 UAT 安全路径并完成渗透复核，没有发布时记录为 Not Applicable。Dashboard 必须显示定时触发是否正常、是否满足执行条件、跳过原因、复核结果和报告产物；Not Applicable 不得解释为扫描通过或 0 个问题。",
        bold_lead="Daily UAT Security Scan and Pentest Pipeline。",
    )
    add_before(
        page_design,
        "统一监测与产物要求。每个 Application 必须登记 Repository、Environment、三条 Workflow、预期频率和 Artifact 契约。系统采集 Run ID、Attempt、Commit 或 Release、触发时间、完成时间、状态、结论和 Artifact 校验信息，只解析机器可读的 SARIF / JSON；上游复制的同一份报告不得重复计算。Workflow 长时间未运行、运行失败、Artifact 缺失、格式不支持、部分导入或解析失败时，应显示明确状态并通知相应管理员。所有读取、下载和导出均按照 Application 权限范围校验并记录审计。",
        bold_lead="统一监测与产物要求。",
    )

    add_section_break_before(page_design, section_properties_clone(doc, landscape=False))
    figure_heading = add_before(page_design, "图 1 开发阶段三条 Pipeline 安全检测流程")
    figure_heading.alignment = WD_ALIGN_PARAGRAPH.CENTER
    figure_heading.runs[0].bold = True
    figure_heading.runs[0].font.size = Pt(12)
    figure_heading.paragraph_format.space_after = Pt(10)
    image_paragraph = page_design.insert_paragraph_before()
    image_paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    image_paragraph.paragraph_format.space_after = Pt(8)
    image_paragraph.add_run().add_picture(str(image_path), width=Inches(10.25))
    caption = add_before(
        page_design,
        "代码变更进入 CI 静态检测，发布候选进入 CD 的 UAT 部署与安全门禁，PRD 发布后再由 Daily UAT 在每日窗口执行复核。Dashboard 只读取各 Pipeline 的 Run、Artifact 和检测结果。",
    )
    caption.alignment = WD_ALIGN_PARAGRAPH.CENTER
    for run in caption.runs:
        run.italic = True
        run.font.size = Pt(9)
    add_section_break_before(page_design, section_properties_clone(doc, landscape=True))

    replace_text_preserving_comment_markup(
        find_paragraph(
            doc,
            "权限验证门户是用户进入系统时看到的第一个页面，用来确认用户身份、角色和可访问的 Application。IT Head 和安全运维可以查看全部 Application。Application Owner 只能查看自己负责的 Application，避免在进入系统后看到无关或无权限的数据。",
        ),
        "权限验证门户是用户进入系统时看到的第一个页面，用来确认用户身份、角色和可访问的 Application。IT Head 和 Security Admin 可访问 Overview、Findings、Reports & Audit；Application Owner 仅可访问 Applications，并且只能看到自己负责的 Application；Dashboard Admin 可访问全部四个业务页面及全部 Application。",
    )
    replace_text_preserving_comment_markup(
        find_paragraph(
            doc,
            "系统根据用户所属用户组识别 IT Head、安全运维或 Application Owner 角色。IT Head 拥有最高权限并可切换到其他角色视角。同时具有多个角色的用户可以手动切换视角，系统会保留上一次选择。",
        ),
        "系统识别 Dashboard Admin、IT Head、Security Admin 和 Application Owner 四类角色。Dashboard Admin 拥有全部页面和管理能力，负责分配角色及 Application 范围，并可执行 Priority 调整、Replay Run、安全门禁审批、Application 与 Workflow 配置等操作。IT Head 和 Security Admin 使用 Overview、Findings、Reports & Audit；Application Owner 使用 Applications。具有多个角色的用户可以切换视角，系统保留上一次选择。",
    )
    replace_text_preserving_comment_markup(
        find_paragraph(
            doc,
            "IT Head 和安全运维登录后默认进入 Overview，先查看整体风险、整改进度和运行异常。Application Owner 默认进入 Applications，直接看到自己负责的 Application 和当前待处理事项。",
        ),
        "Dashboard Admin、IT Head 和 Security Admin 登录后默认进入 Overview；Application Owner 默认进入 Applications。系统只显示当前角色可访问的页面导航，直接访问无权限页面时返回无权限提示且不返回页面数据。",
    )
    replace_text_preserving_comment_markup(
        find_paragraph(
            doc,
            "没有权限时页面说明缺少哪类权限，并提供联系管理员的方式。会话过期后要求重新登录。系统记录登录、角色切换、导出和权限变更，方便后续审计。",
        ),
        "没有权限时页面说明缺少哪类权限，并提供联系 Dashboard Admin 的方式。会话过期后要求重新登录。系统记录登录、角色切换、角色及 Application 范围分配、导出和权限变更，方便后续审计。",
    )
    overview_heading = find_paragraph(doc, "2.2 Overview")
    admin_heading = add_before(overview_heading, "2.1.7 权限分配与审计")
    admin_heading.runs[0].bold = True
    add_before(
        overview_heading,
        "Dashboard Admin 可以在权限管理入口搜索用户，为用户分配或撤销角色，并为 Application Owner 配置可访问的 Application。每次变更必须记录操作人、时间、变更前后值和原因；权限保存后立即生效。其他角色只能查看自己的当前身份和访问范围，不能修改角色或授权。",
    )

    replace_text_preserving_comment_markup(
        find_paragraph(
            doc,
            "Overview 让 IT Head 快速看到本期新问题、高危问题（Critical/High）、超时问题、整改数量和整体趋势。安全运维可以查看同一套全局数据并关注运行异常。Application Owner 只看到自己负责的 Application 和相关整改数据。",
        ),
        "Overview 面向 Dashboard Admin、IT Head 和 Security Admin，展示本期新问题、各严重级别问题、超时问题、整改数量、整体趋势和运行异常。Application Owner 不显示 Overview 导航，也不能通过直接地址访问该页面。",
    )
    replace_text_preserving_comment_markup(
        find_paragraph(
            doc,
            "Findings 用于集中查看和跟进安全问题。安全运维可以快速找到新发现、高危、长期未处理和已经超时的问题，并定位到具体 Application、Workflow 和 Run。Application Owner 可以查看问题证据、风险含义和整改建议，更新处理进度并留下说明。IT Head 可以从 Overview 下钻查看具体问题。",
        ),
        "Findings 面向 Dashboard Admin、IT Head 和 Security Admin，用于集中查看和跟进安全问题，并定位到具体 Application、Workflow 和 Run。用户可以查看扫描证据、风险含义和整改建议，更新 Priority 或工作说明，并下载整改包。Application Owner 不访问 Findings，而是在 Applications 中查看自己负责的问题并使用相同的整改包下载能力。",
    )
    replace_text_preserving_comment_markup(
        find_paragraph(
            doc,
            "在自动扫描结果之外，用户可以设置 To do、In progress 和 Done，并填写负责人、优先级、预计完成时间和处理说明。每次修改都会保留修改人、修改时间和前后值，自动扫描不会覆盖人工记录。",
        ),
        "Finding 的生命周期状态由有效扫描结果决定：问题仍出现时为 To do，后续有效扫描确认问题消失后为 Done。用户可以记录 Priority、预计完成时间、工作说明和处理中信号，但不能人工将 Finding 改为 Done。每次人工修改均保留修改人、修改时间和前后值。",
    )
    replace_text_preserving_comment_markup(
        find_paragraph(
            doc,
            "详情页展示问题含义、风险说明、代码或配置证据、受影响位置、Rule、CVE 链接、发现时间、最近出现时间、SLA 和修复建议。技术字段旁使用简单说明，帮助 Application Owner 不依赖安全专业背景也能理解需要做什么。",
        ),
        "详情页展示问题含义、风险说明、代码或配置证据、受影响位置、Rule、CVE 链接、发现时间、最近出现时间、SLA 和修复建议。Dashboard Admin、IT Head 和 Security Admin 从 Findings 进入；Application Owner 从 Applications 中打开同一问题详情，仅能访问自己负责的 Application。",
    )

    remediation_body = find_paragraph(
        doc,
        "用户可以为单个 Finding 或选中的一组 Finding 下载整改包，内容包括问题说明、证据、CVE / Rule 链接、修复建议、验收标准和原始报告片段。该文件便于开发人员直接交给 AI 辅助修改代码，但系统本身不写入代码仓库、不创建 PR，也不自动推送变更。",
    )
    replace_text_preserving_comment_markup(
        remediation_body,
        "整改包用于把 Application Owner 开始修复所需的信息集中到一个可下载文件中，避免用户重新进入 GitHub Actions 查找对应 Run、Artifact 和报告。Dashboard Admin、IT Head 和 Security Admin 可在 Findings 下载；Application Owner 可在 Applications 或 Application 详情中下载自己负责 Application 的整改包。两处入口调用同一生成能力，不重复维护内容。",
    )
    remediation_next = find_paragraph(doc, "2.3.10 Evidence 与例外")
    add_before(
        remediation_next,
        "用户可以为单个 Finding 或同一 Application 内选中的一组 Finding 生成 ZIP。系统在生成时重新校验 Application 权限，记录下载人、生成时间、筛选范围和文件校验值。整改包包括以下内容：",
    )
    package_items = [
        ("README.md：", "说明 Application、Repository、Workflow、Run、生成时间、问题数量和建议处理顺序。"),
        ("findings.json 与 findings.csv：", "提供 Finding ID、标题、严重程度、Priority、Rule / CVE、位置、首次及最近发现时间、SLA 和来源 Run，方便 AI 或脚本读取。"),
        ("report-evidence：", "保存经过脱敏的 SARIF / JSON 原始片段、相关日志摘要、Artifact 引用和校验信息，用于核对问题来源。"),
        ("remediation-guide.md：", "逐项说明风险、修复建议、可能受影响范围、验收标准和建议执行的安全回归测试。"),
        ("AI_PROMPT.md：", "提供可直接交给 AI 的任务说明，要求 AI 先核对 Finding 与位置、只修改必要代码、补充或更新测试、说明安全影响，并在上下文不足时请求最少量的相关代码。"),
        ("manifest.json：", "列出包内文件、版本、来源 Run、生成参数和 SHA-256 校验值，确保内容可追溯。"),
    ]
    for lead, rest in package_items:
        paragraph = add_before(remediation_next, "• " + lead + rest)
        paragraph.runs[0].bold = True
        paragraph.runs[0].text = "• " + lead
        paragraph.add_run(rest)
    add_before(
        remediation_next,
        "整改包不包含完整代码仓库、Secret、访问令牌或未经脱敏的敏感信息，也不会自动把内容发送给外部 AI。用户应在公司批准的 AI 环境中使用，并对 AI 生成的修改、测试结果和安全影响进行人工复核。系统保持 GitHub 只读，不写入代码、不创建 PR、不 Push，也不自动标记问题已修复。",
    )

    replace_text_preserving_comment_markup(remediation_next, "2.3.10 整改完成判定", bold=True)
    replace_text_preserving_comment_markup(
        find_paragraph(
            doc,
            "当问题完成整改时，Application Owner 可以上传说明、截图、链接或验证结果作为证据。无法在期限内整改时可以提交例外申请，填写原因、补偿措施和新的到期日。例外需要由有权限的角色审批，并保留完整记录。",
        ),
        "Application Owner 完成代码修改后无需在本平台重复上传材料。系统以该 Finding 后续所属安全检测的有效结果判断整改是否完成：问题仍出现时保持 To do，确认消失后进入 Done；数据缺失、扫描失败或解析异常不能作为完成依据。",
    )
    replace_text_preserving_comment_markup(
        find_paragraph(
            doc,
            "Findings 页面提供 Scan Runs 入口，展示每个 Application 最近一次 CI、CD、UAT Workflow 的运行时间、状态、结果数量和失败原因。安全运维可以从异常 Run 直接查看详情，也可以按 Workflow 或 Application 筛选历史记录。",
        ),
        "Findings 页面提供 Scan Runs 入口，展示每个 Application 最近一次 CI、CD、UAT Workflow 的运行时间、状态、结果数量和失败原因。Dashboard Admin、IT Head 和 Security Admin 可以从异常 Run 查看详情，也可以按 Workflow 或 Application 筛选历史记录；Application Owner 只在 Applications 中查看自己负责 Application 的扫描摘要。",
    )

    replace_text_preserving_comment_markup(
        find_paragraph(
            doc,
            "Applications 让 Application Owner 集中查看自己负责的 Application、未解决问题、Due soon、Overdue 和整改进度，并进入问题详情了解问题成因（原先为链接以及location用ai帮助翻译成自然语言）。安全运维和 IT Head 可以查看全部 Application，对比整改情况、负责人和扫描状态。IT Head 还可以查看每个 Application 的整体进度和责任归属。",
        ),
        "Applications 面向 Application Owner 和 Dashboard Admin。Application Owner 集中查看自己负责的 Application、未解决问题、Due soon、Overdue、整改进度和扫描摘要，并从问题详情下载整改包；Dashboard Admin 可查看全部 Application、责任归属、整改情况和扫描状态。IT Head 与 Security Admin 不显示 Applications 导航。",
    )
    replace_text_preserving_comment_markup(
        find_paragraph(
            doc,
            "列表显示名称、负责人、最近扫描时间、CI / CD / UAT 状态、To do、Critical / High、Overdue、整改率，以及整改耗时。IT Head 和安全运维可以查看全部数据，Application Owner 只看到自己负责的 Application。",
        ),
        "列表显示名称、负责人、最近扫描时间、CI / CD / UAT 状态、To do、各严重级别、Overdue、整改率和整改耗时。Dashboard Admin 查看全部数据；Application Owner 只看到自己负责的 Application。",
    )
    replace_text_preserving_comment_markup(
        find_paragraph(
            doc,
            "看板按照 To do、In progress、Due soon、Overdue 和 Done 展示问题，并支持按严重程度或负责人分组。用户可以从卡片直接更新处理进度、添加说明或打开完整详情。",
        ),
        "看板以 To do 和 Done 两个状态展示问题，Due soon、Overdue 和处理中作为标签或工作信号，不作为独立生命周期状态。用户可以按严重程度或负责人分组，并从卡片下载整改包、更新工作说明、填写预计完成时间或打开完整详情。",
    )
    replace_text_preserving_comment_markup(
        find_paragraph(
            doc,
            "详情页汇总基本信息、重要程度、负责人、仓库、Workflow、最近扫描、问题分布、整改趋势、Overdue 和历史 Run。用户可以从任何指标进入对应 Findings 或 Run，减少在多个页面之间重复查找。",
        ),
        "详情页汇总基本信息、重要程度、负责人、仓库、Workflow、最近扫描、问题分布、整改趋势、Overdue 和历史 Run。Application Owner 可在本页打开问题详情和下载整改包，不需要进入 Findings 或 GitHub Actions 重复查找；Dashboard Admin 可进一步进入对应 Findings 或 Run。",
    )
    replace_text_preserving_comment_markup(
        find_paragraph(
            doc,
            "有权限的用户可以维护 Application 名称、重要程度、负责人、GitHub 仓库、CI / CD / UAT Workflow、通知对象和扫描周期。修改配置前进行格式与重复校验，保存后记录修改人和修改时间。",
        ),
        "只有 Dashboard Admin 可以维护 Application 名称、重要程度、负责人、GitHub 仓库、CI / CD / UAT Workflow、通知对象和扫描周期。修改配置前进行格式与重复校验，保存后记录修改人、修改时间和前后值。Application Owner 只能查看自己负责 Application 的配置摘要。",
    )

    replace_text_preserving_comment_markup(
        find_paragraph(
            doc,
            "Reports & Audit 用于生成周期报告并保留关键操作记录。IT Head 可以查看整体风险、整改率、本期 Done 和整改耗时。安全运维可以查看例外审批、提醒和运行处理记录。Application Owner 只能查看和导出自己负责的 Application 报告。",
        ),
        "Reports & Audit 面向 Dashboard Admin、IT Head 和 Security Admin，用于生成周期报告并保留关键操作记录。页面展示整体风险、整改率、本期 Done、整改耗时、提醒、权限变更、整改包下载和 Run 处理记录。Application Owner 不显示该页面。",
    )
    replace_text_preserving_comment_markup(
        find_paragraph(
            doc,
            "用户可以按时间、Application、负责人和严重程度生成 CSV 或 PDF 报告。报告显示生成时间、筛选条件和数据口径，确保导出内容与页面数据一致并可被复核。",
        ),
        "Dashboard Admin、IT Head 和 Security Admin 可以按时间、Application、负责人和严重程度生成 CSV 或 PDF 报告。报告显示生成时间、筛选条件、角色范围和数据口径，确保导出内容与页面数据一致并可被复核。",
    )
    remove_paragraph(find_paragraph(doc, "2.5.5 例外审批"))
    remove_paragraph(
        find_paragraph(
            doc,
            "审批页列出待审批、已批准和已拒绝的例外申请，显示问题、原因、补偿措施、申请人和有效期。审批人可以填写意见，例外到期前系统提醒相关人员重新评估。",
        )
    )
    replace_text_preserving_comment_markup(find_paragraph(doc, "2.5.6 审计记录"), "2.5.5 审计记录", bold=True)
    replace_text_preserving_comment_markup(
        find_paragraph(
            doc,
            "审计记录覆盖登录、角色切换、状态修改、负责人调整、例外审批、报告导出、提醒发送和 Run 重新处理。IT Head 可以查看全部记录，其他角色只能查看与自己权限范围相关的内容。",
        ),
        "审计记录覆盖登录、角色切换、角色及 Application 范围分配、Priority 与工作说明修改、整改包下载、负责人调整、报告导出、提醒发送、安全门禁审批和 Run 重新处理。Dashboard Admin、IT Head 和 Security Admin 可以查看全部记录；Application Owner 不访问 Reports & Audit。",
    )
    replace_text_preserving_comment_markup(
        find_paragraph(
            doc,
            "IT Head 拥有最高权限，可以查看全部 Application、所有页面和审计记录，并可切换到安全运维或 Application Owner 视角。安全运维可查看全部扫描、Finding 和运行数据并执行日常管理。Application Owner 仅能查看和处理自己负责的 Application。",
        ),
        "Dashboard Admin 拥有全部四个业务页面和全部管理能力，负责角色与 Application 范围分配，并可执行 Priority、Replay Run、安全门禁审批及 Application、Workflow 和 SLA 配置。IT Head 和 Security Admin 访问 Overview、Findings、Reports & Audit；Application Owner 仅访问 Applications，并且只能查看和处理自己负责的 Application。",
    )
    replace_text_preserving_comment_markup(
        find_paragraph(
            doc,
            "GitHub SARIF / JSON 原始结果只读保存，人工状态、说明和证据单独记录并可追溯。所有查询、下载和导出都执行权限校验，敏感信息按公司要求进行脱敏和访问控制。",
        ),
        "GitHub SARIF / JSON 原始结果只读保存，Priority、工作说明、权限变更、整改包生成与下载记录单独保存并可追溯。所有查询、下载和导出都执行 Application 范围校验，敏感信息按公司要求进行脱敏和访问控制。",
    )
    replace_text_preserving_comment_markup(
        find_paragraph(
            doc,
            "权限policy：IT HEAD: 所有人的完成状态，进度/速度/问题数量的统计。application owner: app的问题集中出现的地方，问题所在，修复的速度-->计时，问题的定位：快速修改，当月的完成情况",
        ),
        "权限 policy：Dashboard Admin 访问四个业务页面并负责全部管理功能；IT Head 和 Security Admin 访问 Overview、Findings、Reports & Audit；Application Owner 只访问 Applications，并仅查看自己负责的 Application、问题位置、整改速度、当月完成情况及整改包。",
    )

    rebuild_permissions_table(doc)

    output_doc.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(output_doc))
    print(f"saved {output_doc}")


if __name__ == "__main__":
    main()
