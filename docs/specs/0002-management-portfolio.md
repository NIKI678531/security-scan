# Spec 0002 — 管理者视角改版（Management portfolio）

* Status: Done（2026-11-04；Approved 依据产品负责人提供的「SSCC 管理者视角改版计划」，工单 1–9 全部完成）
* Current scope: 历史实现记录。Overview Run health、统一导航、Security Admin 配置 Owners 与 Findings 页面结构已由
  [Spec 0010](0010-v2-functional-scope-and-page-access.md) / [ADR 0022](../adr/0022-v2-page-boundaries-and-access.md) 取代；不得据本文恢复这些旧功能。
* PRD: §1.1、§1.3、§3、§4、§5、§6.1–§6.9、§8.3、§10.1、§10.4、§11、§13、§15 · ADR: [0013](../adr/0013-management-information-architecture.md)、
  [0014](../adr/0014-application-ownership-replaces-assignment.md)
* CONTEXT 新词: Application Owners、Owner group（Owner 组合）、30 d progress、Portfolio item、Run health、Run progress、
  Owner migration required、Assigned (legacy)

## 问题

管理者需要按 Application 看「谁负责、风险多少、30 天推进多少、扫描是否可信」。现在 SSCC 是个人整改队列：
Findings 默认 My open、按 Finding 分派 Assignee、扫描健康在单独的 Scan Runs 页、还有一个几乎不用的 System 运维页；
责任人有三个互不一致的来源（联系字段、Entra 组、分派记录），双人负责会被重复统计。

## 范围

做：

* 导航收敛为 Overview / Findings / Applications / Reports & Audit（ADR 0013）。
* Application Owners（1–2 人）取代 Assignee 与 `assigned` 状态（ADR 0014），含迁移 CLI 与 Schema 清理迁移。
* 统一的 `ApplicationPortfolioItem`、30 天进度口径、Owner 工作量、Run health、Findings 分组接口。
* Overview、Findings（并入 Runs）、Applications、Application Detail、Finding Detail、Reports 的对应改动。
* 删除 System 页与手动管理端点，保留 `/api/system/health` 与 Worker / CLI。

不做：

* 产品内维护公司假期、Repository / Workflow 注册向导（另开 spec）。
* 工程师级个人待办（ADR 0014 Consequences）。
* PAT 凭据（spec 0001 工单 6 随 PAT spec 一并作废或重开）。

## 方案

### 数据

| 变更 | 迁移 | 说明 |
|---|---|---|
| 新表 `application_owners` | Alembic `0003` | `id` PK、`application_id` FK、`person_oid` FK → `people.entra_oid`、`display_order` int、`created_at`、`added_by`；唯一 `(application_id, person_oid)`；索引 `person_oid` |
| `applications.owner_migration_required` | `0003` | bool，默认 false。无法完整映射 Owner 的应用为 true；成功 `PUT owners` 清零 |
| 删除 `findings.assignee_oid` / `assignee_name` 与索引 `ix_finding_assignee_status_due` | `0004` | 守卫：仍有 `status='assigned'` 的 Finding 时拒绝 |
| 删除 `applications.business_owner(_email)`、`technical_owner(_email)`、`owner_group_id`、`member_group_id` | `0004` | 守卫：仍有 `owner_migration_required` 且（`status='active'` 或 `tracking_mode='official'`）的非退役应用时拒绝 |
| `assignments` | — | 永久只读保留（迁移 CLI 写一次 `ended_at`） |
| `user_roles` | — | `assignee` / `app_owner` 授权由 CLI 写 `revoked_at`，不删除；授权逻辑忽略这两类 |
| `findings.status` | CLI | `assigned` → `in_remediation`；`StatusHistory` 中的 `assigned` 不改写 |

`0004` 的 downgrade 只恢复列（可空，无数据），不恢复数据。

### Owners 规则（服务层 `sscc/ownership/service.py`）

* 1 ≤ 人数 ≤ 2；`owner_oids` 不得重复；每个 oid 必须存在于 `people`；顺序即 `display_order`。
* 整组替换：删除不在新列表中的关联、插入新关联、更新顺序；同时 `applications.updated_at` 刷新使 `row_version` +1，
  `owner_migration_required=false`。
* 审计 `application.owners_changed`，`before` / `after` 为 oid 列表，`details` 含 `before_names` / `after_names` 与 `source`
  （`api` / `registry` / `migration` / `seed`）。
* Registry JSON：`owners: [{oid, name, email?}]`，加载时 upsert `people`（目录缓存）再设置 Owners；缺失则
  `owner_migration_required=true`。

### 授权

| 来源 | 结果 |
|---|---|
| `application_owners.person_oid == principal.oid`（非退役应用） | 该应用 `app_owner` |
| `applications.auditor_group_id` ∈ groups，或 scoped `auditor` 授权 | 该应用 `auditor` |
| 全局 Entra 组 / app role / 全局授权 | `security_admin` / 全局 `auditor`（不变） |
| `user_roles.role ∈ {assignee, app_owner}`、Entra `owner_group_id` / `member_group_id`、Finding assignee | **不再授权** |

能力（`Cap`）：删除 `assign`。Owner：`view`、`update_remediation`、`submit_evidence`、`request_retest`、`request_exception`、
`approve_risk_owner`、`maintain_app`、`export`、`view_audit`。Owners 修改与 `/api/people` 需要 `configure_policy`（仅 Security Admin）。

### 状态机

```text
new ──triage(Admin)──▶ triage ──start remediation(Admin/Owner)──▶ in_remediation ──retest(Admin/Owner)──▶ ready_for_retest ──close(Admin)──▶ closed
in_remediation ──▶ triage (Admin, reason)        ready_for_retest ──▶ in_remediation (Admin/Owner, reason：复测失败)
closed ──▶ reopened (Admin / system) ──▶ triage   exception states ──▶ triage (Admin)
```

例外申请来源：`new`、`triage`、`in_remediation`、`reopened`。复测申请来源：`in_remediation`。

### 统计口径（`sscc/overview/portfolio.py`）

| 指标 | 口径 |
|---|---|
| Open critical / high / medium | Open 状态、当前 Business Priority（未 Triage 时用 Scanner Severity 暂代，与 Findings `priority` 筛选同口径） |
| Backlog / Overdue / Due soon | 沿用现有 Open 与 SLA 判定 |
| `progress_30d.total` | `t0 = now − 30 d` 时仍为 Open 的 Finding（按 `status_history` 回放 t0 时刻状态；历史 `assigned` 视为 Open）＋ `first_seen_at ∈ (t0, now]` 的 Finding |
| `progress_30d.completed` | 上述集合中**当前**状态为 `closed` 的数量；重开未关、例外状态不计完成 |
| `progress_30d.rate` | `completed / total`；`total = 0` 时为 `null`，前端显示 `—` |
| `sla` | 90 天窗口内关闭且有 `fix_due_at` 的 Finding：`met`（`closed_at ≤ fix_due_at`）/ `total` / `rate`（0 分母为 null） |
| `closed_30d` | 30 天内关闭 |
| `scans.required_total` / `healthy_required` | 必需且启用的 workflow 数 / 其中 freshness = `fresh` 的数 |
| `scans.runs_30d` | 该应用仓库内 `gh_completed_at` 在 30 天内的 Run 数（不分分支） |
| `scans.freshness` | 现有 `worst_freshness` |
| Owner 工作量 | 按 Owner 组合分组，key = Owner oid 升序后以逗号连接（与 Owners 顺序无关）；同一组合的应用累加分子、分母与计数，**禁止平均百分比**；无 Owner 的应用归入空组合 |

Overview 只统计 `official` 应用；显式选择 dry-run 应用时可在矩阵与 Run health 中查看，但 KPI 只累加选择中的
official 应用，选择中没有 official 应用时 `kpis = null`（前端显示 `—`）。30 天窗口按请求时刻滚动；库存 UTC，前端显示 HKT。

### Run health（`sscc/overview/run_health.py`）

每条必需且启用的 workflow 一行：最新默认分支 Run（按 `gh_completed_at`，未完成的按 `gh_created_at`）。

| 字段 | 规则 |
|---|---|
| `progress.workflow` | `status != completed` → `active`；`success` → `done`；`failure` / `timed_out` → `failed`；`cancelled` / `skipped` → `skipped` |
| `progress.artifact` | `present` → `done`；`pending` → `active`；`missing` / `expired` → `failed`；`not_expected` → `skipped` |
| `progress.ingest` | `imported` → `done`；`queued` / `waiting_artifacts` → `active`；`quarantined` / `error` → `failed`；`skipped` → `skipped` |
| `progress.dq` | `passed` → `done`；`passed_with_warnings` → `warn`；DQ 异常 → `failed`；`pending` → `pending`；`not_applicable` → `skipped` |
| `result` | 该 Run 的有效 Observation 按 Scanner Severity 计数；仅当 `ingest_status=imported` 且 DQ 正常时返回，否则 `null` |
| `result_status` | `counted` / `not_counted`（DQ 异常）/ `pending`（未导入）/ `not_applicable` |
| `recent_problems` | 最近 30 天该 workflow 的异常 Run（DQ 异常，或 `failure` / `timed_out` 且未导入），排除最新一条，最多 5 条 |

### API

| 方法 / 路径 | 角色 | 请求 | 响应 | 错误 / 审计 |
|---|---|---|---|---|
| `GET /api/overview?application_id=` | 任何 | 逗号分隔 | `OverviewOut { generated_at, scope_application_ids, kpis: {open_critical, open_high, overdue, due_soon} \| null, applications: ApplicationPortfolioItem[], run_health: RunHealthItem[] }`；`applications` 按 Critical↓ High↓ Overdue↓ 排序 | — |
| `GET /api/run-health?application_id=` | 任何 | 可选 | `RunHealthItem[]`；无参数时为可见的 official 应用 | — |
| `GET /api/findings/groups` | 任何 | 现有 Finding 筛选 + `page` `page_size`（≤ 100） | `Page<FindingGroupOut { application: ApplicationPortfolioItem, matched }>`；只列 `matched > 0` 或在 `application_id` 中显式指定的应用；排序 Critical↓ High↓ Overdue↓ matched↓ 名称 | — |
| `GET /api/findings` | 任何 | 删除 `assignee` 参数 | `FindingOut` 删除 `assignee_oid` / `assignee_name` | — |
| `GET /api/findings/{id}` | 任何 | — | 增加 `owners: OwnerOut[]`；保留历史 `assignments`；`permissions` 删除 `assign` | — |
| `GET /api/scan-runs` | 任何 | 新增 `problem_only=true`、`within_days=N`（1–365）；保留 `workflow_id`、分页 | 不变 | — |
| `GET /api/applications` | 任何 | — | `ApplicationPortfolioItem[]` | — |
| `GET /api/applications/owner-workloads` | 任何 | — | `OwnerWorkloadOut[] { key, owners, application_ids, applications, progress_30d, open_critical, open_high, open_medium, overdue }`，按 Critical↓ High↓ Overdue↓ | — |
| `GET /api/applications/{id}` | 任何 | — | `ApplicationDetailOut`（Portfolio 字段 + 描述、升级联系人、SLA tier、通知、仓库、环境、workflow、趋势、矩阵、近期活动、`can_edit`、`can_manage_owners`）；删除 `assignees`、旧 owner 字段、`owner_group_id`、`member_group_id`、`new_30d`、`last_deploy_at` | 不可见 404 |
| `PATCH /api/applications/{id}` | Owner / Admin | 删除旧 owner 字段与组字段 | 同上 | `application.updated` |
| `PUT /api/applications/{id}/owners` | Security Admin | `{ row_version, owner_oids }` | 更新后的 `ApplicationPortfolioItem` | 不可见 404；非管理员 403；空 / 超过 2 / 重复 / 人员不存在 422；版本冲突 409；`application.owners_changed` |
| `GET /api/people?q=` | Security Admin | — | `PersonOut[]`（按姓名，≤ 25） | 非管理员 403 |
| `GET /api/system/health` | 任何 | — | 不变 | — |

删除（返回 404）：`POST /api/findings/{id}/assign`；bulk `assign`（`action` 枚举移除，422）；`/api/admin/sync-status`、
`/api/admin/sync`、`/api/admin/jobs`、`/api/admin/jobs/{id}/retry`、`/api/admin/backup`、`/api/admin/audit-chain`、
`/api/admin/holidays`（GET / POST / DELETE）。

公共模型：

```text
OwnerOut { oid, name, email }
Progress30d { completed, total, rate: float | null }
SlaSummary { met, total, rate: float | null }
ScanSummary { healthy_required, required_total, runs_30d, freshness }
ApplicationPortfolioItem { id, name, status, tracking_mode, owner_migration_required, owners: OwnerOut[],
  progress_30d, open_critical, open_high, open_medium, backlog, overdue, sla, closed_30d, scans, row_version }
RunHealthRun { id, github_run_id, run_number, run_attempt, html_url, event, head_branch, started_at, completed_at,
  status, conclusion, ingest_status, dq_status, progress: { workflow, artifact, ingest, dq }, result | null, result_status }
RunHealthItem { application_id, application_name, tracking_mode, workflow_id, workflow_name, repository, environment,
  freshness, latest: RunHealthRun | null, recent_problems: RunHealthRun[] }
```

### 页面

所有页面遵守 design-system.md：无副标题、无解释性小字、无新增内联样式、count-or-status。

| 页面 | 模块 · 内容 · 操作 | 六态要点 |
|---|---|---|
| 导航 | Overview、Findings、Applications、Reports & Audit | — |
| Overview | 页头：Application 范围选择 + 不可点击徽标 `Last refreshed HH:MM HKT · Healthy/Delayed/Failing/Never synced`。① KPI：Open critical、Open high、Overdue、Due soon，点击进入 Findings 并展开。② `Application remediation` 矩阵：`Application｜Owners｜30 d progress｜Critical｜High｜Medium｜Overdue｜Backlog｜SLA met｜Closed 30 d｜Scans`，默认 Critical↓ High↓ Overdue↓，列头可排序（客户端）；Critical 八边形、High 三角形、Medium 圆形图标始终配数字；点击指标进入 `/findings?application_id=X&expand=X&…`。③ `Run health`：`Application｜Workflow｜Run｜Completed｜Progress｜Result｜Conclusion｜DQ Status`，行可展开最近 30 天最多 5 条异常 Run | `kpis = null` → `—`；`progress.rate = null` → `—`；Result 在 DQ 异常时 `⊘ Not counted`，未导入 `Pending` |
| Findings | 默认 `open_only=true`；工具栏：关键词、Priority、Status、Type、Application、SLA、Scanner、Open only、Clear；Saved views 保留；删除快捷视图、Assignee 筛选 / 列 / 操作。分组列表（服务端分页）：每组摘要 `Application · Owners · 30 d progress · Critical/High/Medium · Overdue · Scan health · matched`；展开（URL `expand=a,b`）依次显示该应用 Findings 表（独立分页）、Run health、`View all runs`（30 天、独立分页）。批量操作仅 Set priority / Request retest | 组内空：`No findings match`；Runs 空：`No runs in the last 30 days` |
| Run detail | `/findings/runs/:id`，面包屑 Findings › Application › Run；内容同原 Scan Run Detail | 原有 DqHero 等不变 |
| Applications | 顶部 `Owner remediation workload`：`Owner/Owner group｜Applications｜30 d progress｜Critical｜High｜Medium｜Overdue`，双 Owner 为一行；点击行写 `owner=<key>` 筛选下方表格，再点取消。表格：`Application｜Owners｜30 d progress｜Critical｜High｜Medium｜Backlog｜Overdue｜SLA met｜Closed 30 d｜Scans`；Security Admin 在 Owners 单元格打开多选（最多 2 人，达到上限其余选项禁用并标注 `Max 2 owners`），点击 Save 提交；409 显示「Application changed. Reload and retry.」并刷新 | `owner_migration_required` → `Owners required` 状态徽标 |
| Application Detail | 删除 Current assignees、Business/Technical owner、Owner/Member group、New 30 d、Last deploy；KPI 与 Portfolio 同口径（30 d progress、Critical、High、Medium、Backlog、Overdue、SLA met、Closed 30 d）；People 卡显示 Owners（管理员可编辑）与 Escalation | 同上 |
| Finding Detail | 删除 Assign 操作与 Assignee；People 卡显示 Application Owners；Triage 状态下 Owner / Admin 有 `Start remediation`；Timeline 中 `assigned` 显示 `Assigned (legacy)`，历史 Assignment 仍显示 | — |
| Reports | Finding 明细与 SLA 报表用 Owners 列替代 Assignee；审计照常显示 Assignment 事件；`/scan-runs/:id` 链接改新地址 | — |
| 路由 | `/scan-runs` → `/findings`；`/scan-runs/:id` → `/findings/runs/:id`；`/system` → Not found | — |

### 调度 / CLI

| 项 | 说明 |
|---|---|
| `python -m sscc.worker migrate-ownership [--apply]` | 默认 dry-run（同一事务内执行后回滚），输出 JSON 报告：`owners.mapped[]`（应用、Owner、匹配方式）、`owners.unresolved[]`（应用、原 owner 字段、原因）、`findings_migrated`、`assignments_ended`、`roles_revoked`、`saved_views_updated`、`blocking[]`。`--apply` 提交。存在 blocking 时退出码 3。幂等 |
| 匹配规则 | 候选 = Business Owner、Technical Owner（按此顺序，按人去重）。每个候选先按 email 不区分大小写唯一匹配 `people.email`，再按唯一 `display_name`（不区分大小写、去首尾空格）。全部候选匹配成功 → 设置 Owners（`source=migration`）；部分或全部失败、或无候选 → 已匹配的照常设置但标记 `owner_migration_required`，记审计 `application.owner_migration_required` 保存原字段值 |
| Blocking | 非退役且（`status=active` 或 `tracking_mode=official`）仍 `owner_migration_required` 的应用 |
| 其他 Worker 任务 / CLI | 不变（reconcile、consistency-check、backup、verify-audit-chain、replay、import-local） |

## 验收标准

后端：

1. `PUT owners`：0 人 / 3 人 / 重复 / 未知人员 → 422；非管理员 → 403；他人不可见应用 → 404；旧 `row_version` → 409；
   成功写 `application.owners_changed`，`row_version` +1，`owner_migration_required=false`。
2. 新增 Owner 后该用户立即可读写该应用 Finding；移除后立即 404。
3. `assignee` / `app_owner` 授权、Entra member / owner 组、Finding assignee 均不再授予任何能力。
4. 迁移 CLI：`assigned` → `in_remediation` 写 StatusHistory 与 `finding.assignment_retired`；未结束 Assignment 写
   `ended_at`；Assignment 行与原有 StatusHistory 保留；审计链校验通过；dry-run 不落库；重复 apply 无变化。
5. Owner 映射：email 不区分大小写、唯一姓名、无法匹配三种情况；blocking 退出码 3；Saved View 修正。
6. `triage → in_remediation → ready_for_retest → closed` 由 Owner + Admin 全流程跑通；`assigned` 不再是合法目标。
7. `progress_30d` 覆盖：期初 Open、期间新增、期间关闭、重开未关、0 分母（null）、例外状态（不计完成）。
8. Medium、SLA met/total、Scans `runs_30d` 与必需 workflow 健康数正确；DQ 异常 Run 的 `result` 为 `null`。
9. `/api/findings/groups` 筛选、分页、排序正确，且不泄漏范围外应用；`/api/scan-runs` 的 `problem_only` / `within_days` 生效。
10. 已删除的 Assign / System 管理端点返回 404；`/api/system/health` 可用；Worker `backup`、`verify-audit-chain` CLI 可用。
11. Alembic：`upgrade head → downgrade base → upgrade head` 在空 SQLite 上通过；`0004` 守卫在存在 `assigned` Finding 时拒绝。

前端与浏览器：

12. 导航不含 Scan Runs、System。
13. Overview 只有 KPI、`Application remediation`、`Run health` 三个模块；默认排序与钻取 URL（含 `expand`）正确。
14. Findings 默认 Open、按 Application 分组，不存在任何 Assign UI。
15. Owners 多选：显式 Save、2 人上限、409 提示；Owner workload 中双 Owner 应用只统计一次。
16. DQ 异常显示 `⊘ Not counted`；`null` 比率显示 `—`。
17. `/scan-runs`、`/scan-runs/:id` 重定向正确。
18. 1440px、1280px、窄屏下表格、展开区与键盘操作可用。

## 测试策略

* 后端：`tests/test_ownership.py`（Owners API、授权实时生效、旧授权失效）、`tests/test_portfolio.py`（30 天进度、统计、
  Run health、分组、Scan runs 参数）、`tests/test_ownership_migration.py`（CLI）、`tests/test_migrations.py`（Alembic 升降级与守卫）；
  更新 `test_api`、`test_e2e_scenarios`、`test_system`、`test_audit_and_reports`。
* 前端：`overview.test.tsx`、`findings.test.tsx`、`applications.test.tsx`、`routes.test.tsx`；删除 `system.test.tsx`。
* 浏览器：1440 / 1280 / 390 宽度核对 Overview、Findings（展开组）、Applications（Owner 编辑）、Run detail、旧地址重定向。

## 工单

| # | 工单 | 阻塞于 | 验证方式 | 状态 |
|---|---|---|---|---|
| 1 | 最小闭环：`application_owners` 表 + `PUT owners` + 授权改由 Owners 解析 + Applications 表 Owners 列显示 | — | 测试（验收 1–3） | ✓ |
| 2 | 迁移 CLI（dry-run / apply）+ 状态机去 `assigned` + Saved View 修正 + 角色撤销 | 1 | 测试（验收 4–6）+ 演示库 dry-run | ✓ |
| 3 | Portfolio 统计、Run health、Findings 分组、Owner 工作量、Scan runs 参数 | 1 | 测试（验收 7–9） | ✓ |
| 4 | 通知收件人、报表 Owners 列、种子数据与 Registry `owners` | 1 | 测试 | ✓ |
| 5 | Overview 改版 | 3 | 前端测试 + 浏览器 | ✓ |
| 6 | Findings + Runs 合并、Run detail 新路由、重定向、内部链接 | 3 | 前端测试 + 浏览器 | ✓ |
| 7 | Applications Owner 工作量与 Owners 编辑、Application Detail、Finding Detail | 1、3 | 前端测试 + 浏览器 | ✓ |
| 8 | 删除 Assign / System 接口与前端代码 | 5–7 | 测试（验收 10、12） | ✓ |
| 9 | Schema 清理迁移 `0004`（守卫）+ 升降级测试 | 2、8 | 测试（验收 11） | ✓ |

## 决议

| 问题 | 决定 |
|---|---|
| Critical / High / Medium 用哪个优先级 | 当前 Business Priority，未 Triage 时用 Scanner Severity 暂代（与 Findings 筛选、钻取结果一致） |
| `runs_30d` 是否只算默认分支 | 否，计该应用全部 Run（「扫描是否在跑」）；健康比例只看必需 workflow 的默认分支 |
| Owners 关联删除是否违反「不硬删除」 | Owner 关联是配置；完整前后列表写入审计事件，与假期配置同等处理（ADR 0014） |
| 部分匹配的应用是否设置 Owners | 设置已匹配的，同时标记 `owner_migration_required`，由管理员确认（PUT 后清零） |
| `app_owner` 旧授权是否撤销 | 撤销（`revoked_at`），与「不再授权」保持数据一致 |
| Findings 分组是否列出 0 匹配的应用 | 只列有匹配的；显式 `application_id` 指定的应用即使 0 匹配也列出（保证钻取可展开） |
| 展开的组内分页是否写 URL | 只写 `expand`；组内页码保存在页面状态（刷新回到第 1 页） |
| Owner 编辑入口 | Applications 表 Owners 单元格；Application Detail 的 People 卡复用同一编辑器 |
| Dev persona | `df2-owner` 与 `df2-coowner`（Priya Nair）为 datafabric2 双 Owner；`df2-dev`（Ken Wong）为无角色的前 Assignee；`pay-owner` 不变 |
