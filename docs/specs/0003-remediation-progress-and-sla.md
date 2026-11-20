# Spec 0003 — 整改进度、分 App 看板与 SLA 工作日策略

* Status: Superseded in page scope（2026-11-17；三 lane 与旧状态 / SLA 时钟由 [Spec 0008](0008-scan-presence-two-state-lifecycle.md) 取代，Applications 页面由 [Spec 0010](0010-v2-functional-scope-and-page-access.md) 取代；SLA 天数规则保留）
* PRD: §6.1、§6.5、§10.3、§11 · ADR: [0015](../adr/0015-remediation-progress-board.md)
* CONTEXT 新词: Remediation lane、Remediation board、Fix clock start

## 问题

管理者需要按 Application 查看 Finding 的处理阶段、负责人、轻重缓急和截止日期；现有 Overview 与 Applications 表格信息重复且进度不直观，现有修复 SLA 也不符合 C1/H5/M15/L30 香港工作日政策。

## 范围

做：内置 SLA 参数与开放 Finding 重算、Overview KPI/进度图、按 Application 的三 lane Finding 看板、Owner 标签与筛选。

不做：Finding Assignee、lane 拖拽、可编辑 Application 状态、无限看板分页、SLA policy 管理页面。

## 方案

### 数据

* `findings.fix_clock_started_at`：当前修复 SLA 周期的起点。普通 Finding 为首次发现，AI Review 为 Security/IT 确认，重开与 Risk Acceptance 到期时重置。
* 修复 SLA：Critical 1、High 5、Medium 15、Low 30 个香港工作日，Info 无；到期为第 N 个工作日 23:59:59 HKT。确认 SLA 维持 1/3/7/14 个香港工作日。
* Migration 0005 只增 nullable 列；受审计的 `recompute-sla-policy --apply` 从现有时间/状态历史回填开放 Finding。关闭历史的 due date 不重算。

### API

| 方法 / 路径 | 角色 | 请求 | 响应 |
|---|---|---|---|
| `GET /api/applications/remediation-board` | 任何可见用户 | `q`、`application_id`、`owner`、`priority`、`finding_type`、`sla_state`、`page`、`page_size` | `Page<ApplicationRemediationBoardOut>`；每项为 Application Portfolio + `to_do/in_progress/done {items,total}`，每 lane 最多 20 条 |

* `ApplicationPortfolioItem` 墏 `next_due_at`：开放 Finding 当前阶段有效 due 的最早值。
* lane 映射：To do = New/Triage/Reopened；In progress = In remediation/Ready for retest；Done = Closed/False positive/Risk accepted/Duplicate/Invalidated。
* 活跃 lane 排序：Priority Critical→Info，同 Priority 下 Overdue 优先、Due 升序（null 最后）、First seen 升序；Done 同样按 Priority，再按最近 `closed_at/updated_at`。
* `python -m sscc.worker recompute-sla-policy [--apply]` 默认 dry-run；仅开放 Finding，逐项写 `finding.sla_recomputed` 审计并可幂等重跑。

### 页面

| 页面 | 变化 |
|---|---|
| Overview KPI | 标题和值居中；≥1180 四列、681–1179 两列、≤680 单列；Critical 红、High 橙、Overdue 紫、Due soon 黄 |
| Application remediation | 每个 Application 一个 SVG 30 d progress 环；显示 completed/total、Owners、lane 数、Critical/High/Medium/Overdue；null 显示 `—` |
| Applications | 删除 Owner workload 与表格；每个 App 一张大卡片，头部显示 App、Owner 彩色全名标签、进度、风险、scan health、next due；内部三个 lane 与 Jira 风格 Finding 小卡 |
| Filters | Keyword、Application、Owner、Priority、Finding type、SLA、Clear；全部写 URL |

Owner 色由 oid 稳定映射到 token 色槽；当前 v2 仅 Dashboard Admin 可修改 Owners。小卡显示 Finding key、标题、Priority、具体 Status、Fix due、SLA/Overdue，点击进详情。超过 20 条显示 `View all N`。

响应：≥1024 三 lane；681–1023 App 卡内部横向滚动；≤680 lane 纵向堆叠，页面无横向溢出。

## 验收标准

1. 新 Finding 的 C/H/M/L fix due 分别是 1/5/15/30 个香港工作日，并跳过周末及配置假期。
2. AI Review、重开、Risk Acceptance 到期从正确的 Fix clock start 计算；Priority 降低不延长 due。
3. SLA 重算 dry-run 不落库；apply 只改开放 Finding，写审计、更新版本、重复执行为零变化；关闭历史不变。
4. Board 授权范围与筛选正确；三个 lane 覆盖所有当前 Finding Status；每 lane 最多 20 条并给出真实 total。
5. 活跃 Finding 按 Priority、Overdue、Due、First seen 稳定排序；更多项钻取 URL 保留相同筛选。
6. Overview 每个 Application 显示 30 d 环形进度；0 分母显示 `—`，不伪造 0%。
7. Applications 不再显示 Owner workload/Portfolio 表；每个 App 有独立三 lane 看板，Owner 标签可由管理员编辑。
8. KPI 在 1440/1280/719/390 宽度分别为 4/4/2/1 或可用的 token 驱动布局，文字居中、四种色调可辨。
9. 键盘可到达 Owner 编辑、Finding 卡与 View all；状态和图表有文本等价信息。

## 测试策略

* 后端：SLA 单元测试、重算 CLI、Board API 集成、授权/筛选/排序/上限。
* 前端：Overview 与 Applications 页面行为测试、Owner 编辑回归、null 与 overdue 表现。
* 浏览器：1440、1280、719、390；无页面级横向溢出，App 内横向滚动只出现在中宽区间。

## 工单

| # | 工单 | 阻塞于 | 验证方式 |
|---|---|---|---|
| 1 | SLA 工作日计算 + clock start + migration/CLI | — | 后端测试 |
| 2 | Board schema/service/API | 1 | API 测试 |
| 3 | Overview KPI 与环形进度 | 2 | 前端测试 + 浏览器 |
| 4 | Applications 分 App 看板、Owners、Filters | 2 | 前端测试 + 浏览器 |
| 5 | 文档、全量检查与重算运行手册 | 1–4 | 两组完整命令 |

