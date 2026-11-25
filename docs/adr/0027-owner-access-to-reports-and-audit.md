# ADR 0027 — Application Owner 开放 Reports & Audit（仅本人负责的 Application）

* Status: Accepted（2026-11-20，第六轮评审提出，随 Spec 0011 工单 11 实施）；由 [ADR 0031](0031-three-roles-configurable-permissions-and-scope.md)
  部分取代（2026-11-24）：报告与审计的可见范围改为 `view_reports` / `view_audit` 功能 × 数据范围的通用规则（D10），「Owner 只能筛选、查看与导出」
  改为按其角色功能判定；应用负责人默认仍可进入报告与审计
  Superseded by [ADR 0035](0035-drop-work-fields-and-audit-view-importance-sort-package-per-application.md)（2026-11-25）：审计页签与 `view_audit` 删除，页面改为「报告」；本 ADR 的审计视图规则不再适用
* Related: [ADR 0022](0022-v2-page-boundaries-and-access.md)、[ADR 0014](0014-application-ownership-replaces-assignment.md)、
  [ADR 0024](0024-v2-ui-redesign-zh-default-and-owner-first.md)、[Spec 0010](../specs/0010-v2-functional-scope-and-page-access.md)、
  [rbac-matrix.md](../rbac-matrix.md)、[PRD §2.2](../PRD.md)
* Supersedes（批准后生效）：ADR 0022 Decision 5「Reports & Audit 只对 Dashboard Admin、IT Head、Security Admin 开放；Application Owner
  不进入 Reports & Audit」；Spec 0010 页面权限表中 Reports & Audit 一行的 Application Owner 列与验收 2「Application Owner 只能看到
  Applications」；PRD §2.2 页面级权限包表的同一单元格；页面设计说明 §2.2 / §10.1 的同一口径。
* 原型：[docs/design/prototype/index.html](../design/prototype/index.html)（「查看身份」切换为应用负责人）

## Context

第六轮评审（2026-11-20）要求把报告与审计页面的权限也开放给应用负责人。负责人需要自己导出本人负责应用的周期报告，
并能核对谁在什么时候改了这些应用的负责人、SLA、处理字段或下载了整改包，而不必请安全管理员代为导出。

## Decision

1. **导航：** 应用负责人看到「应用」（默认首页，不变）与「报告与审计」两个页面；总览、安全问题与权限门户仍不可见。
2. **报告视图：** 与其他角色同一组页面筛选与卡片（周期对比、整改效率）；应用选项、负责人选项与所有数字只来自本人负责的
   Application（`application_owners`）。CSV / PDF 导出同样只含这些 Application，并写审计。
3. **审计视图：** 只显示两类事件——`application_id` 属于本人负责范围的事件，以及本人执行的事件。其他 Application 的事件、
   其他人的登录与权限管理事件（无 Application）都不显示；操作人筛选项来自同一范围。
4. **服务端授权：** `GET /api/reports`、`GET /api/audit-events` 与导出接口按当前角色的 Application Scope 过滤；请求范围外的
   `application_id` 返回 404（不返回 403，不泄露存在性，与 ADR 0022 一致）。没有 `application_id` 的事件（如登录、导出全部范围的报告）
   只有本人执行的才对负责人显示；其他人的此类事件一律不显示。
5. **不新增写权限：** 负责人在该页面只能筛选、查看与导出；重放、安全门禁、负责人维护、SLA 设置与权限管理仍按 rbac-matrix。

## Consequences

* rbac-matrix 页面行与 `view_reports` / `view_audit` 能力增加应用负责人（限本人 Scope）；负向测试增加「负责人请求他人
  Application 的报告或审计 → 404」「负责人看不到其他人的登录事件」。
* 与 Application 相关的写操作写审计时必须填 `audit_events.application_id`（整改包下载、负责人调整、SLA 设置、处理字段、
  应用配置、重放 / 门禁）；字段已在 field-dictionary 中定义，实现时补齐缺失的写入点。
* PRD §2.2、Spec 0010、页面设计说明、CONTEXT.md 与 UAT 脚本在本 ADR 批准后同步（第六轮已先行标注 Proposed）。
* Application Owner 仍不进入总览与安全问题；ADR 0022 其他决定不变。
