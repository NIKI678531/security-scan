# ADR 0035 — 删除工作字段与审计页签，应用负责人不进管理后台，重要程度驱动总览排序，整改包按应用下载

* Status: Accepted（2026-11-25，需求方第四轮意见；实施见 [Spec 0014](../specs/0014-overview-remediation-board.md) / [Spec 0015](../specs/0015-three-roles-configurable-permissions.md) 第四轮修订与 [Spec 0010](../specs/0010-v2-functional-scope-and-page-access.md)，待批准）
* Related: [ADR 0003](0003-finding-vs-observation-and-immutability.md)、[ADR 0005](0005-append-only-audit-hash-chain.md)、[ADR 0014](0014-application-ownership-replaces-assignment.md)、
  [ADR 0023](0023-application-remediation-actions.md)、[ADR 0027](0027-owner-access-to-reports-and-audit.md)、[ADR 0031](0031-three-roles-configurable-permissions-and-scope.md)、
  [ADR 0033](0033-board-in-findings-and-per-person-permissions.md)、[ADR 0034](0034-admin-owner-split-priority-by-application-and-simpler-upload.md)、[rbac-matrix.md](../rbac-matrix.md)
* Supersedes：
  * ADR 0034 D1 中「应用负责人：记录进度」与「整改进度由应用负责人填写」、D2 的 `update_work_fields` 一行、五项查看中的 `view_audit`，以及「其余各项都可以按角色或按人开放」对
    `maintain_application` / `maintain_owners` 的适用；D4「工作字段只在问题详情逐条修改」与待整改卡片的勾选；D7「可按角色或按人开放给应用负责人」；
    D8 中「应用」页签对持有 `maintain_application` 或 `maintain_owners` 的人开放（改为只对平台管理员与管理员）；Consequences 中「靠审计与『应用』页签事后核对」。
  * ADR 0033 D2 中待整改卡片的「整改包」按钮、D4 的勾选、组头全选与「下载整改包（n）」只下载所勾选问题，D7 中应用负责人一列可个人调整全部功能。
  * ADR 0031 D2 的 `update_work_fields` 与 `view_audit` 两行、D3 中「报告与审计需要 `view_reports` 或 `view_audit`」、D10 审计可见范围。
  * ADR 0027 全文（应用负责人的审计视图；报告部分已由 ADR 0031 D10 取代）。
  * ADR 0023 D2「可包含单个 Finding 或该 Application 内选中的一组 Finding」与 Consequences 中的 `finding_ids` 选择集、「Finding Detail 仍提供……允许的工作字段」。
  * ADR 0014（负责人是责任的唯一来源）、ADR 0021（To do / Done 只由扫描判定）、ADR 0005（审计只追加、哈希链）不变。
* 原型：已同步（[docs/design/prototype/index.html](../design/prototype/index.html) 第十一轮）。

## Context

需求方审阅第三轮原型后（2026-11-25）提出：不需要「更新工作字段」（预计完成时间、工作说明、处理中）；应用负责人不应有管理后台；
管理员在管理后台「应用」页签的「负责人」按钮要能同时修改重要程度，重要程度要能改变总览应用列表的顺序；报告与审计页面不需要审计部分；
整改包不需要逐个问题勾选下载，而是每个应用一个整改包，原型中组头「下载整改包」在未勾选时灰色不可用，要恢复为可直接下载。

## Decision

1. **删除工作字段。** `update_work_fields` 功能、问题详情的预计完成时间 / 工作说明 / 处理中与「保存」按钮、待整改卡片的「处理中」标签、
   `PATCH /api/findings/{id}` 与审计事件 `finding.work_updated` 全部删除。问题详情右栏改为只读「整改状态」卡：「状态由扫描决定」提示与 Priority（只读，按应用设置）。
   整改进度只由扫描决定（To do / Done，ADR 0021），系统里不再有人工填写的工作信号。
   迁移删除 `findings.expected_completion`、`work_note`、`processing` 三列（downgrade 恢复为空列），迁移报告列出曾填写过任一字段的 Finding 数（按应用汇总）；
   历史 `finding.work_updated` 审计保留只读。
2. **应用负责人不能使用管理后台。** 管理后台只对平台管理员与管理员开放：「人员」「角色与权限」仍只对 `manage_access`（平台管理员），「应用」页签对平台管理员与
   持有 `maintain_application` 或 `maintain_owners` 的管理员开放。`maintain_application`、`maintain_owners` 不能授予应用负责人角色：
   管理后台「角色与权限」中应用负责人一列这两行锁定为不勾选，人员详情「功能」区应用负责人一列同样锁定，标注「不可授予应用负责人」。
   因此仅以应用负责人身份，在任何入口（问题列表组头、应用详情、扫描运行、管理后台）都不能新增 / 删除应用、修改负责人或重要程度。
   同时持有管理员角色的人仍按其管理员数据范围使用这两项功能。
3. **重要程度在「负责人与重要程度」对话框中修改，并驱动总览排序。**
   * 管理后台「应用」页签每行的「负责人」按钮改名「负责人与重要程度」。对话框上方为重要程度（关键 / 高 / 中），下方为负责人（1–2 位）；
     重要程度可修改需 `maintain_application`，负责人可修改需 `maintain_owners`，缺少的一项只读显示，两项都没有时不显示按钮。
   * 保存不填原因；重要程度与负责人各自写一条审计：`application.importance_changed`（前后值，新增）与 `application.owners_changed`（不变），带 `row_version`。
   * 应用详情「配置应用」中的重要程度保留，改的是同一字段（`applications.importance`）；问题列表组头与应用详情的「负责人」入口仍只改负责人。
   * 总览应用列表排序新增「重要程度」并设为默认：关键 → 高 → 中，同级按风险分（即原「风险优先」），未接入的应用仍置底；其余排序项
     （风险优先 / 待整改最多 / 整改率最低 / 名称）保留。应用列表不新增列，应用名悬停提示显示重要程度。
   * 重要程度只影响总览应用列表的默认顺序，不影响 SLA、到期日、Priority、统计、KPI 或提醒。
4. **「报告与审计」改为「报告」。** 删除审计页签（审计事件列表、审计活动图与审计筛选）与 `view_audit` 功能；查看类功能由五项变为四项
   （`view_overview` / `view_findings` / `view_scan_runs` / `view_reports`）。导航与页面名改为「报告」，路由 `/reports` 不变；报告页 = `view_reports`。
   审计事件照常写入、只追加并带哈希链（铁律 4 / 6 不变），界面不提供查看入口；需要核查时由平台管理员在服务端调取（不在本轮范围）。
   `GET /api/audit-events` 下线（404）。
5. **整改包按应用下载。** 一个应用一个整改包，包含该应用当前全部待整改问题，不受页面筛选影响；下载时服务端按当前状态重新取清单并校验数据范围。
   * 入口：安全问题应用分组组头与应用详情两列卡片的标题行「下载整改包（n）」，n = 该应用待整改问题数；有待整改问题即可用，没有待整改问题时不显示按钮；
     无 `download_remediation_package` 时不显示。
   * 删除待整改卡片的勾选框、「全选本组待整改」与卡片上的「整改包」按钮。
   * 对话框显示应用、问题清单（全部待整改）、包内文件与 `AI_PROMPT.md` 使用提示；下载写审计（下载人、时间、问题清单、文件校验值）。
   * `POST /api/applications/{id}/remediation-package` 不再接受 `finding_ids`（带上 → 422），按应用生成。问题详情与运行详情仍不提供整改包。

## Consequences

* 应用负责人只剩执行类动作：下载整改包、上传与作废扫描结果（及被个人调整开放的处理类功能）；修复进度完全靠后续扫描体现，没有人工「处理中」信号，
  管理员不能在 SSCC 里看到负责人自报的预计完成时间。
* 管理后台的人员规模缩小为平台管理员与管理员；「应用」页签的修改都在管理员数据范围内，事后靠「应用」页签与服务端审计核对。
* 没有审计页面后，界面上无法追查谁改了 SLA、Priority、负责人或重要程度；审计仍完整写入，需要时由平台管理员在服务端导出。
  事件分类 `audit_events.category` 保留（供服务端检索），不再驱动任何页面。
* 整改包变大：一个应用全部待整改问题打成一个包；包内按严重度排序，`findings.json` 仍逐条带证据。
* `person_permission_overrides` 对 `application_owner` × `maintain_application` / `maintain_owners` 拒绝写入（422 `permission_locked`）；迁移删除已有的此类行与
  `role_permission_sets` 中应用负责人的这两项，迁移报告列出受影响的人。`role_permission_sets` 与 `person_permission_overrides` 中的 `update_work_fields`、`view_audit` 一并删除。
* PRD、CONTEXT.md、rbac-matrix、field-dictionary、sla-policy、threat-model、architecture、operations-model、Spec 0010 / 0011 / 0014 / 0015、
  CLAUDE.md、UAT 脚本与设计系统同步修改；需求文档（docx）未随本轮修改。
