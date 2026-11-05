# ADR 0014 — Application Ownership 取代 Finding Assignment

* Status: Accepted (2026-11-04)
* Related: [spec 0002](../specs/0002-management-portfolio.md)、[ADR 0003](0003-finding-vs-observation-and-immutability.md)、
  [ADR 0005](0005-append-only-audit-hash-chain.md)、[rbac-matrix.md](../rbac-matrix.md)
* 取代：[实施计划](../plan/implementation-plan.md) §9 / §11 中的 Assignee 角色与 `assigned` 状态；
  PRD 1.1 版 §3、§6.4、§10.1 的分派口径

## Context

SSCC 原设计按 Finding 分派给 Assignee（工程师），状态机含 `assigned`，权限上 Assignee 只能操作分派给自己的
Finding，Application Owner 通过 Entra `owner_group_id` 获得，工程师通过 `member_group_id` 获得 Assignee 范围。
Application 上另有 Business Owner / Technical Owner 两组自由文本联系字段，与授权无关。

结果是「谁对这个应用的整改负责」有三个来源（联系字段、Entra 组、分派记录）且互不一致；管理者统计「某人负责多少」
时，同一 Finding 会因分派变更、组成员重叠而被重复或遗漏。逐条分派也不是管理者的工作方式。

## Decision

1. **Application Owners 是责任与权限的唯一真相源。** 新表 `application_owners`（`application_id`、`person_oid`、
   `display_order`、`created_at`、`added_by`，Application + Person 唯一）。每个 Application 必须有 **1–2 位** Owner，
   Person 必须已存在于 `people`，不得重复。
2. Owners 直接授予该 Application 的 Owner 权限，按请求实时解析：新增立即生效，移除立即失效。
   只有 Security Admin 可以修改 Owners（`PUT /api/applications/{id}/owners`，`row_version` 乐观锁，审计
   `application.owners_changed`，before / after 记录完整 Owner 列表）。Owner 关联是配置数据，更新时整组替换，
   历史以审计事件为准。
3. **Assignee 角色与 `assigned` 状态退役。** 新生命周期 `new → triage → in_remediation → ready_for_retest → closed`。
   Application Owner 可对本应用开始整改、提交证据、申请复测、申请例外、作为 Risk Acceptance Owner 审批；
   Security Admin 保留 Triage、Priority、关闭、Security 审批；Management / Auditor 只读。
4. 授权不再读取 Finding 上的 assignee、Application 的 `owner_group_id` / `member_group_id`、`user_roles` 中的
   `assignee` / `app_owner` 授权。`auditor_group_id` 与 `auditor` 授权保留。
5. **历史完整保留。** `assignments` 表永久只读保留；`status_history` 与 `audit_events` 中的 `assigned` 记录不改写，
   Timeline 显示为 `Assigned (legacy)`。
6. **迁移只走受控 CLI**（`python -m sscc.worker migrate-ownership`，默认 dry-run，`--apply` 执行）：
   合并 Business / Technical Owner → 按 email（不区分大小写）再按唯一姓名匹配 Person；无法完整匹配的 Application
   标记 `owner_migration_required`；`assigned` Finding 转 `in_remediation`（写 StatusHistory 与
   `finding.assignment_retired`）；未结束 Assignment 写 `ended_at`；`assignee` / `app_owner` 授权写 `revoked_at`；
   Saved View 去掉 `assignee`、`status=assigned` 改为 `in_remediation`。不用直接 SQL。
7. Schema 清理迁移（Alembic `0004`）在 CLI apply 之后执行，删除 Finding assignee 快照列与索引、Application 旧
   owner 联系字段与 `owner_group_id` / `member_group_id`；迁移自带守卫：仍有 `assigned` Finding 或仍有需迁移的
   active / official Application 时拒绝执行。`escalation_contact*` 与 `auditor_group_id` 保留。
8. 统计按 Application 计一次：双 Owner 的 Application 在 Owner 工作量中作为一个「Owner 组合」行，不拆分重复计数。
   通知收件人改为 Owners 中有 email 的人（去重）。

## Consequences

* 「谁负责」只有一个答案，管理者统计不再重复计数；Owner 变更即授权变更，无需等 Entra 组同步。
* 工程师不再在 SSCC 内拥有个人身份与待办；整改由 Owner 代表团队推进。需要工程师级追踪时在 GitHub / 工单系统中完成。
* Owner 上限 2 人意味着大团队需要指定两位责任人；更多人需要只读访问时使用 scoped Auditor。
* 迁移是一次性的、可重复执行（幂等）的；dry-run 报告列出所有无法匹配的 Application，由 Security Admin 在
  Applications 页指定 Owners 后才能执行 Schema 清理。
* Registry JSON 用 `owners: [{oid, name, email}]` 取代 `business_owner*` / `technical_owner*` / `owner_group_id` /
  `member_group_id`。
