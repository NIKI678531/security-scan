# Security Scan Control Center（SSCC）产品需求文档（PRD）

> 版本：1.2（管理者视角改版）
> 日期：2026-11-04（Asia/Hong_Kong）
> 状态：草稿，待 Security/IT Product Owner 与 `datafabric2` Owner 确认
> 依据：[实施计划](plan/implementation-plan.md)、[GitHub 输入契约](input-contract.md)、
> 当前代码（`a3db0d6` 及工作区中“本地免登录”改动）、本地数据库 `backend/sscc-dev.db` 的实际内容。
>
> 每项需求标注与当前代码的对应关系：**已实现** / **部分实现** / **待实现**。
>
> 变更记录：
> - 1.2（2026-11-04）：管理者视角改版——导航收敛为四页、Scan Runs 并入 Findings、删除 System 页（[ADR 0013](adr/0013-management-information-architecture.md)）；
>   Application Owners（1–2 人）取代 Assignee 与 `assigned` 状态（[ADR 0014](adr/0014-application-ownership-replaces-assignment.md)）；
>   统一 Portfolio 统计与 30 天进度口径。实施见 [spec 0002](specs/0002-management-portfolio.md)。
> - 1.1（2026-11-04）：本地数据库版。

---

## 1. 产品概述

### 1.1 定位

SSCC 是一个内部安全整改工作台。它**自己不扫描**：定时从 GitHub Actions 下载安全扫描 workflow 的原始结果
（Artifact 中的 SARIF / JSON），存进本地数据库，再把它们变成有责任人、有期限、有证据、可审计的 Finding。

使用者是管理者：按 Application 看「谁负责、风险多少、过去 30 天推进了多少、扫描是否可信」。
责任人是 **Application Owners**（每个 Application 1–2 人），不再逐条分派 Finding（ADR 0014）。

工作分三段：

| 阶段 | 做什么 | 落到哪里 |
|---|---|---|
| Scan（采集） | 定时拉取 Workflow Run 和 Artifact，原始文件落盘 | `scan_runs`、`artifacts`、`backend/.sscc-blobs/` |
| Identify（识别） | 版本化 Parser 解析、数据质量校验、指纹去重 | `artifact_parses`、`observations`、`findings` |
| Track（追踪） | Application Owner 负责制、SLA、证据、复测、例外审批、关闭、重开、组合统计、报表、审计 | `application_owners`、`evidence`、`status_history`、`exception_*`、`audit_events`（`assignments` 只读保留历史） |

### 1.2 要解决的问题

1. **汇总报告会“说谎”。** 真实数据中 Semgrep SARIF 有 13 条结果，HTML 汇总显示 0 条（结果全部带 `nosemgrep`
   in-source suppression，且严重度只存在于 rule default 中）。SSCC 只认原始 SARIF/JSON，HTML 不作为数据源。
2. **Artifact 只保留 7 天。** 过期后扫描结果永久丢失，必须在过期前下载并本地留存。
3. **扫描结果没有人负责。** 结果散落在 GitHub Actions 页面里，没有责任人、期限、证据和关闭记录；
   旧设计中责任人有三个互不一致的来源（联系字段、Entra 组、分派记录），双人负责会被重复统计。
4. **看不到全局。** 管理层无法跨 Application 查看风险、逾期、SLA 达标情况、近 30 天整改进度与扫描健康。
5. **无法审计。** 没有办法还原“某次扫描发现了什么、谁在何时如何处理”。

### 1.3 目标与成功指标

| 目标 | 指标 |
|---|---|
| 扫描不漏 | 已登记 workflow 的 Run 100% 入库；Artifact 在过期前 100% 落盘 |
| 结果不丢 | 每个 Run 的原始记录数 = 导入 Observation 数；异常时显示数据质量状态，**绝不显示为 0** |
| 问题有人管 | 每个 active / official Application 有 1–2 位 Owner；未关闭 Finding 均有状态、Business Priority 和 SLA 到期日 |
| 整改在推进 | 每个 Application 的 30 d progress（`completed / total`，口径见 §6.1）可见；组合汇总累加分子分母，不平均百分比 |
| 时效 | Run 完成到 Finding 可见 ≤ 15 分钟（轮询周期）+ 处理时间 |
| 可审计 | 所有状态变更、审批、导出、重放都有追加式审计记录，哈希链校验通过 |

### 1.4 不做什么

- 不执行扫描，不重跑 workflow，不修改代码或配置；
- 不在 GitHub 上创建或修改 Issue、PR、Check（GitHub 权限全程只读）；
- 不自动修复漏洞，不提供单一综合安全分数；
- 不以 HTML 报告作为统计来源；
- 不在 SSCC 中展示完整 GitHub Job 日志；
- 手机端只读关键告警，不支持复杂编辑。

---

## 2. 部署形态

本期以**本地单机模式**运行，代码与目标 Azure 生产形态共用，通过环境变量切换。

| 组件 | 本地模式（本期） | 目标生产模式（Azure） | 状态 |
|---|---|---|---|
| 业务数据库 | SQLite 单文件 `backend/sscc-dev.db`（WAL） | Azure SQL Database | 已实现 |
| 原始 Artifact 存储 | 本地目录 `backend/.sscc-blobs/` | 私有 Blob Storage | 已实现 |
| 任务队列 | 数据库 `jobs` 表 | `jobs` 表 + Storage Queue 唤醒 | 已实现 |
| 同步触发 | **定时轮询**（本机无公网入口，Webhook 不可达） | Webhook + 定时轮询兜底 | 已实现（轮询） |
| GitHub 凭据 | Fine-grained PAT（推荐）或 GitHub App | GitHub App（私钥在 Key Vault） | PAT **待实现**，App 已实现但未安装 |
| 身份 | 免登录，匿名用户视为 Security Admin | Microsoft Entra ID SSO | 已实现（工作区改动） |
| 通知 | `log` 模式：写入 `notifications` 表，不外发 | Teams + Graph 邮件 | 已实现 |
| 进程 | API（uvicorn）+ Worker + 前端（Vite / nginx） | 三个 Container App | 已实现 |

---

## 3. 用户与角色

| 角色 | 典型用户 | 核心诉求 |
|---|---|---|
| Security Admin | Security/IT | Triage、定 Business Priority、关闭、审批例外、指定 Application Owners、重放导入、审计 |
| Application Owner | 应用负责人（每个 Application 1–2 人，来自 `application_owners`） | 看本应用风险与 30 天进度，开始整改、提交证据、申请复测、申请例外，作为 Owner 共同审批 Risk Acceptance，维护应用信息 |
| Management / Auditor | 管理层、审计 | 只读看组合统计、报表和审计记录 |

- **Assignee 角色已退役**（ADR 0014）：不再逐条分派 Finding；`assignee` / `app_owner` 旧授权、Entra `owner_group_id` /
  `member_group_id` 不再授予任何能力。历史 Assignment 只读保留。（已实现，spec 0002）
- Application Owners 由 Security Admin 在 Applications 页指定（1–2 人，Person 必须已存在）；新增立即生效，移除立即失效。（已实现，spec 0002）
- 权限矩阵详见 [rbac-matrix.md](rbac-matrix.md)。所有授权在服务端执行，越权访问返回 404。（已实现）
- **本地模式**下没有登录，所有访问者都是匿名 Security Admin。因此本地模式只能在本机使用（见 §12 安全要求）。

---

## 4. 核心概念

| 术语 | 含义 |
|---|---|
| Application | 被管理的业务系统，稳定 ID（如 `datafabric2`）。`tracking_mode=dry_run` 时结果不计入正式 KPI |
| Application Owners | 每个 Application 1–2 位责任人（`application_owners`），是责任与权限的唯一来源 |
| Owner group（Owner 组合） | 按 Owner 有序组合分组的统计单位；双 Owner 的 Application 作为一个组合行，不拆分重复计数 |
| Repository / Environment / Workflow | Application 下登记的 GitHub 仓库、环境（如 UAT）和必需的扫描 workflow（带预期频率和 Artifact 契约） |
| Scan Run | 一次 GitHub Workflow Run |
| Artifact | Run 上传的产物 zip；首次下载即按 SHA-256 落盘，之后不可改 |
| Observation | 某次 Run 对某个问题的一次观测，**事实字段不可改写** |
| Finding | 跨 Run 去重后的“一个持续存在、需要管理的问题”，携带当前状态、优先级、SLA；责任人为所属 Application 的 Owners |
| Scanner Severity / Business Priority | 扫描器原始严重度（不可改）/ Triage 后的业务优先级（改动需留痕） |
| 30 d progress | 30 天整改进度：期初仍 Open 与期间新出现的 Finding 中，当前已 Closed 的比例（口径见 §6.1） |
| Run health | 每条必需 workflow 最新默认分支 Run 的 Workflow / Artifact / Import / DQ 四步进度与结果 |
| DQ Status | 数据质量状态：Passed、Passed with warnings、Missing Artifact、Unsupported Schema、Partial Import、Data Quality Failed、Not Applicable |
| Preliminary | 非默认分支（PR / feature）的观测，不进入正式指标 |
| Exception | False Positive、Risk Accepted、Duplicate、Invalidated 四类例外，需审批 |

---

## 5. 信息架构

```text
左侧导航（Workspace，所有角色相同）
├── Overview          /                     Portfolio posture
├── Findings          /findings             按 Application 分组的 Findings + Run health + Runs 历史
│   ├── Finding Detail    /findings/:id
│   └── Run Detail        /findings/runs/:id
├── Applications      /applications         Owners、Owner 工作量、整改进度
│   └── Application Detail /applications/:id
└── Reports & Audit   /reports              Evidence and approvals

重定向：/scan-runs → /findings；/scan-runs/:id → /findings/runs/:id；/system → Not found
```

Scan Runs 已并入 Findings，System 页已删除（ADR 0013，spec 0002，已实现）。

全局约定（已实现，除特别说明）：

- 顶栏：产品名、环境徽标（非 production 时显示）、当前用户和角色；dev 模式下有 persona 切换器。
- 详情页有面包屑；列表筛选全部写入 URL，可分享、可回退。
- 时间统一显示 HKT，库内存 UTC。
- 列表服务端分页、排序；空状态、加载骨架、错误重试一致。
- Severity / Priority / Status 使用统一徽标；扫描器文本只按纯文本渲染（防 XSS）。
- **任何 DQ 异常都以状态显示，不能显示成“0 个问题”。** 比率分母为 0 时显示 `—`。

---

## 6. 页面需求

所有页面遵守 [design-system.md](design/design-system.md)：无副标题、无解释性小字、count-or-status。

### 6.1 Overview（`/`）— 已实现（spec 0002）

**目的**：一屏看清组合风险、每个 Application 的整改进度和扫描是否正常。只保留下面三个模块。

| 模块 | 内容 | 交互 |
|---|---|---|
| 页头 | Application 范围选择（默认 “All applications in my scope”）+ 不可点击徽标 `Last refreshed HH:MM HKT · Healthy / Delayed / Failing / Never synced` | 范围写入 URL |
| ① KPI（4 个） | Open critical、Open high、Overdue、Due soon | 点击进入带筛选的 Applications 看板并展开对应 Application |
| ② `Application remediation` 进度图 | 每个 Application 一张 30 d progress 环形图卡片，同时显示 Owners、lane 数与 Critical / High / Medium / Overdue | 默认 Critical↓ High↓ Overdue↓；指标进入 `/applications?application_id=X&expand=X&…` |
| ③ `Run health` | `Application｜Workflow｜Run｜Completed｜Progress｜Result｜Conclusion｜DQ Status`，每条必需 workflow 一行，显示最新默认分支 Run | 行可展开：最近 30 天最多 5 条异常 Run；Run 进入 `/findings/runs/:id` |

规则：

- 只统计 `official` 应用；显式选择 dry-run 应用时可在矩阵与 Run health 中查看，但 KPI 只累加选择中的 official 应用；
  选择中没有 official 应用时 KPI 显示 `—`。默认分支以外的观测（Preliminary）不计入。
- Critical / High / Medium 使用当前 Business Priority（未 Triage 时用 Scanner Severity 暂代，与 Findings `priority` 筛选同口径），
  并始终配图标：Critical 八边形、High 三角形、Medium 圆形。
- **30 d progress**：`t0 = now − 30 天`。分母 = t0 时仍为 Open 的 Finding（按 `status_history` 回放；历史 `assigned` 视为 Open）
  ＋ `first_seen_at` 在 `(t0, now]` 的 Finding；分子 = 上述集合中**当前**为 `closed` 的数量。重开未关、例外状态
  （False Positive、Risk Accepted、Duplicate、Invalidated）不计完成。分母为 0 时 `rate=null`，显示 `—`。
- **SLA met**：90 天窗口内关闭且有修复到期日的 Finding，`met / total`；**Closed 30 d**：30 天内关闭数。
- **Scans**：必需 workflow 中 `fresh` 的数量 / 必需总数、30 天内 Run 数（不分分支）、最差新鲜度。
- **Run health 进度**由 Workflow、Artifact、Import、DQ 四组状态映射（done / warn / active / failed / skipped / pending），
  不伪造百分比；**Result** 为该 Run 有效 Observation 的 Scanner Severity 计数，仅在已导入且 DQ 正常时显示，
  DQ 异常显示 `⊘ Not counted`，未导入显示 `Pending`。
- 30 天窗口按请求时刻滚动；组合汇总一律累加分子分母，不平均百分比。

### 6.2 Findings（`/findings`）— spec 0004

**目的**：按 Application 与必需 workflow 监测采集健康、结果状态和逐次 Run；Finding 整改浏览迁往 Applications 看板。

- **默认**最近 30 天（`within_days=30`）。筛选为关键词（workflow / run / branch / commit）、Application、Result、
  起止日期、Imported、Data quality；筛选写 URL。
- **分组**：`GET /api/scan-runs/groups` 只统计 active required workflow 的匹配 Runs。零命中 Application 隐藏，
  URL 显式选择的 Application 即使 0 命中也保留；未展开摘要沿用 Portfolio 布局，Application 名称与 Applications
  卡片同级、优先突出，`Matching runs` 显示命中数。宽屏摘要的状态图标、数字与 `Matching runs` 使用放大层级，窄屏回落以避免挤压。
- **Application 展开**（`expand=a,b`）：显示该应用全部 active required workflow。每行 health 始终取最新默认分支 Run，
  不受历史筛选影响，列为 Workflow、Run、Completed、Progress、Result、Conclusion、DQ Status。
- **Workflow 展开**（`expand_workflow=1,2`）：显示当前筛选下该 workflow 所有分支的 Run，按完成时间倒序独立分页；
  列为 Run、Branch · commit、Completed、Conclusion、Imported、Data quality。
- Saved View 使用 `page=scan_runs`，不保存分页与展开状态；旧 Finding View 保留但标为不兼容。
- 页面不显示 Finding 表或批量操作；单项 Finding 操作仍在详情页，写 API 保留兼容。Overview Run health 不变。

### 6.3 Run Detail（`/findings/runs/:id`）— 已实现（spec 0002 改路由）

面包屑 Findings › Application › Run。旧地址 `/scan-runs/:id` 重定向到此。

| 模块 | 内容 |
|---|---|
| Run | workflow、run number / attempt、event、branch、commit、关联 PR、actor、display title（如 `target=PRD`）、environment、各时间点、Job 结果、GitHub 链接 |
| Results | 原始记录数 vs 导入 Observation 数、DQ 状态、DQ 消息列表（code、级别、文件、说明） |
| Artifacts and parsers | 每个 Artifact / 文件：Parser 名称与版本、Schema · 工具版本、Raw、Parsed、状态、SHA-256；“copy” 类 Artifact 标明来源且不重复计数；过期 Artifact 标记 expired |
| Replay import | 仅 Security Admin。必须填写理由（≥ 5 字符），异步执行，幂等，写审计 |

只读页面，不展示 Job 日志。

### 6.4 Finding Detail（`/findings/:id`）— 已实现（spec 0002 调整）

**头部**：编号、标题、Business Priority、Scanner Severity、状态、类型、Application。

**主区（Tab）**：

| Tab | 内容 |
|---|---|
| Overview | Description、Recommendation、Details（位置、组件、仓库、环境、CWE、类别、规则、Scanner severity、Business priority、Security/IT 确认人、Duplicate of、关闭原因） |
| Observations | 全部观测：时间、所属 Run（链接 `/findings/runs/:id`）、分支（Preliminary 标记）、严重度来源（如 rule default）、Suppressed in source 标记、脱敏后的受控证据；可勾选观测用于 Split |
| Timeline | 状态变化、优先级变化、证据、例外，新到旧；历史 `assigned` 显示为 `Assigned (legacy)`，历史 Assignment 记录照常显示 |
| Evidence | 证据类型（PR、commit、部署、配置、扫描复测、人工验证、备注）、URI、hash、复测结果、可见性、提交人 |
| Exceptions | 例外申请与各审批人的决定 |
| Links | Merge、Split、Related、疑似重复建议 |

**侧栏**：

| 模块 | 内容 |
|---|---|
| Actions | 按状态机给出可执行动作：Triage、设 Priority、Start remediation（Triage → In remediation，Owner / Admin）、提交证据、请求复测、关闭、申请例外、Merge、Split。复测、例外、Invalidated、Closed 必须用表单并二次确认。**无分派操作** |
| Closure blockers | 列出关闭前仍缺的条件（修复证据、复测结果、Ready for Retest 提交记录） |
| SLA | 确认到期、修复到期、SLA 状态、逾期天数 |
| People | Application、Application Owners、Triage 人、复测申请人、关闭人 |

所有写操作带 `row_version` 乐观锁，冲突时提示刷新。

### 6.5 Applications（`/applications`）— spec 0003 / 0004

- 删除重复的 `Owner remediation workload` 与 Portfolio 总表。每个 Application 是一张独立大卡片，头部显示名称、
  Owners 彩色全名标签、30 d progress、风险、最早 Due 与扫描健康。
- 卡片默认收起，头部用三个大圆形数字显示筛选后的 `To do / In progress / Done` totals；`expand` 写 URL。
  展开后是三个 Finding lane；lane 由真实 Finding Status 映射，不可拖拽或手工修改。
  小卡显示编号、标题、Priority、具体 Status、Fix due 与 SLA 标签；Priority 高、Overdue、Due 早的项目排在前面。
- 卡片内 Application 名称是首要标题；宽屏摘要中的 Critical / High / Medium 图标与数字放大，移动端使用紧凑层级。
- 每 lane 首屏最多 20 条与真实总数；更多项目在 lane 内用 `Load more` 每次加载 20 条，保持风险排序且不重复。
- **Owners 编辑**（仅 Security Admin）：点击 App 名旁的 Owner 标签或 `+ Add owner` 打开多选，最多 2 人，显式 Save；
  409 提示「Application changed. Reload and retry.」并刷新。Owner 标签颜色按 Person oid 稳定映射。
- 筛选：关键词、Application、Owner、Priority、Status、Finding Type、SLA；全部写 URL，头部圆形计数与 lane 同口径。
  退役应用保留历史，停止采集。
- 新增应用（待实现）：当前只能用 CLI `sscc-seed --registry <json>` 导入 Registry 文档（含 `owners`），页面需提供
  “Register application” 向导，字段与 [onboarding-template.md](onboarding-template.md) 一致。

### 6.6 Application Detail（`/applications/:id`）— 已实现（spec 0002 调整）

| 模块 | 内容 |
|---|---|
| 关键指标 | 与 Portfolio 同口径：30 d progress、Open critical、Open high、Open medium、Backlog、Overdue、SLA met、Closed 30 d |
| Risk trend | 风险趋势图 |
| Priority × status | 热力矩阵，点击跳转 Applications 对应看板筛选 |
| Workflow coverage | 每条 workflow：仓库、是否必需、预期频率、最近 Run、最近导入、DQ、新鲜度 |
| People | Application Owners（Security Admin 可编辑，同 §6.5 编辑器）、升级联系人 |
| Repositories & environments | 登记的仓库（默认分支）和环境 |
| Notifications & policy | SLA tier、通知邮箱、Teams 配置 |
| Recent activity | 本应用的近期审计事件 |
| Edit… | 维护名称、描述、升级联系人、通知邮箱；Security Admin 另可改 status、tracking mode（dry_run → official）、SLA tier。写审计，带乐观锁 |

已删除：Current assignees、Business / Technical owner、Owner / Member Entra group、New 30 d、Last deploy。

待实现：在页面上维护 Repository、Environment 和 Workflow（预期频率、是否必需、Artifact 契约），目前只能通过 Registry JSON。

### 6.7 Reports & Audit（`/reports`）— 已实现

三个 Tab：

**Reports**：按 Application 范围生成，CSV / PDF 导出；每份导出带生成人、时间、筛选条件、数据覆盖范围和 `Internal Confidential` 水印，敏感代码默认排除，导出本身写审计。

| 报表 key | 名称 |
|---|---|
| `monthly-management` | 管理月报 |
| `sla-overdue` | SLA 与逾期（Owners 列替代 Assignee） |
| `risk-acceptance` | Risk Acceptance 清单 |
| `status-changes` | Finding 状态变化 |
| `closure-evidence` | 关闭证据 |
| `findings` | Finding 明细（Owners 列替代 Assignee） |
| `audit-events` | 审计事件（历史 Assignment 事件照常可见） |

**Approvals**：待审批例外列表（Finding、申请类型、理由、已有审批、申请时间），在此批准 / 驳回。Risk Accepted 需 Application Owner + Security/IT 双人审批，有效期 ≤ 365 天。

**Audit log**：按 Application、Target type、时间范围筛选；列为时间、操作人、动作、对象、Application、Request ID，可展开详情。Scan Run 目标链接到 `/findings/runs/:id`。

### 6.8 System 页（已删除，ADR 0013）

System / Data Sync 页及其手动管理端点（sync-status、sync、jobs、retry、backup、audit-chain、holidays）已删除。
保留 `GET /api/system/health` 供 Overview 徽标；Worker 的自动 reconcile、一致性检查、每日备份、审计链校验及对应 CLI
全部保留（见 §7.2、附录 B）。公司假期数据与内置香港日历保留，不提供产品内维护入口（见 §13 G14）。

---

## 7. 数据 Pipeline

### 7.1 总体流程

```mermaid
flowchart LR
    subgraph GitHub
        WF[3 条安全 workflow] --> RUN[Workflow Run]
        RUN --> ART[Artifact zip<br/>保留 7 天]
    end
    subgraph Worker[本地 Worker 进程]
        SCH[调度器] -->|每 15 分钟| REC[Reconcile]
        REC -->|INGEST_RUN 任务| Q[(jobs 表)]
        Q --> ING[Ingest：取 Run / Jobs / Artifact 列表]
        ING --> DL[下载 Artifact<br/>流式, ≤200MB, SHA-256]
        DL --> BLOB[(.sscc-blobs/<br/>内容寻址, 只写一次)]
        BLOB --> EX[安全解压]
        EX --> PS[版本化 Parser]
        PS --> DQ{数据质量闸门}
        DQ -->|通过| ENG[指纹去重<br/>Finding / Observation]
        DQ -->|异常| QR[隔离 + 通知<br/>不计入统计]
        SCH -->|每小时| SLA[SLA / 例外到期 / Stale 扫描]
        SCH -->|每分钟| NT[通知分发]
        SCH -->|每日 02:00 HKT| CC[一致性检查 + 审计链校验]
    end
    REC -.GitHub REST API 只读.-> RUN
    ING -.-> ART
    ENG --> DB[(sscc-dev.db)]
    QR --> DB
    SLA --> DB
    DB --> API[FastAPI] --> UI[React 页面]
    UI -->|用户操作| API --> DB
```

### 7.2 调度

Worker（`python -m sscc.worker run`）是常驻进程，每 2 秒检查一次到期任务。启动时会立即执行一次 reconcile；若当天 02:00 HKT 之后尚未做一致性检查，也会立即执行。

| 任务 | 频率 | 内容 | 状态 |
|---|---|---|---|
| Reconcile | 每 15 分钟（`SSCC_RECONCILE_INTERVAL_MINUTES`） | 对每条已登记 workflow 列出最近 48 小时（`SSCC_RECONCILE_LOOKBACK_HOURS`）的 Run，发现新 Run / 未完成 / 重试次数增加 / 之前出错的 Run 即入队 | 已实现 |
| 一致性检查 | 每日 02:00 HKT 后一次 | 回看 7 天 reconcile；对最近 7 天 DQ 通过的 Run 重新计数 Observation，不一致则标 DQ Failed；校验审计哈希链 | 已实现 |
| SLA sweep | 每小时 | 计算临近到期 / 逾期，触发提醒与升级；Risk Accepted 到期自动回 Triage；必需 workflow 超期未见新 Run 标 Stale | 已实现 |
| 通知分发 | 每 60 秒 | 发送 pending 通知（本地为 log 模式） | 已实现 |
| 队列积压指标 | 每 5 分钟 | 统计 jobs 各状态数量 | 已实现 |
| 数据库备份 | 每日 03:00 HKT | `VACUUM INTO` 到 `SSCC_BACKUP_DIR`，保留 30 份（Artifact 目录增量复制仍待实现）；手动备份只走 CLI `worker backup`，无产品内入口（ADR 0013） | 已实现（数据库） |

调度结果（最近 reconcile、连续失败次数）只在 Overview 徽标与 Worker 日志中可见；dead-letter 通过日志与 CLI 排查（[runbooks](runbooks/)）。

### 7.3 单个 Run 的导入步骤

| # | 步骤 | 关键规则 |
|---|---|---|
| 1 | 发现 | Reconcile 按 workflow ID 列出 Run，入队 `INGEST_RUN`，去重键 `ingest:{repo}:{run}:{attempt}` |
| 2 | 取 Run | `GET /repos/{o}/{r}/actions/runs/{id}`；workflow 未登记则忽略；upsert `scan_runs`。未完成（如 PRD 等审批）→ 15 分钟后重试 |
| 3 | 取 Jobs | `GET …/runs/{id}/jobs?filter=latest`，记录每个 Job 的结论，用于判断哪些 Artifact 是“应有的” |
| 4 | 列 Artifact | `GET …/runs/{id}/artifacts`，upsert `artifacts`。无 Artifact 时：产出 Job 都被跳过 → **Not Applicable**；完成不到 30 分钟 → 等待，5 分钟后重试；否则 → **Missing Artifact**（隔离、通知） |
| 5 | 下载 | `GET …/artifacts/{id}/zip` 跟随 302 到签名 URL 流式下载（不转发 token），≤ 200 MB，计算 SHA-256；落盘到 `artifacts/{repo_id}/{run_id}/{artifact_id}/{sha256}.zip`，已存在则不覆盖。已过期 → 标 expired |
| 6 | 契约校验 | 按 Registry 的 `expected_artifacts` 判断 required / copy / `required_when_jobs`；copy 类只存档不解析，避免同一扫描计数两次；未登记 Artifact 仍解析但告警 `artifact.unregistered` |
| 7 | 安全解压 | 支持嵌套 zip；≤ 5000 个成员、解压后 ≤ 500 MB、压缩比 ≤ 200；拒绝路径穿越和符号链接 |
| 8 | 解析 | 按内容识别 Parser；`*.marker.json`、`post-uat-pentest-report.json` 只用于交叉核对；HTML / MD / TXT 忽略 |
| 9 | 数据质量闸门 | 见 §7.6，得出 Run 的 DQ 状态 |
| 10 | 入库 | DQ 通过 → 生成 Observation，按指纹合并到 Finding，计算 SLA，触发通知；DQ 异常 → 整个 Run 隔离，不更新正式统计 |
| 11 | 审计 | 每个导入结果、隔离、重放都写 `audit_events` |

### 7.4 Run 的三个状态字段

| 字段 | 取值 |
|---|---|
| `ingest_status` | queued → waiting_artifacts → imported / quarantined / skipped / error |
| `artifact_status` | pending → present / missing / expired / not_expected |
| `dq_status` | pending → passed / passed_with_warnings / missing_artifact / unsupported_schema / partial_import / failed / not_applicable |

### 7.5 首期数据源：`csop-ai/datafabric2`

| Workflow（ID） | 触发 | 预期频率 | 需解析的 Artifact | 仅存档（copy） |
|---|---|---|---|---|
| CI Security Build Pipeline（310525146） | push / PR 到 main、手动、被 CD 调用 | 168 h | `ci-security-reports-package`（嵌套 zip：Gitleaks、Semgrep、Trivy SARIF） | — |
| CD Security Scan Release Pipeline（363877354） | 仅手动，`target=UAT/PRD` | 336 h | `dynamic-security-report`（ZAP JSON）、`penetration-test-report`（Claude Code review JSON），各自在对应 Job 运行时才要求 | `ci-static-security-reports`、`*-fallback-*` |
| Daily UAT Security Scan（364966805） | 每日 00:00 HKT | 24 h | `daily-uat-penetration-test-report`（在对应 Job 运行时要求） | `daily-uat-static-*`、`daily-uat-dynamic-*` |

Daily workflow 在过去 24 小时没有成功的 PRD 发布时会跳过全部 Job，记为 **Not Applicable**（算作“按时触发”，不算 Missing、不算 0）。

### 7.6 Parser 与数据质量

| Parser | 输入 | 状态 |
|---|---|---|
| SARIF | Semgrep、Trivy、Gitleaks | 已实现 |
| Trivy JSON / Gitleaks JSON | 对应 JSON 输出 | 已实现 |
| ZAP JSON | ZAP baseline `-J`，与 marker 计数交叉核对 | 已实现 |
| Claude Code review | `claude-pentest-review.json` | 已实现 |
| Codex Security | `security-scan` skill 输出（其他应用用） | 已实现 |

数据质量检查（任一失败都不得显示为 0）：

- Artifact 存在、可下载、可解压；
- 文件可识别且 schema 受支持（否则 Unsupported Schema，保存原件、停止写 Finding）；
- 原始记录数 = 解析数（否则 Partial Import / Failed）；
- 严重度可从 result、rule default 或工具字段解析（Semgrep 13 条回归用例）；
- 位置 / endpoint / package 可解析；
- marker 计数与重新计算结果一致；
- AI Review 状态非 completed 时告警 `ai.not_completed`，不能当成“0 个 AI 发现”；
- 重放后数量保持一致。

### 7.7 Finding 引擎

- **指纹**（带 `fingerprint_version`，升级算法不改旧 ID）：

  | 类型 | 指纹组成 |
  |---|---|
  | SAST | 仓库、规则 / CWE、标准化文件路径、symbol、代码片段 hash |
  | Secret | 仓库、Secret 类型、文件、**带密钥的不可逆 hash**（不存明文） |
  | Dependency | 仓库、生态、包、CVE / advisory、manifest |
  | DAST | 应用、环境、标准化 endpoint、方法、参数、规则 / CWE |
  | AI Review | 仓库、类别 / CWE、组件、位置、语义签名 |

- 默认分支观测进入正式 Backlog；PR / feature 分支观测标 Preliminary，不计入正式指标；
- DAST Finding 绑定环境，UAT 与 Production 不合并；
- 已关闭 Finding 再次出现 → 自动 Reopened，保留历史；
- In-source suppression（如 `nosemgrep`）仍作为 Finding 追踪，直到 Security/IT 批准 False Positive（策略待确认，见 §14）；
- Observation 事实不可改写；Merge / Split / Parser 升级重放只追加 `observation_corrections`。

### 7.8 失败、重试与重放

| 情况 | 处理 |
|---|---|
| 任务异常 | 最多 6 次，指数退避（2^n 分钟），之后进入 dead-letter |
| GitHub rate limit 剩余 < 200 | 暂停到重置时间再继续 |
| Reconcile 连续失败 3 次 | 发出 `github_sync_failing` 通知 |
| Artifact 已过期 | 标 expired，Run 进入 DQ 异常，不显示为 0 |
| Parser 修复后 | 管理员在 Run Detail（`/findings/runs/:id`）或 CLI 发起重放（`replay --scan-run-id N --reason …`），按 Artifact + parser version 幂等 |
| 无凭据 / 离线 | 用 `gh run download` 手工下载后，`sscc.worker import-local` 导入，走同一条处理路径 |

### 7.9 时效约束（本地模式特别注意）

- Artifact 只保留 **7 天**。Worker 所在机器停机超过 7 天，期间的扫描结果将**永久丢失**（Run 元数据仍可补回）。
- 要求：Worker 常驻运行（开机自启、崩溃自动重启）；机器至少每天在线一次。
- 停机恢复后：启动时的 reconcile 只回看 48 小时，当天的一致性检查会补到 7 天。待实现：reconcile 回看窗口改为“自上次成功以来，上限 7 天”，开机即补齐。

---

## 8. 本地数据库

### 8.1 定位与文件

| 项 | 值 |
|---|---|
| 数据库 | `C:\Development\security-scan\backend\sscc-dev.db`（SQLite 3，WAL 模式，伴随 `-wal`、`-shm` 文件） |
| 原始 Artifact | `C:\Development\security-scan\backend\.sscc-blobs\artifacts\…`（数据库只存 `local://` URI 和 SHA-256） |
| Schema 管理 | Alembic（spec 0002 后 head：`0004`；`0003` 新增 `application_owners`，`0004` 清理旧 assignee / owner 字段，需先执行迁移 CLI，见附录 B），启动前执行 `alembic upgrade head` |
| 版本控制 | `*.db`、`*.db-wal`、`*.db-shm`、`.sscc-blobs/` 均已在 `.gitignore`，**禁止提交**（含真实漏洞信息） |
| 连接配置 | `SSCC_DATABASE_URL`。当前默认值 `sqlite:///./sscc-dev.db` 是**相对路径**，取决于启动目录；要求改为绝对路径，保证 API、Worker、CLI 读写同一个文件 |

### 8.2 当前内容（2026-11-04 快照）

当前库中全部是 `sscc-seed --demo` 生成的**合成数据**，不是从 GitHub 同步来的：

| 表 | 行数 | 说明 |
|---|---:|---|
| applications | 2 | `datafabric2`（official）、`payments-portal`（dry_run） |
| scan_runs | 115 | Run ID 为 `17000000xxx`，均为合成 |
| artifacts / artifact_parses | 100 / 314 | 合成 Artifact，已落盘 |
| observations / findings | 720 / 35 | 21 New、6 Assigned、2 Closed、2 Risk Accepted 等（6 个 `assigned` 由迁移 CLI 转为 In remediation，见附录 B） |
| audit_events | 245 | 含哈希链 |
| jobs | 0 | Worker 未接 GitHub |

真实同步前必须处理（见 §14 D2）：合成数据中的仓库 ID、安装 ID 与真实值不同，且同样占用了 `datafabric2` 这个 Application ID，直接混入真实数据会污染 KPI 和审计。

### 8.3 数据表与读写归属

| 分组 | 表 | 谁写入 | 写入规则 |
|---|---|---|---|
| 注册配置 | `applications`、`repositories`、`environments`、`workflows` | CLI `sscc-seed --registry`；API（编辑 Application） | 可更新；`applications` 带乐观锁；退役不删除 |
| | `application_owners` | API（`PUT /api/applications/{id}/owners`，仅 Security Admin）；CLI（Registry、迁移、种子） | 每个 Application 1–2 人，整组替换；完整前后列表写审计 `application.owners_changed`，同时刷新 Application `row_version` |
| 采集 | `scan_runs`、`artifacts`、`artifact_parses`、`webhook_deliveries` | Worker | 按唯一键 upsert（repo+run、run+artifact、artifact+file+parser version），可重复执行 |
| 识别 | `observations` | Worker | 只插入；事实字段不可改，只有 `finding_id` 可随 Merge / Split 变化 |
| | `observation_corrections` | Worker / API | **只追加** |
| | `findings`、`finding_links` | Worker（新建、Last seen、Reopen）；API（用户操作） | 可更新，带乐观锁；不硬删除，错误数据走 Invalidated |
| 整改流程 | `evidence`、`exception_requests` | API | 可更新（审批状态），不删除 |
| | `assignments` | 无（迁移 CLI 写一次 `ended_at`） | **只读保留**的分派历史（ADR 0014） |
| | `status_history`、`priority_changes`、`exception_decisions` | API / Worker | **只追加** |
| 审计 | `audit_events` | API / Worker / CLI | **只追加**，哈希链（`prev_hash` → `hash`） |
| 通知 | `notifications` | Worker / API | 按 `dedupe_key` 唯一；记录发送状态 |
| 身份 | `people` | API（登录时缓存）；CLI（Registry owners） | Owner 选择与通知收件人的目录缓存 |
| | `user_roles` | API / CLI | 仅 `security_admin`、`auditor` 生效；`assignee` / `app_owner` 由迁移 CLI 写 `revoked_at`，不删除 |
| 平台 | `holidays` | Registry 加载（香港公众假期） | 现有公司假期保留；产品内无维护入口（ADR 0013，见 §13 G14） |
| | `jobs`、`sync_state` | Worker | 队列和同步状态 |
| | `saved_views` | API；迁移 CLI（去掉 `assignee`、`status=assigned` → `in_remediation`） | 个人视图 |

### 8.4 读取方式

| 方式 | 用途 | 状态 |
|---|---|---|
| Web 页面 → REST API | 主要使用方式 | 已实现 |
| REST API `/api/*` | 脚本集成；dev 下 OpenAPI 文档在 `/api/docs` | 已实现 |
| 直接只读 SQL | BI、临时分析。用只读方式打开：`file:sscc-dev.db?mode=ro`（Python / sqlite3 CLI / DB Browser 只读模式）。WAL 下读不阻塞写 | 可用 |
| CSV / PDF 导出 | 报表，带水印和审计 | 已实现 |

### 8.5 写入方式与约束

合法写入路径只有三条：**Worker**（采集与自动规则）、**API**（用户操作）、**CLI**（Registry 导入、重放、离线导入、种子数据、Ownership 迁移）。

- **禁止用 SQL 直接改业务表。** 直接写会绕过审计、哈希链、乐观锁和 SLA 重算，审计链校验会失败。确需修数据时走 [runbook](runbooks/finding-merge-split.md) 或新增受控 CLI 命令，事后执行 `verify-audit-chain`。
- **只追加约束在 SQLite 上尚未落到数据库层**（待实现）：Azure SQL 已有触发器，SQLite 没有。需为 `audit_events`、`status_history`、`priority_changes`、`exception_decisions`、`observation_corrections` 增加 `BEFORE UPDATE / DELETE … RAISE(ABORT)` 触发器，并为 `observations` 的事实字段增加不可改触发器。

### 8.6 并发与可靠性

- API 和 Worker 是两个进程，共享同一个文件：WAL 模式下多读单写。
- 同一时间只运行**一个** Worker 进程。
- 忙等待：目前依赖 Python sqlite3 默认 5 秒超时；要求显式配置（建议 30 秒），并保持导入事务短小，24 小时运行不得出现 `database is locked`（待实现）。
- 数据库和 Artifact 目录只能放在本地磁盘，不能放在 OneDrive 等同步目录或网络共享上。

### 8.7 备份与恢复（数据库部分已实现，spec 0001；产品内入口按 ADR 0013 删除）

- 每日在线备份：`VACUUM INTO '<SSCC_BACKUP_DIR>/sscc-YYYYMMDD-HHMMSS.db'` 并做 `integrity_check`，不能在运行时直接复制 `.db` 文件（WAL 中的数据会丢）；（已实现）
- Artifact 目录内容寻址、只写不改，增量复制即可；（待实现）
- 保留 `SSCC_BACKUP_KEEP`（默认 30）份；RPO 24 小时；（已实现）
- 恢复演练：还原 → `alembic current` → `verify-audit-chain` → `consistency-check`，参照 [backup-restore-drill.md](runbooks/backup-restore-drill.md)；
- CLI `python -m sscc.worker backup`，Worker 每日 `SSCC_BACKUP_HOUR_HKT`（默认 03:00）调度；最近备份结果写入 `sync_state` 与 Worker 日志，无产品内 **Backup now**。（已实现）

### 8.8 数据保留与容量

- Finding、状态、审批、审计保留 7 年；原始 Artifact 至少 1 年；
- 容量估算：CI 报告包约 210 KB / 次，按每日 1–3 次计，Artifact 每年约 0.1–0.3 GB；数据库每年约数百 MB 以内，SQLite 足够支撑单应用和少量应用。超过约 20 个应用或需要多人并发写时，迁移到 Azure SQL（代码已支持）。

---

## 9. GitHub 接入

### 9.1 访问范围（只读）

| 接口 | 用途 |
|---|---|
| `GET /repos/{o}/{r}/actions/workflows/{id}/runs` | 列出 Run |
| `GET /repos/{o}/{r}/actions/runs/{id}` | Run 详情 |
| `GET /repos/{o}/{r}/actions/runs/{id}/jobs` | Job 结论 |
| `GET /repos/{o}/{r}/actions/runs/{id}/artifacts` | Artifact 列表 |
| `GET /repos/{o}/{r}/actions/artifacts/{id}/zip` | 下载 Artifact |

代码中不存在任何写接口。不需要 Contents 权限（不读源码）。

### 9.2 凭据

| 方式 | 适用 | 所需权限 | 状态 |
|---|---|---|---|
| GitHub App | 生产 | Metadata: Read、Actions: Read（Checks / Pull requests: Read 可选） | 已实现，**App 尚未安装**，`installation_id` 未知 |
| Fine-grained PAT | 本地模式 | 资源归属 `csop-ai`，仅 `datafabric2` 仓库；Actions: Read、Metadata: Read；有效期 ≤ 90 天 | **待实现**：新增 `SSCC_GITHUB_TOKEN`，设置后不再需要 `installation_id`；组织可能需要审批 PAT |

凭据只放 `.env`（已 gitignore）或系统凭据管理器，不写进数据库和日志。PAT 到期前 14 天由 Worker 写日志并发通知（System 页已删除，ADR 0013；待随 PAT 实现）。

### 9.3 其他

- Webhook：本地无公网入口，关闭；完全依赖轮询，最长延迟 15 分钟。
- 用量估算：3 条 workflow × 每 15 分钟 1 次列表 ≈ 12 次 / 小时，每个新 Run 约 4 次 + Artifact 下载，远低于 5000 次 / 小时的限额。

---

## 10. 业务规则

### 10.1 Finding 生命周期（spec 0002，ADR 0014）

```mermaid
stateDiagram-v2
    [*] --> New
    New --> Triage: Security Admin
    Triage --> InRemediation: Start remediation（Owner / Admin）
    InRemediation --> ReadyForRetest: Request retest（Owner / Admin，需修复证据）
    ReadyForRetest --> Closed: Security Admin（关闭条件满足）
    ReadyForRetest --> InRemediation: 复测失败（Owner / Admin，理由必填）
    InRemediation --> Triage: Security Admin（理由必填）
    Closed --> Reopened: 同一指纹再次出现 / Security Admin
    Reopened --> Triage
    Triage --> FalsePositive
    Triage --> RiskAccepted
    Triage --> Duplicate
    RiskAccepted --> Triage: 到期
```

- `assigned` 状态已退役：迁移 CLI 把现存 `assigned` Finding 转为 `in_remediation`；`status_history` 中的历史 `assigned`
  不改写，Timeline 显示 `Assigned (legacy)`。（已实现，spec 0002）
- 例外申请来源：New、Triage、In remediation、Reopened；复测申请来源：In remediation。
- 系统自动：创建 New、更新 First / Last seen、Reopen、计算 SLA、Risk Accepted 到期回 Triage。
- 系统**不会**自动：设 False Positive、批准 Risk Accepted、关闭、降低 Business Priority、删除审计。
- 关闭前必须有：修复证据（PR / commit / 部署 / 配置）、扫描器复测或人工验证记录、Ready for Retest 的提交人与时间、Security/IT 关闭人与理由。

### 10.2 例外

| 类型 | 规则 |
|---|---|
| False Positive | Security/IT 审批，理由必填 |
| Risk Accepted | 该 Application 的一位 Owner + Security/IT 双人审批（同一人不能同时充当两方），到期日必填（≤ 365 天），到期前 14 天和 3 天提醒 |
| Duplicate | 必须关联主 Finding |
| Invalidated | 仅用于数据错误，管理员填写理由 |

### 10.3 SLA

| Priority | 确认时限 | 修复时限 |
|---|---:|---:|
| Critical | 1 个香港工作日 | 1 个香港工作日 |
| High | 3 个香港工作日 | 5 个香港工作日 |
| Medium | 7 个香港工作日 | 15 个香港工作日 |
| Low | 14 个香港工作日 | 30 个香港工作日 |
| Info | 按 Backlog 管理 | 无 |

AI Review 的修复时限从 Security/IT 确认开始计算；严重度升高重新通知，降低不延长原 SLA。详见 [sla-policy.md](sla-policy.md)。

### 10.4 通知事件

新 Critical / High、Priority 升高、临近 SLA、逾期（Medium / Low 逾期 7 天升级）、Ready for Retest、Reopened、
Risk Acceptance 即将到期 / 已到期、Workflow Stale、Missing Artifact、DQ Failed、GitHub 同步连续失败、待审批例外。
按“事件 + 对象 + 收件人 + 时间窗”去重。本地模式只记录不外发。

收件人（spec 0002）：该 Application 的 Owners 中有 email 的人（去重），按事件另加 Security/IT 邮箱与 Teams 频道；
不再发给 Assignee 或 Technical Owner 联系邮箱。

---

## 11. 接口清单（spec 0002 后）

| 方法 / 路径 | 用途 |
|---|---|
| `GET /api/config`、`GET /api/me` | 客户端配置、当前用户（`app_roles` 只含 `app_owner` / `auditor`） |
| `GET /api/people?q=` | 人员选择（仅 Security Admin，用于指定 Owners；非管理员 403） |
| `GET /api/overview?application_id=` | Overview：`kpis`（Open critical / high、Overdue、Due soon，无 official 应用时为 null）、`applications`（ApplicationPortfolioItem）、`run_health` |
| `GET /api/run-health?application_id=` | 每条必需 workflow 最新默认分支 Run 的四步进度、Result（DQ 异常为 null）与最近 30 天最多 5 条异常 Run |
| `GET /api/scan-runs/groups` | active required workflow 的匹配 Runs 按 Application 分组，返回 Portfolio + `matched` |
| `GET /api/scan-runs`、`GET /api/scan-runs/{id}`、`POST /api/scan-runs/{id}/replay` | Run 列表（`conclusion` CSV、`import_state` 分类、DQ、时间、`workflow_id` 与分页）、详情、重放；路径不变 |
| `GET /api/findings`、`GET /api/findings/{id}` | Finding 列表（无 `assignee` 参数与字段）、详情（含 `owners`、历史 `assignments`） |
| `GET /api/findings/groups` | 按 Application 分组分页，接受 Finding 筛选，返回 `{ application: ApplicationPortfolioItem, matched }` |
| `POST /api/findings/{id}/transition`、`/priority`、`/evidence`、`/retest`、`/exceptions`、`/merge`、`/split` | Finding 操作 |
| `POST /api/findings/bulk` | 批量设优先级 / 请求复测（`assign` 已移除） |
| `GET /api/exceptions`、`POST /api/exceptions/{id}/decision` | 例外审批 |
| `GET/POST/DELETE /api/saved-views` | 保存视图 |
| `GET /api/applications` | ApplicationPortfolioItem 列表 |
| `GET /api/applications/remediation-board`、`GET /api/applications/{id}/remediation-lanes/{lane}` | 分 App 三 lane 看板与 lane 内风险顺序分页 |
| `GET /api/applications/owner-workloads` | 按 Owner / Owner 组合聚合的工作量 |
| `GET/PATCH /api/applications/{id}` | Application 详情与维护 |
| `PUT /api/applications/{id}/owners` | `{ row_version, owner_oids }` 指定 1–2 位 Owner（仅 Security Admin）；404 / 403 / 422 / 409；审计 `application.owners_changed` |
| `GET /api/reports`、`GET /api/reports/{key}` | 报表与导出 |
| `GET /api/audit-events` | 审计查询 |
| `GET /api/system/health` | Overview 徽标：最后同步时间与健康状态 |
| `POST /api/webhooks/github` | Webhook（本地关闭） |
| `GET /health/live`、`GET /health/ready` | 健康检查 |

已删除（返回 404，ADR 0013 / 0014）：`POST /api/findings/{id}/assign`、bulk `assign`、`/api/admin/sync-status`、
`/api/admin/sync`、`/api/admin/jobs`、`/api/admin/jobs/{id}/retry`、`/api/admin/backup`、`/api/admin/audit-chain`、
`/api/admin/holidays`。审计链校验改用 CLI `verify-audit-chain`（Worker 每日自动执行）。

`ApplicationPortfolioItem`：`id`、`name`、`status`、`tracking_mode`、`owner_migration_required`、`owners[]`、
`progress_30d { completed, total, rate }`、`open_critical`、`open_high`、`open_medium`、`backlog`、`overdue`、
`sla { met, total, rate }`（90 天）、`closed_30d`、`scans { healthy_required, required_total, runs_30d, freshness }`、`row_version`。
口径见 §6.1，完整契约见 [spec 0002](specs/0002-management-portfolio.md)。

---

## 12. 非功能需求

| 类别 | 要求 |
|---|---|
| 性能 | 列表和 Overview API p95 < 2 秒；筛选首屏 < 3 秒 |
| 时效 | Run 完成到 Finding 可见 ≤ 15 分钟 + 处理时间（Worker 在线时） |
| 安全 | Secret 只存脱敏值和带密钥 hash；日志不含 token；扫描器文本按纯文本渲染；CSV 注入转义；压缩炸弹 / 路径穿越防护 |
| 安全（本地） | 免登录模式下 API 和前端只监听 `127.0.0.1`；**`SSCC_AUTH_MODE=none` 必须在 UAT / Production 启动时被拒绝**（当前只拒绝了 `dev`，待实现） |
| 可审计 | 所有写操作带 request ID、写审计；审计哈希链每日校验 |
| 时区 | 显示 HKT，存储 UTC；工作日按香港日历 + 公司假期 |
| 语言 | 界面英文，文档中文 |
| 设备 | 桌面优先；平板可查看和简单操作；手机只看关键告警 |

---

## 13. 现状与差距

| # | 差距 | 影响 | 优先级 |
|---|---|---|---|
| G1 | GitHub 只支持 App 凭据，App 未安装 → 本地无法定时下载 Artifact | 核心功能不可用 | P0 |
| G2 | 本地库是 demo 合成数据 | 与真实数据混用会污染 KPI 和审计 | P0 |
| G3 | `SSCC_AUTH_MODE=none` 未限制在 dev / test | 误配到 UAT / Production 时任何人都是 Security Admin | P0 |
| G4 | Worker 没有开机自启 / 崩溃重启（Windows 本机） | 停机超过 7 天永久丢失结果 | P1 |
| G5 | SQLite 缺少只追加触发器 | 审计和历史可被直接 SQL 篡改（事后可被哈希链发现） | P1 |
| G6 | ~~无备份命令和每日备份~~ 已实现（`worker backup` + 每日调度；产品内入口按 ADR 0013 删除） | — | 已关闭 |
| G7 | ~~无 System / Data Sync 页面~~ spec 0001 实现后，System 页已按 ADR 0013 删除；可观测性靠 Overview 徽标、Run health 与 Worker 日志 / CLI | — | 已关闭 |
| G8 | 数据库 URL 为相对路径 | 不同目录启动会读写不同的库 | P2 |
| G9 | 停机恢复后 reconcile 只回看 48 小时 | 依赖当日一致性检查才补齐 7 天 | P2 |
| G10 | `docker-compose.yml` 使用命名卷 `/data/sscc.db`，与 `backend/sscc-dev.db` 不是同一个库 | 两种启动方式数据不一致 | P2 |
| G11 | SQLite 忙等待超时未显式配置 | 并发写时可能 `database is locked` | P2 |
| G12 | Application / Workflow 注册无页面，只能 CLI | 接入新应用门槛高 | P2 |
| G13 | ~~免登录模式下 Findings 默认视图 “My open” 无意义~~ 已关闭：Findings 默认 Open 并按 Application 分组（spec 0002） | — | 已关闭 |
| G14 | 公司假期无维护入口（`/api/admin/holidays` 已删除），只能保留现有数据与内置香港日历 | 新增公司假期需新的受控 CLI | P3 |
| G15 | dead-letter 任务无产品内可视化与重试（System 页已删除） | 只能通过 Worker 日志与 CLI 发现、处理 | P3 |
| G16 | 存量库升级需按顺序执行 `alembic upgrade 0003` → 迁移 CLI → 处理被标记的应用 → `alembic upgrade head`（附录 B） | 顺序错误时 `0004` 守卫拒绝执行 | P1（一次性） |

---

## 14. 待决策事项

| # | 问题 | 选项 | 建议 |
|---|---|---|---|
| D1 | 本地模式用哪种 GitHub 凭据？ | Fine-grained PAT / 尽快安装 GitHub App | 先用 PAT 打通本地同步，生产仍用 App |
| D2 | 现有 demo 库怎么处理？ | 改名为 `sscc-demo.db` 留作演示，重建干净的 `sscc-dev.db` 并导入真实 Registry / 保留 demo 并叠加真实数据 | 前者；后者会混淆数据，不可接受 |
| D3 | In-source suppression（`nosemgrep`）如何处理？ | 继续作为 Finding 追踪直到批准 False Positive / 导入时给不同初始状态 | 由 Security/IT 决定（[input-contract.md](input-contract.md) §4.1） |
| D4 | 本地模式是过渡还是长期？ | 过渡到 Azure / 长期本地 | 影响 G4–G7 的投入深度 |
| D5 | Worker 跑在哪台机器？ | 个人电脑 / 常开的服务器或 VM | 常开机器；个人电脑关机超过 7 天会丢数据 |
| D6 | 本地是否需要多人访问？ | 仅本机 / 局域网多人 | 多人访问必须开启 Entra 登录，不能用免登录模式 |
| D7 | 本地是否外发通知？ | 仅记录 / 开启 Teams webhook | 先仅记录 |

已决（spec 0002，2026-11-04）：

| # | 问题 | 决定 |
|---|---|---|
| R1 | 责任人模型 | Application Owners（1–2 人）取代 Finding 分派与 Assignee 角色（ADR 0014） |
| R2 | 导航与 System 页 | 四个导航页；Scan Runs 并入 Findings；System 页与手动管理端点删除（ADR 0013） |
| R3 | Critical / High / Medium 用哪个优先级 | 当前 Business Priority，未 Triage 时用 Scanner Severity 暂代；Run Result 用 Scanner Severity |
| R4 | Overview 统计范围 | 只统计 official 应用；显式选择的 dry-run 应用可查看但不进入组合 KPI |
| R5 | 无法映射 Owner 的应用 | 标记 `owner_migration_required`，仅管理员处理；active / official 应用全部处理前不执行 Schema 清理 |
| R6 | 公司假期维护 | 现有数据与内置香港日历保留，不提供产品内维护入口（G14） |
| R7 | Reports & Audit | 保留；Finding 明细用 Owners 替代 Assignee，审计中历史 Assignment 事件保留 |

---

## 15. 验收标准

### 15.1 本地数据同步

1. 配置凭据并启动 Worker 后，15 分钟内三条 workflow 最近 48 小时的 Run 全部入库，Artifact 落盘并记录 SHA-256。
2. CI Run 的原始记录数 = 导入 Observation 数（真实样本 20 = 20）。
3. Daily workflow 被闸门跳过的 Run 显示 Not Applicable，不是 Missing、不是 0。
4. 再次执行 reconcile / 重放，各表行数不变（幂等）。
5. Worker 停机 3 天后重启，期间的 Run 和 Artifact 全部补齐。
6. 人为让 Artifact 过期 / 缺失，Run 显示 DQ 异常，Overview 不显示为 0。
7. API 与 Worker 同时运行 24 小时，无 `database is locked` 错误。
8. 备份后还原，`verify-audit-chain` 和 `consistency-check` 通过。
9. 对只追加表执行 `UPDATE` / `DELETE` 被数据库拒绝。
10. 用只读 SQL 能查询到与页面一致的数据；Overview 显示最后刷新时间与同步健康状态。

### 15.2 产品 MVP

沿用[实施计划](plan/implementation-plan.md) §20，按 1.2 口径调整：四个导航页面（Overview、Findings、Applications、
Reports & Audit）与详情钻取可用；SLA、审批、证据、复测、关闭、重开可用；每个 active / official Application 有 1–2 位 Owner；
导出与审计一致；未授权用户无法读取或导出其他 Application 数据；两周 UAT 签署。

### 15.3 管理者视角改版

以 [spec 0002](specs/0002-management-portfolio.md) 「验收标准」1–18 条为准，要点：

1. Owners 1–2 人校验、并发 409、审计；新增 / 移除 Owner 后权限立即生效 / 失效；Assignee、member group、旧 app_owner 授权不再授权。
2. 迁移 CLI 保留 StatusHistory、Assignment 与审计链，dry-run 不落库，重复执行无变化。
3. 30 d progress 覆盖期初 Open、期间新增、关闭、重开、0 分母、例外状态；Medium、SLA、Scans 数量正确；DQ 异常 Run 不返回伪 0。
4. 导航不含 Scan Runs、System；Overview 只有三个模块；Findings 默认 Open、按 Application 分组、无 Assign UI；
   双 Owner 应用在 Owner 工作量中只统计一次；DQ 异常显示 `⊘ Not counted`；旧 Scan Run 地址重定向正确。
5. 已删除的 Assign / System 管理端点返回 404；`/api/system/health` 与 Worker CLI 可用；Alembic 升降级通过。

---

## 附录 A：本地模式配置示例（`backend/.env`）

```dotenv
SSCC_ENVIRONMENT=dev
SSCC_AUTH_MODE=none
SSCC_DATABASE_URL=sqlite:///C:/Development/security-scan/backend/sscc-dev.db
SSCC_BLOB_BACKEND=local
SSCC_BLOB_LOCAL_DIR=C:/Development/security-scan/backend/.sscc-blobs
SSCC_QUEUE_BACKEND=database
SSCC_NOTIFICATION_MODE=log
SSCC_RECONCILE_INTERVAL_MINUTES=15
SSCC_RECONCILE_LOOKBACK_HOURS=48
SSCC_GITHUB_ORG=csop-ai
# 二选一：
# SSCC_GITHUB_TOKEN=github_pat_...          # 待实现（G1）
# SSCC_GITHUB_APP_ID=... / SSCC_GITHUB_PRIVATE_KEY=...
```

## 附录 B：常用命令（在 `backend/` 下执行）

```bash
uv run alembic upgrade head                          # 建库 / 升级 schema
uv run sscc-seed --registry registry/datafabric2.json # 导入 Application Registry
uv run uvicorn sscc.main:app --host 127.0.0.1 --port 8000
uv run python -m sscc.worker run                     # 常驻 Worker（定时同步）
uv run python -m sscc.worker reconcile               # 立即同步一次
uv run python -m sscc.worker consistency-check       # 一致性检查
uv run python -m sscc.worker replay --scan-run-id N --reason "parser fix"
uv run python -m sscc.worker import-local --repository-id N --workflow-id N --run-json run.json --artifact-dir DIR
uv run python -m sscc.worker verify-audit-chain
uv run python -m sscc.worker backup                  # 立即备份一次（无产品内入口）
uv run python -m sscc.worker migrate-ownership       # Ownership 迁移 dry-run：输出 JSON 报告，不落库
uv run python -m sscc.worker migrate-ownership --apply  # 执行；仍有 blocking 应用时退出码 3
```

存量库升级到 spec 0002（一次性，顺序不可颠倒）：

1. 停止 API 与 Worker，先备份（`worker backup`）。
2. `uv run alembic upgrade 0003` —— 新增 `application_owners` 与 `owner_migration_required`。用 `sscc-seed --create-schema`
   建的库没有 `alembic_version`，先确认结构与 `0002` 一致再执行 `uv run alembic stamp 0002`。
3. `uv run python -m sscc.worker migrate-ownership` —— dry-run，检查 `owners.unresolved` 与 `blocking`。
4. `uv run python -m sscc.worker migrate-ownership --apply` —— 映射 Owners、`assigned` → `in_remediation`、结束 Assignment、
   撤销 `assignee` / `app_owner` 授权、修正 Saved View。
5. 启动 API，Security Admin 在 Applications 页为被标记 `Owners required` 的应用指定 Owners。
6. `uv run alembic upgrade head` —— `0004` 删除旧 assignee / owner 字段；仍有 `assigned` Finding、未经迁移 CLI 处理的应用
   或 blocking 应用时拒绝执行。
7. 执行 `verify-audit-chain` 确认审计链完整。

2026-11-04 已按此流程迁移本机 `backend/sscc-dev.db` 与 `backend/sscc-local.db`（均为 demo 合成数据，`sscc-local.db` 先 stamp
`0002`）；迁移前备份在 `backend/backups/pre-spec0002-*.db`。

## 附录 C：参考文档

- 设计决策：[docs/adr/](adr/)（本版相关：[ADR 0013](adr/0013-management-information-architecture.md)、[ADR 0014](adr/0014-application-ownership-replaces-assignment.md)）
- 实施 spec：[docs/specs/](specs/)（本版：[spec 0002](specs/0002-management-portfolio.md)）
- 字段字典：[field-dictionary.md](field-dictionary.md)
- 权限矩阵：[rbac-matrix.md](rbac-matrix.md)
- 运维模型与 Runbook：[operations-model.md](operations-model.md)、[runbooks/](runbooks/)
- 威胁模型：[threat-model.md](threat-model.md)
- UAT 脚本：[uat/uat-script.md](uat/uat-script.md)
