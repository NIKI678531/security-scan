# SSCC v2 页面功能设计规范

**状态**：Confirmed；部分被取代（2026-11-24、2026-11-25 第三轮、2026-11-25 第四轮）  
**日期**：2026-11-18  
**界面语言**：English  
**文档语言**：中文

> **2026-11-24 起以下章节被取代，不再按本文实施**（本文不重写，保留为历史设计）：
>
> * §2.1 角色与页面、§3 Auth Gateway 的角色 / 页面组合部分 → [ADR 0031](../adr/0031-three-roles-configurable-permissions-and-scope.md) ·
>   [Spec 0015](../specs/0015-three-roles-configurable-permissions.md)：三个角色（平台管理员 / 管理员 / 应用负责人）、可调整功能权限与数据范围；
>   「权限门户」改名「管理后台」；去掉查看身份切换。管理后台的页签与管理员数据范围按 ADR 0034（见下）。
> * §7 Applications、§8 Application Detail 的入口与配置位置 → [ADR 0030](../adr/0030-overview-hosts-remediation-board.md) ·
>   [Spec 0014](../specs/0014-overview-remediation-board.md)：删除 Applications 页，整改看板与整改包移到总览（应用风险趋势一行与 AI 风险总结一行之间），
>   Application Detail 保留为非导航详情页；§7.3 指标带、§7.7 集中整改机会删除。
> * §4 Overview 的 Application 筛选（改为多选）、应用列表列（加整改率、人均整改耗时）→ ADR 0030 / Spec 0014。
> * §5.8 Scan Runs 增加「上传扫描结果」与手动运行 → [ADR 0032](../adr/0032-manual-scan-upload-and-pdf-parsing.md) ·
>   [Spec 0016](../specs/0016-manual-scan-upload.md)。
> * 全文中 IT Head、Security Admin 的角色表述 → 管理员（`admin`）。
>
> **2026-11-25 起**（[ADR 0034](../adr/0034-admin-owner-split-priority-by-application-and-simpler-upload.md)，原型第十轮；§2.4、§2.8、§5.2–§5.5、§5.8、§6 已就地修改）：
>
> * 管理员数据范围只有全部应用 / 指定应用，没有直属上级与汇报链；管理后台三个页签：人员、应用、角色与权限（只持有 `maintain_application` /
>   `maintain_owners` 的人只看到「应用」）；三个角色都可在「人员」勾选，应用负责人勾选负责的应用。
> * Priority 按「应用 × 严重级别」设置（筛选卡「批量调整 Priority」），问题上只读，不改到期日与统计；没有批量更新。
> * §7.8 / §8 的应用登记与负责人维护 → 持有 `maintain_application` / `maintain_owners` 的人（默认平台管理员、管理员）在安全问题 › 扫描运行与
>   管理后台「应用」页签新增、删除（不物理删除，可恢复）应用和修改负责人。
>
> **2026-11-25 第四轮起**（[ADR 0035](../adr/0035-drop-work-fields-and-audit-view-importance-sort-package-per-application.md)，原型第十一轮；本文不就地重写，以下各处不再按本文实施）：
>
> * §5、§6 Finding Detail 与 §7 中的工作字段（预计完成时间、工作说明、处理中信号）、`update_work_fields` 与 Work fields 对话框删除；问题详情右栏为只读「整改状态」卡（状态由扫描决定 + Priority）。
> * §10 Reports & Audit → 「报告」：删除「报告 / 审计」切换、审计视图（审计筛选、审计事件、审计活动）与 `view_audit`；审计照常写入，界面不查看。
> * 整改包一个应用一个、含该应用全部待整改问题，组头与 Application Detail「下载整改包（n）」不需勾选；待整改卡片没有勾选框与整改包按钮。
> * `maintain_application` / `maintain_owners` 不能授予应用负责人，管理后台只对平台管理员与管理员；管理后台 › 应用每行「负责人与重要程度」，
>   重要程度（关键 / 高 / 中）决定总览应用列表的默认排序（同级按风险分）。

## 1. 目的与范围

本文定义 SSCC v2 每个页面的布局、图表、组件、字段、交互、权限、状态和钻取关系。页面只承载 PRD、ADR 0022、ADR 0023 与 Spec 0010 明确要求的功能；未列入当前功能范围的模块不进入页面。

设计依据按以下顺序生效：[`PRD.md`](../PRD.md) → [`ADR 0023`](../adr/0023-application-remediation-actions.md)、[`ADR 0022`](../adr/0022-v2-page-boundaries-and-access.md) 与 [`Spec 0010`](../specs/0010-v2-functional-scope-and-page-access.md) → [`design-system.md`](design-system.md) 与 [`rbac-matrix.md`](../rbac-matrix.md) → 本文。上游需求变化时，先更新上游文档，再更新本文。

设计覆盖八个界面：

| 类型 | 页面 | 路由 |
|---|---|---|
| 独立入口 | Auth Gateway | 公司 SSO / Auth Gateway 路由 |
| 主导航 | Overview | `/` |
| 主导航 | Findings | `/findings` |
| 主导航 | Applications | `/applications` |
| 主导航 | Reports & Audit | `/reports` |
| 详情 | Finding Detail | `/findings/:id` |
| 详情 | Run Detail | `/findings/runs/:id` |
| 详情 | Application Detail | `/applications/:id` |

System 页面和独立 Scan Runs 页面不在范围内。`/scan-runs` 重定向到 `/findings?tab=runs`，`/scan-runs/:id` 重定向到 `/findings/runs/:id`。

## 2. 全局信息架构

### 2.1 角色与页面

| 页面 | Dashboard Admin | IT Head | Security Admin | Application Owner |
|---|:---:|:---:|:---:|:---:|
| Auth Gateway 管理入口 | 是 | 否 | 否 | 否 |
| Overview | 是 | 是 | 是 | 否 |
| Findings | 是 | 是 | 是 | 否 |
| Applications | 是 | 否 | 否 | 是 |
| Reports & Audit | 是 | 是 | 是 | 是（仅本人 Application；ADR 0027，Proposed） |
| Finding Detail | 全部 Scope | 授权 Scope | 授权 Scope | 自有 Application |
| Run Detail | 全部 Scope | 授权 Scope | 授权 Scope | 自有 Application，只读 |
| Application Detail | 全部 Application | 否 | 否 | 自有 Application |

默认首页：Dashboard Admin、IT Head、Security Admin 进入 Overview；Application Owner 进入 Applications。多角色用户切换视角后，导航、页面权限和 Application Scope 同时刷新。
Application Owner 的导航为「应用」与「报告与审计」（ADR 0027，Proposed）。

### 2.2 全局页面壳

```text
┌──────────────────────────────────────────────────────────────────────────────┐
│ SSCC     [Environment]                           User · Active role ▾       │
├──────────────┬───────────────────────────────────────────────────────────────┤
│ Role-based   │ Breadcrumbs                                         Actions │
│ navigation   │ Page title                                                  │
│              ├───────────────────────────────────────────────────────────────┤
│              │ Page content                                                 │
│              │                                                              │
└──────────────┴───────────────────────────────────────────────────────────────┘
```

| 区域 | 组件 | 展示与功能 |
|---|---|---|
| 顶栏 | `Layout` | 产品名、非 production 环境徽标、当前用户、当前角色、角色切换；开发环境可显示 persona 切换器 |
| 侧栏 | `Layout` | 最多四个业务导航项；按当前角色隐藏不可访问页面（Application Owner 为 Applications 与 Reports & Audit，ADR 0027，Proposed）；品牌字、当前导航项与页面 / 区块标题的颜色见 design-system.md §4（ADR 0024 D15）；底部显示当前登录人与「退出登录」（ADR 0026 / Spec 0012，Proposed） |
| 页面头 | `PageHeader` | 每页一个 `h1`；详情页显示面包屑；右侧只放当前页面允许的主操作 |
| 工作区 | 页面容器 | 不设 `max-width`，宽度至少占视口 80% |

不展示全局搜索、通知铃、口号、页面副标题、eyebrow、解释性小字、Platform health 或 Pipeline 状态。

### 2.3 URL 与钻取

- 列表筛选、排序、页码、Tab、图表模式和固定视图写入 URL。
- Overview、Findings、Applications、Reports & Audit 各有一条页面筛选（时间、Application、负责人、严重程度、Finding State），只作用于本页，
  互不同步；URL 参数按页面分开（ADR 0024 D14）。
- 所有图表和指标钻取到带等价筛选参数的列表：来源页条件写入目标页作为初始筛选，之后两页各自变化。
- 返回上一页后恢复筛选、排序、页码、展开项和 Tab。
- URL 不能扩大服务端 Application Scope；越权对象统一表现为 Not found。
- 时间在界面显示为 HKT，数据库时间不在界面直接暴露。

### 2.4 负责人模型

- Finding 的负责人只读显示所属 Application 的 `Application Owners`，不建立逐条 Assignee。
- Application Owners 由持有 `maintain_owners` 的人（默认平台管理员、管理员，可下放）在问题列表组头、Application Detail 与管理后台修改，
  每个 Application 为 1–2 人（ADR 0034 D6 / D7）。
- Finding 只能在问题详情逐条修改预计完成时间、工作说明和处理中信号，没有批量更新；Priority 按「应用 × 严重级别」设置，问题上只读（ADR 0034 D3 / D4）。
- 任意角色都不能人工写入 To do 或 Done。

### 2.5 六态与数字规则

每个数据区块独立覆盖以下状态：

| 状态 | 组件 | 页面表现 |
|---|---|---|
| Loading | `TableSkeleton` / `BlockSkeleton` | 不保留旧数字 |
| Empty | `EmptyState` | 一句名词短语；有筛选时可提供 Clear filters |
| Error | `ErrorState` | 显示发生了什么和 Try again |
| Forbidden / out of scope | `FullPageMessage` | 与 Not found 相同，不泄露对象是否存在 |
| DQ blocked | `DqHero` / `ImportedCell` / `RunResultCell` | 显示 `⊘ Not counted` 或具体 DQ 状态，不显示 0 |
| Not available | 通用空值展示 | 显示 `—`，通过 `title` 给出原因 |

`count-or-status` 的判断顺序为：权限 → DQ → pending / null → 可计数值。只有已确认集合中不存在记录时才显示 0。

### 2.6 响应式规则

| 视口 | 页面壳 | 表格与图表 |
|---|---|---|
| 1440px | 200–240px 侧栏，完整操作区 | 完整列；图表与辅助表并列或上下排列 |
| 1280px | 56px 图标侧栏，可展开 | 保留主列，次级操作进入 `Menu` |
| 719px | 侧栏抽屉；筛选栏折叠 | 表格保留标识、主状态、到期与主操作；其余字段在行详情展示 |
| 390px | 单列；操作按钮可换行 | KPI 两列或单列；图表单列；双 lane 改为 To do / Done Tab，不产生页面级横向滚动 |

### 2.7 图表共同规则

- 图表卡片只有标题、图表、必要的模式或维度切换器。
- 每张图有 `aria-label`；趋势图提供 `TrendTable` 等价表格。
- 分类系列最多三种；严重度分布使用 severity token；状态不能借用 severity 色。
- 缺失点断线并在 tooltip 显示 `—`，不得补成 0。
- 图表点击后进入带对应筛选的 Findings。
- 不使用 3D、仪表盘指针、雷达图、饼图、装饰性插图或综合安全分数。

### 2.8 SLA 展示规则

| Scanner Severity | 时限 |
|---|---:|
| Critical | 1 个香港工作日 |
| High | 5 个香港工作日 |
| Medium | 15 个香港工作日 |
| Low | 30 个香港工作日 |
| Info | 无强制时限 |

Due soon 表示到期前 3 个香港工作日。到期日只由严重度与应用 SLA 设置决定，Priority 不影响时限（ADR 0034 D3）。To do 显示 Age、Due date、Remaining business days 与 SLA 状态；Done 显示本轮 Response time。打开页面、添加工作说明或处理中信号都不停止时钟。

Critical / High 新问题、Due soon 和 Overdue 的提醒由后端发送并记录审计；页面不增加通知中心或顶栏通知铃。

## 3. Auth Gateway

### 3.1 页面目标与权限

验证企业身份、确定活动角色与 Application Scope。Dashboard Admin 可管理角色、页面访问组合和 Application Scope；其他角色只能查看自己的身份与范围。

### 3.2 低保真布局

```text
Signed out
┌──────────────────────────────────────────┐
│ SSCC                                     │
│ [ Sign in with company SSO ]             │
│ Authentication error + Retry             │
└──────────────────────────────────────────┘

Signed in
┌──────────────────────────────────────────────────────────────────────────────┐
│ Identity                       Active role                                   │
│ Name · Department              [Role selector] [Continue]                   │
├──────────────────────────────────────────────────────────────────────────────┤
│ Application scope table                                                    │
├──────────────────────────────────────────────────────────────────────────────┤
│ Access management                         Dashboard Admin only              │
│ [Search user] [Role] [Page access] [Application scope] [Save]              │
└──────────────────────────────────────────────────────────────────────────────┘
```

### 3.3 组件与功能

| 顺序 | 组件 | 展示内容 | 交互与结果 |
|---:|---|---|---|
| 1 | SSO action | 公司 SSO 登录按钮 | 登录失败显示原因和 Retry；会话过期回到此状态 |
| 2 | Identity summary | 姓名、部门、可用角色 | 只读；不展示无权业务数据 |
| 3 | Role selector | 用户拥有的角色 | 选择活动角色；记住上一次选择；重新计算导航和 Scope |
| 4 | Scope table | 当前角色可见 Application | 名称和访问范围只读展示 |
| 5 | `SearchInput` | 用户搜索 | 仅 Dashboard Admin；选择用户进入权限编辑 |
| 6 | Access editor | 角色、页面访问组合、Application Scope、变更原因 | 仅 Dashboard Admin；保存前确认影响范围 |
| 7 | `ConfirmCheck` / `InlineError` | 二次确认、409 冲突 | 成功写审计；冲突后刷新当前值 |

本页不包含图表、KPI、业务 Finding、Run、报告或审计浏览器。

登录页与测试账号（ADR 0026 / Spec 0012，Proposed）：CSOP 企业账号（@csopasset.com）登录；测试阶段一个测试账号；之后由权限门户开通权限。
原型中的登录页与权限门户「添加用户」以该提案为准。

## 4. Overview

### 4.1 页面目标与权限

Dashboard Admin、IT Head、Security Admin 在同一统计 Scope 内查看组合风险、整改变化、重点 Application、热点和需要调查的运行异常。Application Owner 不显示此导航。

### 4.2 低保真布局

```text
Overview
┌──────────────────────────────────────────────────────────────────────────────┐
│ Period | Application | Owner | Severity | Finding state        [Apply]      │
├──────────────────────────────────────────────────────────────────────────────┤
│ To do │ Critical │ High │ Medium │ Low │ Overdue │ Done │ Rate │ Time       │
├──────────────────────────────────┬───────────────────────────────────────────┤
│ Remediation rate                 │ Remediation time                          │
│ Overall meter                    │ Per owner · Owners                        │
│ [Overall|Application|Owner]      │                                           │
├──────────────────────────────────┴───────────────────────────────────────────┤
│ Trend [Flow|Backlog] [Severity]                         [Show data table]    │
├──────────────────────────────────┬───────────────────────────────────────────┤
│ Application list                 │ Hotspots [Rule|CVE|Component|Type]        │
├──────────────────────────────────┼───────────────────────────────────────────┤
│ AI risk summary [Generate]       │ Run anomalies                             │
└──────────────────────────────────┴───────────────────────────────────────────┘
```

### 4.3 页面筛选（本页独立）

| 控件 | 值 | 规则 |
|---|---|---|
| Period | This month、Last 14 days、This week、Custom | 默认 This month；环比使用紧邻的等长上一个周期 |
| Application | Scope 内一个或多个 Application | 同时作用于本页全部模块，不影响其他页面 |
| Owner | Application Owner 组合 | 双 Owner Application 不拆分重复计数 |
| Severity | Critical、High、Medium、Low | 作用于 Finding 集合；不改变 DQ 判定 |
| Finding state | To do、Done | 与所选周期共同确定集合 |

Findings、Applications、Reports & Audit 使用同一组字段与样式，各自保存，默认值见 Spec 0011「页面筛选」（ADR 0024 D14）。

### 4.4 KPI 区

使用 `StatTile` 的响应式网格。显示顺序为 Critical、High、Medium（三格突出），其后为 Low、Current To do、Overdue、Done in period、
Remediation rate、Remediation time per owner，均不突出（ADR 0024 D10）。各指标：

| 指标 | 主值 | 次值与交互 |
|---|---|---|
| Current To do | 当前 To do 数 | 环比；点击进入当前筛选下的 To do Findings |
| Critical | Critical 数 | 环比；点击加 Severity 筛选 |
| High | High 数 | 同上 |
| Medium | Medium 数 | 同上 |
| Low | Low 数 | 同上 |
| Overdue | Overdue 数 | 环比；点击加 SLA=overdue |
| Done in period | 本期结束 Response cycle 数 | 环比；点击加 State=done 与日期范围 |
| Remediation rate | 百分比 | `completed / total`；分母为 0 时显示 `—` |
| Remediation time per owner | 人均天数 | 次值为负责人人数；只统计本期 Done；公式见 §4.6 |

KPI 不显示 Info 独立磁贴、Observation 数、Run health、Workflow health 或 Pipeline 状态。

### 4.5 整改率

| 模式 | 组件 | 展示 |
|---|---|---|
| Overall | `ProgressMeter` | 百分比、已整改数 / 应整改数、细进度条 |
| Application | 页面内排行 | Application、百分比、分子 / 分母；支持排序和钻取 |
| Owner | 页面内排行 | Owner 组合、百分比、分子 / 分母；支持排序和钻取 |

公式：`本期 Done ÷（期初 To do + 本期首次出现 + 本期再次出现）`。不能平均各 Application 或 Owner 的百分比。

### 4.6 人均整改耗时

使用指标带中的一格而非新增图表：主值为人均整改耗时（天），次值为负责人人数，`title` 显示完成数与合计天数。公式：各负责人本期 Done Finding 的整改耗时之和 ÷ 本期有 Done Finding 的负责人人数；单个 Finding 的整改耗时为本轮首次发现到有效扫描确认 Done，双负责人各计一次。没有 Done 显示 `—`；未 Done 的 Finding 仅在详情和列表显示 Age，不以 0 或当前 Age 混入（ADR 0024）。

### 4.7 趋势图

新增共享组合组件 `FlowBacklogTrend`，供 Overview 与 Application Detail 使用：

| 模式 | 图形 | 序列 | 点击结果 |
|---|---|---|---|
| Flow | 并列柱图 | New、Done | 进入对应周期与状态的 Findings |
| Backlog | 折线图 | To do、Overdue | 进入对应期末集合 |

周/月粒度由周期自动选择并允许切换。Severity 选择器只改变当前图表序列的数据 Scope。`TrendTable` 显示同一数据。

### 4.8 Application List

使用服务端排序表格：

| 列 | 表现 |
|---|---|
| Application | 文本链接 |
| Importance | 徽标或文本等级，不使用 severity 色 |
| To do | 数字链接 |
| Critical / High / Medium / Low | `SeverityCount` |
| Overdue | `SlaChip` + 数字 |
| Earliest due | HKT 日期；无值显示 `—` |

默认排序：Importance → Critical 存在与数量 → Overdue 数 → Earliest due → High 数 → To do 总数。点击数字进入 Findings；点击 Application 以该 Application 筛选 Overview，不进入 Applications。

### 4.9 热点问题

页面内组件 `HotspotBarList`：

- 维度切换：Rule、CVE、Component、Type。
- 每行显示名称、To do Finding 数、受影响 Application 数、近几期迷你趋势。
- 默认按受影响 Application 数和 Finding 数降序。
- 点击整行进入对应 Findings 集合。
- 无共同修复证据时，不显示“可一次修复 N 个”的结论。

### 4.10 AI 风险总结

| 元素 | 规则 |
|---|---|
| Generate / Refresh | 用户主动触发；请求绑定当前筛选快照 |
| Generated at | 显示 HKT 时间 |
| Summary list | 依次显示本期变化、需关注 Application、集中问题、下一步建议 |
| Evidence links | 每条结论至少引用一个授权范围内的 Finding 或 Run |

筛选变化后不自动请求；旧结果不继续伪装为当前结果。AI 不提供自由聊天框，不写业务字段，不执行操作。

### 4.11 运行异常

使用紧凑列表显示：Application、异常类型、发生或最后有效扫描时间、当前状态。异常类型仅包括扫描失败、长时间未运行、解析失败和结果不完整。点击进入授权的 Run Detail。

Overview 不展示 Run health 表、CI/CD/UAT 最近运行、结果数量、失败原因、Run 四阶段或完整 Run 历史。

## 5. Findings

### 5.1 页面目标与权限

Dashboard Admin、IT Head、Security Admin 在一个页面内完成 Finding 管理和 Scan Run 证据核对。Application Owner 不显示 Findings 导航。

### 5.2 低保真布局

```text
Findings                                  Data updated · HKT  [Findings | Scan Runs]
┌ Filter card ─────────────────────────────────────────────────────────────────┐
│ Period | Application | Owner | Severity | State | SLA state                 │
│ Search | Quick views | Clear | More filters | Bulk Priority | Bulk-edit SLA  │
│ (More filters) Scan type | Workflow | First seen                            │
└──────────────────────────────────────────────────────────────────────────────┘
┌ Concentrated issues / Blind spots summary ───────────────────────────────────┐
└──────────────────────────────────────────────────────────────────────────────┘
Finding list · n findings · m applications     Sort ▾  Expand all  Export
┌ Application groups / Workflow monitor ───────────────────────────────────────┐
└──────────────────────────────────────────────────────────────────────────────┘
```

使用分段切换（与 Reports & Audit 的「报告 / 审计」同一控件），默认 `Findings`，次级 `Scan Runs`；URL 参数为 `tab=findings|runs`。两个 Tab 共用页面 Scope，但保留各自筛选；筛选卡只在 Findings Tab 显示。
第五轮评审（ADR 0024 D6，Proposed）：页面筛选与列表工具栏合并为页面顶部一张筛选卡；摘要与分组之间不再有列表卡，计数、排序、全部展开与导出移到「Finding list」标题行（无卡片）；分组列表上移约 150px，1280–1680px 视口首屏可见第一个分组。勾选后不出现批量栏（ADR 0034 D4）。

### 5.3 Findings Tab 筛选与固定视图

筛选卡（本页独立，ADR 0024 D6 / D14 第五轮，Proposed）：第一行六个字段 Period、Application、Owner、Severity、Finding State（默认 To do）、SLA state；
第二行为 Search（占两列宽）、固定视图（Quick views）、Clear filters（有筛选时出现，同时恢复第一行）、`More filters`、「批量调整 Priority」
（持有 `set_priority` 的人；按应用 × 严重级别设置 P0–P3，不填原因，ADR 0034 D3）与「批量调整 SLA」
（Dashboard Admin、IT Head、Security Admin；ADR 0024 D13，Proposed；应用 SLA 的唯一入口）；`More filters` 展开第三行：Scan type、Workflow、发现日期。

集中问题卡片宽约 212px，只显示严重度图形与名称、Rule / CVE、Application 数 · To do 数 · Overdue 数与涉及的 Application（单行截断）；修复方式与全部涉及的
Application 放在悬停 / 键盘聚焦的提示中（ADR 0024 D6 第五轮，Proposed）。

Application 分组头不提供 SLA 设置按钮；SLA 偏离公司默认时显示只读「SLA 已调整」标签，提示中列出各等级天数、起算日、原因、操作人与时间，所有角色可见。

固定视图只提供预设，不保存用户自定义视图：

| 预设 | 条件 |
|---|---|
| All | State=to_do，不加其他条件 |
| Critical & High | Severity=critical,high、State=to_do |
| Overdue | SLA=overdue、State=to_do |
| Due soon | SLA=due_soon、State=to_do |
| Recently done | State=done、当前日期范围 |

所有预设只写 URL。列调整可保存在本机偏好，但不建立 Saved View 业务对象。

### 5.4 Findings 表格

| 列 | 组件与表现 | 交互 |
|---|---|---|
| Select | Checkbox | 只用于下载整改包（ADR 0033 / 0034 D4）；没有整改包权限时不渲染 |
| Finding | ID + title | 行点击进入 Finding Detail |
| Application | 文本 | 可筛选 |
| Rule / CVE | `TypeTag` + 外链 | CVE 使用 `ExternalLink` |
| Severity | Scanner Severity + Priority（P0–P3） | 严重度用 severity 组件；Priority 为中性标签、只读，不用 severity 色；两者不得混为一个值 |
| Finding state | To do / Done | `StatusChip`；只读 |
| Owners | Application Owners | `OwnerList`；只读 |
| First seen | HKT | 可排序 |
| Due | HKT 日期 | 可排序 |
| Remaining | 工作日或 Overdue | `SlaChip` |
| Source run | Run ID / Workflow | 进入 Run Detail |

默认排序：Critical → High → Medium → Low，再按 Overdue、Due soon、Due date、First seen。Info 可在列表中按源值展示，但不增加首页独立 KPI。

### 5.5 批量操作

没有批量更新（ADR 0034 D4，取代原「Set priority / Set expected completion / Add work note / Set processing signal」批量操作与范围条）：
预计完成时间、工作说明与处理中信号只在 Finding Detail 逐条修改；Priority 只能通过筛选卡「批量调整 Priority」按应用设置；
应用 SLA 只能通过「批量调整 SLA」设置。不提供 Assign owner、Set To do、Set Done、Close、Exception、Merge 或 Split。

### 5.6 导出

`Export` 位于「Finding list」标题行右侧（ADR 0024 D6 第五轮，Proposed），导出当前筛选结果，并记录导出人、时间、筛选条件、角色 Scope 与行数。

Findings 与 Finding Detail 都不提供整改包入口；整改包操作统一在 Applications / Application Detail。

### 5.7 Dashboard Admin 决策

安全门禁审批只在 Findings 提供给 Dashboard Admin。入口位于单个 Finding 的行操作或详情返回上下文，不提供批量审批。

使用 `FormDialog` 展示当前决定、新决定和必填原因，提交前使用 `ConfirmCheck`。成功后记录操作人、时间和前后值；安全门禁结果不修改 To do / Done。其他角色不渲染操作入口，服务端仍独立校验权限。

### 5.8 Scan Runs Tab

```text
Scan Runs
┌──────────────────────────────────────────────────────────────────────────────┐
│ Application | Workflow | Run status | DQ status | Date                      │
├──────────────────────────────────────────────────────────────────────────────┤
│ Application group                                                            │
│   CI  latest time | status | result | failure reason | four stages | Expand │
│   CD  latest time | status | result | failure reason | four stages | Expand │
│   UAT latest time | status | result | failure reason | four stages | Expand │
│     └─ Historical runs table                                                 │
└──────────────────────────────────────────────────────────────────────────────┘
```

| 元素 | 组件 | 规则 |
|---|---|---|
| Application group | 页面内 Workflow monitor | Application 为一级分组，Workflow 为二级行 |
| Latest run | HKT 时间、状态 | 每个 CI/CD/UAT Workflow 显示最近 Run |
| Result | `RunResultCell` | DQ 异常显示 `⊘ Not counted`，Not Applicable 显示 `—` |
| Progress | `RunProgress` | 接收报告、格式解析、规则处理、结果写入；不用百分比 |
| Failure | 文本摘要 | 显示失败阶段、错误信息和受影响范围 |
| History | 服务端分页表格 | 按 Application / Workflow / 状态 / 日期筛选；行进入 Run Detail |

Dashboard Admin 在 Run 行或 Run Detail 可见 Replay；IT Head、Security Admin 只读。安全门禁审批仅 Dashboard Admin 可见，审批不改变 Finding State。

持有 `maintain_application` 的人在 Scan Runs 标题行看到「新增应用」，应用行末尾的「⋯」菜单中有「删除应用」：确认框显示受影响的问题数、不填原因；
应用从所有页面、统计与提醒中移除并停止采集，记录全部保留，平台管理员可在管理后台「应用」页签恢复（ADR 0034 D8）。

## 6. Finding Detail

### 6.1 低保真布局

```text
Findings › Application › Finding
Finding title                                                  [Work fields]
State · Severity · Priority · Owners
┌──────────────────────────────────────────────┬───────────────────────────────┐
│ Meaning and risk                             │ Application / Owners          │
│ Evidence                                     │ First / Last seen             │
│ Location / Rule / CVE                        │ Due / Remaining               │
│ Remediation guidance                         │ Response time or Age          │
├──────────────────────────────────────────────┼───────────────────────────────┤
│ Observation and source Run table             │ Work fields                   │
└──────────────────────────────────────────────┴───────────────────────────────┘
```

### 6.2 组件与功能

| 区域 | 展示内容 | 组件与交互 |
|---|---|---|
| Header | Title、Finding ID、Application、Finding State、Priority（只读）、Scanner Severity、Owners | `PageHeader`、`StatusChip`、Priority 中性标签、`OwnerList` |
| Time and SLA | First seen、Last seen、Due、Remaining business days、Response time 或 Age | Done 显示 Response time；To do 显示 Age |
| Meaning and risk | 问题含义、风险说明 | 纯文本 |
| Evidence | 脱敏代码或配置片段 | `<pre>` 纯文本；禁止 HTML 注入 |
| Identity | Location、Rule、CVE | 路径和 Rule 使用等宽字体；CVE 用 `ExternalLink` |
| Remediation | 修复建议 | 纯文本，不提供自动修复 |
| Provenance | Observation、Source Run、Workflow、时间 | 表格；Run 行进入 Run Detail |
| Work fields | 预计完成时间、工作说明、处理中信号 | `FormDialog`；按功能权限（`update_work_fields`）显示 |

Application Owner 从 Applications 进入同一详情，只能访问自有 Application，可修改工作字段。Priority 由应用设置推导，任何人都不能在单个问题上修改（ADR 0034 D3）。页面不展示整改包入口、审计 Timeline、Exception、人工状态转换、完整仓库或自动修复操作。

## 7. Applications

### 7.1 页面目标与权限

Application Owner 的主要业务入口（默认首页；另可访问 Reports & Audit，ADR 0027，Proposed），也是 Dashboard Admin 的 Application 配置入口。Owner 只见自有 Application；Dashboard Admin 见全部 Application。

### 7.2 低保真布局

ADR 0024 D7 / D10 第六轮，Proposed：页面自上而下为页面筛选、指标带、整改看板、Application 列表、集中整改机会；看板按所应用的 Application 分节，
不再嵌在 Application 列表的展开行中，也没有自己的 Application 选择器。

```text
Applications                                             [Register application]
┌──────────────────────────────────────────────────────────────────────────────┐
│ Page filters: Period | Applications (multi, Apply) | Owner | Severity | State│
├──────────────────────────────────────────────────────────────────────────────┤
│ Remediation overview · App │ Critical │ High │ Medium ‖ Low │ To do │ …     │
│ (KPI band sums the applied Applications — the same set the board lists)    │
├──────────────────────────────────────────────────────────────────────────────┤
│ Remediation board · n applications              [Expand all | Collapse all] │
│ [Critical n] [High n] [Medium n] [Low n] [Overdue only]   (all sections)    │
│ ▾ App A · Owners · To do n · Overdue n · Done n          [Download package] │
│     AI line                                                                 │
│     [To do lane, 1 card + Show N more]   [Done lane, 1 card + Show N more]  │
│ ▸ App B · Owners · To do n · Overdue n · Done n          [Download package] │
│ ▸ App C · Not onboarded · Owners                                            │
├──────────────────────────────────────────────────────────────────────────────┤
│ Application list  (row click opens and scrolls to that section)             │
├──────────────────────────────────────────────────────────────────────────────┤
│ Cross-application remediation opportunities                                 │
└──────────────────────────────────────────────────────────────────────────────┘
```

Application 多选（ADR 0024 D14 第五、六轮，Proposed；只用于本页，Overview、Findings、Reports & Audit 仍为单选）：

| 元素 | 规则 |
|---|---|
| 按钮 | 未筛选显示「全部应用」；选 1–2 个显示应用名；更多显示「已选 n 个应用」 |
| 弹层 | 搜索；三态「全选 / 取消全选」行，右侧「已选 n / 总数」；按已接入 / 未接入分组的勾选清单，每项显示 To do 数或「未接入」标签；底部「取消」与「应用（n）」 |
| 草稿 | 勾选只改草稿，页面不变；点「应用」才生效；「取消」、Esc 或点击弹层外丢弃草稿 |
| 约束 | 没有勾选时「应用」禁用并提示「至少选择一个应用」；应用全部等同不筛选（第六轮评审取代第五轮的「已接入」快捷选择与「最后一个勾选项禁用」） |
| 作用 | 决定指标带（合计）、看板分节、Application 列表与集中整改机会；URL 参数 `application_id` 可重复 |
| 钻取 | 进入 Findings 时只选了一个 Application 则带入，否则为全部 |

### 7.3 Owner 工作概览

使用 `StatTile` 与 `ProgressMeter`。指标带统计所应用的全部 Application 的合计，即看板列出的同一组 Application（ADR 0024 D10 第六轮，Proposed，
取代「只统计整改看板当前选中的 Application」）；标签「整改概览」（Owner 为「我的整改概览」），只应用一个时加「 · {Application}」，应用部分时加
「 · 已选 n 个应用」，全部时不加；不再显示 Applications 数（ADR 0024 D10）。点击格子筛选看板的全部分节：

| 指标 | 钻取 |
|---|---|
| Current To do | 当前 Scope 的 To do 看板 |
| Critical / High / Medium / Low | 相应 Severity 的 To do |
| Due soon / Overdue | 相应 SLA 标签 |
| Done in period | 本期 Done |
| Remediation rate | 本期分子 / 分母；分母为 0 显示 `—` |

### 7.4 Priority work table

显示最近到期和最需处理的问题，不使用卡片墙：Finding、Application、Severity、State、Due、Remaining、Owners。默认按 Critical、Overdue、最早到期排序；点击进入 Finding Detail。
（ADR 0024 D7 起由整改看板各分节 To do lane 的紧急度排序承担，PRD §6.5；第六轮原型没有独立的 Priority work table。）

### 7.5 Application 列表与展开看板

折叠行显示：

- Application name、Importance、`OwnerTags`
- Last scan
- CI/CD/UAT 精简状态
- To do、Critical / High / Medium / Low、Overdue
- Remediation rate、Remediation time per owner
- Detail 链接

第六轮评审（ADR 0024 D7，Proposed）：列表行不再展开看板；点击行展开并滚动到整改看板中该 Application 的分节。整改看板使用共享 `RemediationBoard`：

| 元素 | 规则 |
|---|---|
| Sections | 所应用的每个 Application 一节：已接入按风险从高到低，未接入置底（只显示名称、「未接入」、负责人芯片与说明，没有 lane 与整改包）；节头为折叠开关、名称、`OwnerTags`、「待整改 n · 已逾期 n · 已完成 n」与本节「下载整改包」（勾选本节卡片后可用；整改包从不跨 Application，ADR 0023）；展开后为 AI 一句话与两个 lane。所应用 ≤ 3 个时全部展开，否则只展开第一节；看板头为标题、「n 个应用」与全部展开 / 全部收起；严重程度芯片与「只看逾期」作用于所有分节（ADR 0024 D7 第六轮，Proposed） |
| Lane | 仅 To do、Done |
| Fold | 默认折叠：To do 只显示按紧急度排序后最紧急的一张，Done 只显示最近完成的一张；lane 头右侧「展开 N 个 / 收起」，折叠时 lane 底部「展开其余 N 个」；每个分节各自展开；从指标带严重度格钻取时展开每个分节的 To do lane；重新应用页面筛选后恢复折叠（ADR 0024 D7 第五、六轮，Proposed；取代「再显示 8 个 / 6 个」分页） |
| Grouping | Severity 或 Owner |
| Card | Finding ID、title、Severity、Due、工作信号 |
| Actions | Open detail、Edit work note、Set expected completion、Download package |
| Mobile | 两个 lane 改为 Tabs |

Due soon、Overdue 和处理中只作为标签或工作信号。禁止拖拽改变 lane。

CI/CD/UAT 摘要显示最近时间、状态和 count-or-status 结果；点击进入自有 Scope 的只读 Run Detail。Overview 不复用此摘要。

### 7.6 整改包下载与整改完成反馈

`Remediation package` 只在 Applications 的单个 Application 展开区和 Application Detail 提供。Dashboard Admin 可操作任意
Application；Application Owner 只可操作自己负责的 Application。支持单个 Finding 或同一 Application 内的多选 Finding。
确认对话框显示 Application、Finding 数和选择范围；生成时重新校验 Scope，异步完成后提供一次明确的下载操作，并记录下载人、
生成时间、范围与校验值。

整改包内容固定为：

| 内容 | 用途 |
|---|---|
| `README.md` | Application、Repository、Workflow、Run、生成时间、问题数量、建议顺序 |
| `findings.json` / `findings.csv` | Finding ID、标题、严重程度、Priority、Rule / CVE、位置、首次及最近发现时间、SLA 和来源 Run |
| `report-evidence/` | 脱敏的 SARIF / JSON 片段、日志摘要、Artifact 引用与校验信息 |
| `remediation-guide.md` | 风险、修复建议、影响范围、验收标准和安全回归测试 |
| `AI_PROMPT.md` | 要求 AI 核对 Finding 与位置、只修改必要代码、补充或更新测试、说明安全影响，缺少上下文时只请求最少代码 |
| `manifest.json` | 包内文件、版本、来源 Run、生成参数与 SHA-256 |

整改包不包含完整代码仓库、Secret、Token 或未脱敏内容，不自动发送到外部 AI，不写 GitHub，也不改变 Finding State。

Owner 完成代码修改后不显示上传完成材料或人工 Done 操作。看板在后续有效扫描仍出现时保持 To do；只有全部 active bindings
以更新且有效的 absent 快照确认消失后才显示 Done。数据缺失、扫描失败、解析异常、DQ 异常或未更新 Series 显示 blocker / 状态，
不得移动到 Done。

### 7.7 集中整改机会

使用表格而非新增图表：Dimension、Value、To do Findings、Affected Applications、Suggested common action。Dimension 只包括 Rule、CVE、Component。点击进入对应 Findings；Application Owner 进入其 Scope 内的过滤结果。

建议只描述可能统一升级的 dependency、template 或 shared configuration，不自动更新 Finding，不声称已经一次性修复。

### 7.8 Dashboard Admin 配置入口

`Register application` 与行内 `Edit configuration` 仅 Dashboard Admin 可见。字段：Name、Importance、Owners、GitHub Repository、CI Workflow、CD Workflow、UAT Workflow、Notification recipients、Scan cadence。

使用 `FormDialog`、`PersonPicker`、`OwnerEditor` 和 `ConfirmCheck`；保存前验证格式与重复，保存后记录前后值，409 显示 `InlineError` 并刷新。

## 8. Application Detail

### 8.1 低保真布局

```text
Applications › Application       [Remediation package] [Edit configuration]
Application · Importance · Owners
┌──────────────────────────────────┬───────────────────────────────────────────┐
│ Repository and workflows         │ Latest CI / CD / UAT scan summary        │
├──────────────────────────────────┼───────────────────────────────────────────┤
│ Severity distribution            │ Trend [Flow|Backlog]                     │
├──────────────────────────────────┴───────────────────────────────────────────┤
│ Overdue findings                                                            │
├──────────────────────────────────────────────────────────────────────────────┤
│ Remediation board [To do|Done] [Group by]                                  │
├──────────────────────────────────────────────────────────────────────────────┤
│ Historical runs                                                             │
└──────────────────────────────────────────────────────────────────────────────┘
```

### 8.2 组件与功能

| 区域 | 组件 | 内容与交互 |
|---|---|---|
| Header | `PageHeader`、`OwnerTags` | Name、Importance、Owners；Dashboard Admin 显示 Edit configuration |
| Configuration summary | Definition list | Repository、CI/CD/UAT Workflow、通知对象、扫描周期；Owner 只读 |
| Latest scans | 精简表格 | 最近时间、状态、`RunResultCell`；进入 Run Detail |
| Severity distribution | `SegmentedMeter` | 当前 To do 的 Critical / High / Medium / Low；点击分段筛选看板 |
| Trend | `FlowBacklogTrend` + `TrendTable` | 与 Overview 相同的 Flow / Backlog 定义，Scope 固定为当前 Application |
| Overdue | 表格 | Finding、Severity、Due、Remaining；进入 Finding Detail |
| Board | `RemediationBoard` | 当前 Application 的 To do / Done；与 Applications 同一组件，只有一个始终展开的分节（ADR 0024 第六轮，Proposed）；两个 lane 默认折叠，规则同 §7.5（ADR 0024 第五轮，Proposed）；仍出现时保持 To do，仅有效扫描确认消失后进入 Done；DQ / 扫描 / 解析异常显示 blocker；禁止拖拽状态 |
| Historical runs | 服务端分页表格 | Workflow、时间、状态、DQ、结果；进入 Run Detail |
| Package | 操作按钮 | 对当前 Application 中所选 Finding 生成整改包 |

不展示跨 Application 排名、全局 AI 总结、权限管理或审计日志。

## 9. Run Detail

### 9.1 权限

Dashboard Admin、IT Head、Security Admin 可从 Findings 进入授权 Run。Application Owner 可从 Applications 或 Application Detail 进入自有 Application 的只读 Run Detail；Owner 不获得 Findings 导航。

### 9.2 低保真布局

```text
Findings / Applications › Application › Run                     [Replay run]
Run ID · Workflow · Status · DQ
┌──────────────────────────────────────────────────────────────────────────────┐
│ DQ hero when blocked                                                        │
├──────────────────────────────────────────────────────────────────────────────┤
│ Repository · Workflow · Triggered · Branch · Commit · Artifact              │
├──────────────────────────────────────────────────────────────────────────────┤
│ Receive report → Parse format → Process rules → Write results               │
├──────────────────────────────────┬───────────────────────────────────────────┤
│ Raw / parsed / imported counts   │ Error summary                            │
├──────────────────────────────────┴───────────────────────────────────────────┤
│ Parser log summary                                                          │
└──────────────────────────────────────────────────────────────────────────────┘
```

### 9.3 组件与功能

| 区域 | 组件 | 规则 |
|---|---|---|
| Header | `PageHeader`、`StatusChip`、`DqBadge` | Repository、Workflow、Run ID、触发时间 |
| DQ | `DqHero` | DQ 异常时置顶；说明状态消息，不显示虚假计数 |
| Identity | Definition list | Branch、commit、Artifact name / hash / size |
| Progress | `RunProgress` | 四个固定阶段；显示实际状态，不显示百分比 |
| Counts | `ImportedCell` | Raw、parsed、imported；DQ 异常先显示状态 |
| Error | Error summary | 失败阶段、错误信息、受影响范围 |
| Parser log | 纯文本摘要 | 只展示解析日志，不展示完整 GitHub Job 日志 |
| Replay | `FormDialog` + `ConfirmCheck` | 仅 Dashboard Admin；原因必填；使用已保存原件；幂等并写审计 |

本页不提供 Re-run Workflow、GitHub 写操作、完整 Job 日志或人工修改 Finding State。

## 10. Reports & Audit

### 10.1 页面目标与权限

Dashboard Admin、IT Head、Security Admin 生成周期报告、比较本期与上期并查看审计记录（ADR 0024 第六轮，Proposed：「管理历史快照」移出范围）。
Application Owner 也显示此导航，只能筛选、查看与导出本人负责的 Application，并只看到这些 Application 的审计事件与本人执行的事件；服务端过滤，
范围外的 `application_id` 返回 404（ADR 0027，Proposed，取代「Application Owner 不显示此导航」）。

### 10.2 低保真布局

ADR 0024 D10 / D14 第五轮，Proposed：两个视图使用同一个 12 列网格，每行 8 : 4 分栏，所有卡片左右边缘对齐、行内等高；不显示 `StatTile` 指标带。

```text
Reports & Audit                  Data updated · HKT  [Reports | Audit]  [CSV] [PDF]
Reports view
┌──────────────────────────────────────────────────────────────────────────────┐
│ Page filters: Period | Application | Owner | Severity | State               │
├─────────────────────────────────────────────────────┬────────────────────────┤
│ Period comparison (8)                               │ Remediation pace (4)   │
│ To do by severity: current / previous stacked bars  │ Rate + meter (prev tick)│
│ Counts: To do · Overdue · New · Done dumbbells      │ Days per owner         │
└─────────────────────────────────────────────────────┴────────────────────────┘
Audit view
┌──────────────────────────────────────────────────────────────────────────────┐
│ Audit filters: Time (7/14/30 days) | Actor | Event type | Search            │
├─────────────────────────────────────────────────────┬────────────────────────┤
│ Audit events (8)                                    │ Audit activity (4)     │
└─────────────────────────────────────────────────────┴────────────────────────┘
```

页头右侧依次为 Data updated、「报告 / 审计」分段切换（与 Findings「问题列表 / 扫描运行」同一控件）与报告视图的 CSV / PDF；默认 `Reports`，次级 `Audit`；URL 参数为 `tab=reports|audit`。
报告视图只有一行（ADR 0024 D10 第六轮，Proposed）：第五轮的第二行 Saved snapshots / Snapshot comparison 删除。

### 10.3 Reports Tab

筛选：报告视图的页面筛选（Period、Application、Owner、Severity、Finding State，本页独立）。Generate CSV 和 Generate PDF 位于页头，
均以当前角色、Application Scope 与筛选生成；导出写审计（导出人、时间、筛选条件、角色范围），提示「导出内容与当前筛选一致，已写入审计」，
不生成快照（ADR 0024 第六轮，Proposed，取代第五轮的「每次导出新增一条『导出』快照」）。

#### 周期报告摘要

页面不显示 `StatTile` 指标带（ADR 0024 D10），以「周期对比」与「整改效率」两卡显示本期 / 上期；导出的报告包含：Current To do、Critical、High、Medium、Low、Overdue、Done in period、Remediation rate、Remediation time、Application importance、Major changes、Follow-up items。

| 卡片 | 图形与内容 | 规则 |
|---|---|---|
| Period comparison（8） | 「待整改构成」：本期、上期两条按严重度分段的堆叠条（severity token；上期同色相降低不透明度；段间 2px 表面色间隔；条内不写数字），下方四格 Critical / High / Medium / Low 的本期数、上期数与变化。「数量变化」：To do、Overdue、New in period、Done in period 四行哑铃图（上期空心点 → 本期实心点，四行共用一个刻度），每行显示上期数、本期数与变化，变化颜色按是否变坏 | Finding State 为 Done 时隐藏构成与 To do / Overdue 两行；为 To do 时隐藏 Done in period 行；分段与哑铃悬停显示数值 |
| Remediation pace（4） | 整改率大数字 + 上期值与百分点变化 + 进度条（上期位置用刻度线标出）+ Done in period / 期初 To do / New in period 三格；人均整改耗时（天）+ 上期值与变化（中性色）+ 负责人数 / 合计天数 / Done in period 三格 | 所选范围内没有已接入 Application 时显示 `—`；本期没有 Done 时显示「本期没有完成的问题」 |

不复制 Overview 趋势图、热点图、AI 总结或运行异常，不新增报告仪表盘。

#### Snapshot library 与 Snapshot comparison（已移出范围）

ADR 0024 D10 第六轮评审（Proposed）删除本节原有的 Snapshot library（生成时间、周期、筛选、角色范围、格式、下载、选择对比）与 Snapshot comparison
（任选两快照的差异表），连同第五轮新增的「覆盖周期」条带与 A / B 选择：报告不再保存快照，不提供按日期重新下载或两快照比较；周期之间的比较由
Period comparison 的本期 / 上期给出。

### 10.4 Audit Tab

筛选（审计视图自己的筛选，不显示页面筛选带；ADR 0024 D14 第五轮，Proposed）：时间（近 7 / 14 / 30 天）、Actor、Event type、内容搜索（事件、对象或编号）。
第四轮的 Application 筛选未出现在第五轮原型中，是否保留见 Spec 0011 未决。

| 卡片 | 内容 | 规则 |
|---|---|---|
| Audit events（8） | 表格：Time、Actor（头像 + 姓名 + 当时角色；系统服务用图标）、Event type 标签、内容、ID | 默认 12 条，「再显示 12 条」；底部「共 n 条 · 只追加」；行展开显示允许查看的前后值、Request ID 与事件详情（第五轮原型未画出，保留与否见 Spec 0011 未决） |
| Audit activity（4） | 事件总数与时间范围；每日事件柱状图（今天用强调色，其余浅蓝；悬停显示当日各类型数量；下方「查看数据表」）；按类型的横向条（单一色相，按数量排序） | 与事件表使用同一筛选 |

事件类型（Event type）只有六类：登录与权限、问题处理、整改包、导出、提醒、门禁与重放；对应的事件范围只包括：登录（含登录失败、锁定、退出登录、会话过期，见 ADR 0026 / Spec 0012，Proposed）、角色切换、角色与 Application Scope 变更、添加用户、应用 Priority 设置 / 工作说明修改、整改包下载、Owner 调整、报告导出、提醒发送、安全门禁审批和 Run Replay。扫描导入结果是 Run 记录，不在审计视图显示。

Application Owner（ADR 0027，Proposed）只看到 `application_id` 属于本人范围的事件与本人执行的事件；其他 Application 的事件与其他人没有 Application 的登录与权限事件不显示，Actor 选项来自同一范围。

Audit 不提供事件删除、修改、重放或 hash 链管理界面。

## 11. 组件映射

### 11.1 复用现有组件

| 组件 | 使用页面 |
|---|---|
| `Layout`、`PageHeader` | 全部业务页面与详情页 |
| `PriorityBadge`、`StatusChip`、`DqBadge`、`SlaChip`、`TypeTag` | Findings、详情、Applications、Run |
| `ImportedCell`、`DqHero` | Findings Scan Runs、Run Detail、Application 扫描摘要 |
| `SortHeader`、`Pagination`、`MultiSelect`、`Menu`、`Tabs`、`SearchInput` | 所有列表和页内 Tab |
| `FormDialog`、`ConfirmCheck` | 应用 Priority / SLA 设置、工作字段、Replay、安全门禁、配置 |
| `EmptyState`、`ErrorState`、`InlineError`、Skeletons | 每个数据区块 |
| `StatTile`、`BarList`、`SegmentedMeter`、`TrendChart`、`TrendTable`、`ChartCard` | Overview、Applications、Application Detail、Reports 摘要 |
| `SeverityCount`、`ProgressMeter`、`RunProgress`、`RunResultCell` | Overview、Findings、Applications、Run Detail |
| `OwnerList`、`OwnerTags`、`OwnerEditor`、`PersonPicker` | Auth Gateway、Findings、Applications、详情 |

### 11.2 新增或页面内组合

| 名称 | 类型 | 原因 |
|---|---|---|
| `FlowBacklogTrend` | 共享组件 | Overview 与 Application Detail 都需要同一 Flow / Backlog 定义 |
| `RemediationBoard` | 共享组件 | Applications 看板（按所应用 Application 分节）与 Application Detail（一个始终展开的分节）都需要同一两 lane 看板（ADR 0024 第六轮，Proposed） |
| `HotspotBarList` | Overview 页面内组件 | 只服务热点维度切换、水平条与迷你趋势 |
| Workflow monitor | Findings 页面内组件 | 只服务 Application → Workflow → Runs 层级 |
| Period comparison、Remediation pace | Reports 页面内组件 | 只服务报告视图的堆叠构成条、哑铃图与整改率进度条（ADR 0024 第五轮，Proposed；第六轮删除 Snapshot comparison table 与 Periods covered 条带） |
| Audit activity | Reports 页面内组件 | 只服务审计视图的每日柱状图与按类型横向条 |
| Application multi-select | Applications 页面内组件 | 只服务 Applications 页面筛选的多选弹层（草稿 +「应用」，ADR 0024 第六轮，Proposed）；其余页面仍用单选 |
| Access editor | Auth Gateway 页面内组件 | 只服务角色、页面组合与 Application Scope 管理 |

不在 v2 新页面使用 `ProgressDonut`、`RunHealthTable`、`HeatMatrix` 或旧 Finding 状态对话框。

## 12. 功能到页面追踪

| 功能 | 唯一主承载位置 | 允许的次级入口 |
|---|---|---|
| 身份、角色、页面包、Application Scope | Auth Gateway | 顶栏角色切换 |
| 组合风险、整改趋势、热点 | Overview | 图表钻取 Findings |
| 运行异常提示 | Overview | Run Detail |
| Finding 管理与按应用的 Priority / SLA 设置 | Findings / Findings Tab | Finding Detail |
| Scan Runs 总览与历史 | Findings / Scan Runs Tab | Run Detail |
| Finding 证据与人工工作字段 | Finding Detail | Applications 进入同一详情 |
| Owner 工作概览与两 lane 看板 | Applications | Application Detail |
| Application 注册与配置 | Applications | Application Detail 编辑入口 |
| Application 问题分布与趋势 | Application Detail | 钻取 Finding Detail |
| Run 四阶段、DQ、Replay | Run Detail | Findings Scan Runs 摘要 |
| 周期报告与周期对比（本期 / 上期；快照库按 ADR 0024 第六轮移出范围） | Reports & Audit / Reports Tab | 无 |
| 操作记录 | Reports & Audit / Audit Tab | 无独立 Timeline |
| 整改包与整改完成反馈 | Applications | Application Detail；生成时统一复核 Scope，完成状态只读展示扫描投影 |

## 13. 明确不展示或不提供

- System / Data Sync 页面及 sync、job、backup、audit-chain、holiday 管理入口。
- 独立 Scan Runs 导航页面。
- Overview Run health 表、Workflow health、Run progress、CI/CD/UAT 状态或结果明细。
- Platform health 卡、全局搜索、通知铃、页面副标题和解释性小字。
- 用户 Saved View；只保留固定预设和 URL 分享。
- Finding Assignee、逐条负责人分配和批量 Assign。
- Review、In progress、Verifying、Stalled、Exception 等额外生命周期 lane。
- 人工 To do / Done、拖拽状态、Close、Merge、Split。
- Work Item / Release Manifest 驱动状态、Owner actions、External blockers、Measurement confidence。
- 综合安全分数、雷达图、饼图、仪表盘指针、装饰性图表。
- 完整 GitHub Job 日志、完整代码仓库、Secret、Token 或未脱敏证据。
- 执行扫描、重新运行 GitHub Workflow、自动修改代码、创建 PR、Push 或发送到外部 AI。
- 审计事件修改、删除、重放或产品内 hash 链管理。

## 14. 页面验收清单

- [ ] 八个界面均只显示当前角色允许的页面、Application 与操作。
- [ ] 1440、1280、719、390 宽度下无页面级横向溢出。
- [ ] 每个数据区块覆盖六态；DQ 异常与 unavailable 不显示为 0。
- [ ] 所有数字先执行 count-or-status，所有时间显示 HKT。
- [ ] 每张图有等价数据表达和可键盘到达的钻取。
- [ ] 图表、KPI、表格与导出使用同一筛选 Scope。
- [ ] Finding State 只有 To do / Done，且没有任何人工写入口。
- [ ] Overview DOM、API 消费和导出不含 Run health 或 Pipeline 状态明细。
- [ ] Findings 同时保留 Finding 管理与 Scan Runs，不退化为纯运行监测。
- [ ] Findings 与 Finding Detail 无整改包入口；Owner 只能从 Applications 访问自有 Application、Finding、Run 和整改包；Owner 的 Reports & Audit 只含自有 Application 与本人执行的事件（ADR 0027，Proposed）。
- [ ] Applications 中仍出现的问题保持 To do；DQ、扫描或解析异常不能显示为整改完成。
- [ ] Replay 与安全门禁仅 Dashboard Admin 可操作，原因必填并写审计。
- [ ] 扫描器文本以纯文本展示，证据脱敏，外链使用明确的 `ExternalLink`。
- [ ] 所有写操作携带 `row_version`；409 在原位置显示并刷新数据。
- [ ] 页面未出现第 13 节的任何排除功能。
