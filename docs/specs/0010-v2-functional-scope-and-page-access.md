# Spec 0010 — v2 功能范围与页面权限

* Status: Approved（2026-11-18；整改操作边界按 ADR 0023 修订）。**部分取代（2026-11-24）**：四角色、页面权限包与查看身份切换由
  [ADR 0031](../adr/0031-three-roles-configurable-permissions-and-scope.md) / [Spec 0015](0015-three-roles-configurable-permissions.md) 取代；Applications 页与整改包入口由
  [ADR 0030](../adr/0030-overview-hosts-remediation-board.md) / [Spec 0014](0014-overview-remediation-board.md) 取代。其余（Overview 不显示 Run health 与 Pipeline 状态、Findings 范围、两态生命周期）不变。
  **部分取代（2026-11-25）**：批量更新、逐条修改 Priority、Overdue 提醒对象与应用配置 / 负责人的维护入口由
  [ADR 0034](../adr/0034-admin-owner-split-priority-by-application-and-simpler-upload.md) 取代（Priority 按「应用 × 严重级别」设置、不改到期日；
  工作字段只在问题详情逐条修改；新增、删除应用与修改负责人在扫描运行与管理后台「应用」页签，默认平台管理员与管理员）
  **部分取代（2026-11-25 第四轮）**：工作字段、审计视图、整改包的问题选择与 Application List 排序由 [ADR 0035](../adr/0035-drop-work-fields-and-audit-view-importance-sort-package-per-application.md) 取代
  （删除工作字段与 `update_work_fields`；「Reports & Audit」改为「报告」，删除审计视图与 `view_audit`；整改包一个应用一个、含全部待整改问题；
  总览应用列表默认按重要程度、同级按风险排序；应用负责人没有管理后台）
* PRD: §2、§5、§6、§10、§11、§16.3–§16.4
* ADR: [0022](../adr/0022-v2-page-boundaries-and-access.md)、[0023](../adr/0023-application-remediation-actions.md)
* Lifecycle: [Spec 0009](0009-source-independent-fingerprint-and-series-state.md)
* Supersedes: Spec 0002 的 Overview Run health 与统一导航；Spec 0004 的纯 Run Monitoring 页面；
  Spec 0005 的页面布局、Work Item / Release Manifest、Owner actions / External blockers 与 Measurement confidence 功能范围

## 问题

现有文档把 Run health 和 CI / CD / UAT 运行状态放在 Overview，并把 Findings 改成只展示 Run。最新需求要求管理首页关注风险与
整改，只提示运行异常；Finding 管理和 Run 监测属于 Findings，Owner 的应用与扫描摘要属于 Applications。现有角色模型也缺少
Dashboard Admin 和独立 Auth Gateway，无法表达页面级权限包。整改包与整改完成反馈属于 Owner 的 Application 工作流，不应放在
Findings 或 Finding Detail。

## 范围

做：

* 公司 SSO、四角色识别、多角色视角切换、角色专属默认页和页面级权限包。
* 四个业务页面与三个详情页按本 spec 收敛；权限管理门户独立于业务导航。
* Overview 的指标、整改率、人均整改耗时、趋势、Application List、热点、AI 风险总结和运行异常提示。
* Findings 的 Finding 管理、Scan Runs 总览、四阶段处理状态、Run Detail、Replay 和安全门禁审批。
* Applications 的 Owner 工作概览、Application 列表、To do / Done 看板、集中整改机会、整改包、整改完成反馈、详情与 Dashboard Admin 配置入口。
* Reports & Audit 的周期报告、快照、导出和审计记录（快照库按 ADR 0024 D10 第六轮移出范围，Proposed）。
* 首期接入 Datafabric2、Intelligence Hub、Gold Bar management system。

不做：

* 不在 Overview 放 Run health 表或 CI / CD / UAT 三条 Pipeline 的状态明细。
* 不把 Findings 改名或收敛为纯 Run Monitoring，不从该页删除 Finding 列表。
* 不在 Findings 或 Finding Detail 提供整改包入口；整改包和整改完成反馈只归 Applications / Application Detail。
* 不实施旧 Spec 0005 的 Work Item / Release Manifest 驱动状态、Owner actions / External blockers、Stalled、Top 5 和 Measurement confidence 页面。
* 不执行扫描，不写 GitHub，不创建 PR，不 Push，不自动改代码，不展示完整 GitHub Job 日志。

## 方案

### 角色与权限

| 页面或入口 | Dashboard Admin | IT Head | Security Admin | Application Owner |
|---|:---:|:---:|:---:|:---:|
| Overview | 是 | 是 | 是 | 否 |
| Findings | 是 | 是 | 是 | 否 |
| Applications | 是 | 否 | 否 | 是 |
| Reports & Audit | 是 | 是 | 是 | 否（ADR 0027 Proposed：是，仅本人负责的 Application） |
| Auth Gateway 管理入口 | 是 | 否 | 否 | 否 |

* Dashboard Admin、IT Head、Security Admin 默认进入 Overview；Application Owner 默认进入 Applications。
* 多角色用户可切换视角。切换后立即重算导航、页面访问与 Application Scope。
* 页面、API、下载和导出共用服务端授权。越权请求不返回业务数据；直接地址和查询参数不能扩大 Scope。
* Dashboard Admin 在 Auth Gateway 搜索用户、分配或撤销角色、配置页面组合和 Application Scope；在 Applications 维护 Application 配置。
* 登录、角色切换、角色 / Scope 变更、导出和权限变更写审计。

### Overview

| 模块 | 要求 |
|---|---|
| 页面筛选 | 时间、Application、负责人、严重程度、Finding State；只作用于本页，四个业务页各自独立；钻取把来源页条件写入目标页作为初始值，之后互不同步（ADR 0024 D14） |
| 核心指标 | 当前 To do、Critical / High / Medium / Low、Overdue、本期 Done、整改率、人均整改耗时；本月 / 14 天 / 本周 / 自选时间；显示环比；只突出 Critical / High / Medium 三格并放在最前（ADR 0024 D10） |
| 整改率 | `本期 Done ÷（期初 To do + 本期首次出现 + 本期再次出现）`，并显示分子 / 分母；0 分母为 `—` |
| 人均整改耗时 | 各负责人本期 Done Finding 的整改耗时之和 ÷ 本期有 Done Finding 的负责人人数；单个 Finding 的整改耗时为本轮首次发现到有效扫描确认 Done 的天数，双负责人各计一次；未 Done 只显示 Age，不以 0 进入汇总；没有 Done 为 `—`（ADR 0024） |
| 趋势 | 周或月的新增、Done、To do、Overdue，可切换严重程度 |
| Application List | 重要等级、To do、Critical / High / Medium / Low、Overdue、最早到期日；按重要程度后再按风险排序 |
| 热点 | Rule、CVE、组件或问题类型，显示受影响 Application 数和近几期变化 |
| AI 风险总结 | 本期变化、需关注 Application、集中问题和下一步建议；每条结论引用 Finding 或 Run |
| 运行异常提示 | 最近扫描失败、长时间未运行、SARIF / JSON 解析失败或结果不完整；可进入 Run 详情 |

Overview API 和 DOM 不得返回或渲染 Run health 表、每条 Workflow health、Run progress，或 CI / CD / UAT 三条 Pipeline 状态明细。

### Findings 与详情

* 列表字段：标题、Application、Rule / CVE、严重程度、Finding State、负责人、发现时间、到期日、剩余工作日、来源 Run。
* 筛选：页面顶部一张筛选卡，包含页面筛选（时间、Application、负责人、严重程度、Finding State，本页独立）与 SLA 状态、搜索、快捷视图、扫描类型、Workflow、发现时间（ADR 0024 D6 第五轮，Proposed：原列表内筛选并入筛选卡，功能不变）；支持排序。
* ~~工作字段：预计完成时间、工作说明、处理中信号~~ 删除（ADR 0035 D1）：Finding Detail 没有可编辑字段，右栏为只读「整改状态」。Priority（P0–P3）按「应用 × 严重级别」设置，
  Finding 上只读，不改变到期日与统计（ADR 0034 D3 / D4）。任何操作都不得写 To do / Done。
* Scan Runs 总览按 Application 显示最近 CI、CD、UAT Workflow 的时间、状态、结果数量和失败原因；支持 Application / Workflow 历史筛选。
* Run 处理阶段固定为接收报告、格式解析、规则处理、结果写入。失败显示阶段、错误信息和受影响范围。
* Run Detail 显示 Repository、Workflow、Run ID、触发时间、Artifact、解析日志、数据数量和错误摘要。
* Replay 仅 Dashboard Admin，可重用已保存原件，不重跑 GitHub Actions；原因必填、幂等、写审计。
* 安全门禁审批仅 Dashboard Admin；审批不改变 Finding State。
* Owner 从 Applications 打开同一 Finding Detail，只能访问自己负责的 Application。
* Findings、Finding Detail 和 Run Detail 都不显示整改包操作。

### Applications

* Owner 当前工作概览显示负责 Application 数、当前 To do、Critical / High / Medium / Low、Due soon、Overdue、本期 Done 和整改率，并列出最近到期与优先处理项。
* Application 列表显示名称、负责人、最近扫描、CI / CD / UAT 状态、To do、各严重级别、Overdue、整改率和人均整改耗时。
* 看板只有 To do / Done 两个 lane。Due soon、Overdue 是标签，不是生命周期状态（「处理中」信号由 ADR 0035 D1 删除）；禁止拖拽改状态。
* 页面筛选的 Application 字段可多选，勾选后点「应用」生效，所应用的范围决定指标带（合计）、看板分节、Application 列表与集中整改机会；看板按所应用的
  Application 分节列出，每节有自己的整改包下载，不再有看板自己的 Application 选择器（ADR 0024 D7 / D14 第五、六轮，Proposed）。
* 集中整改机会按重复 Rule、CVE 或组件提示统一升级依赖、模板或公共配置的影响范围；只给建议，不自动改变数据。
* Application Detail 显示基本信息、重要程度、Owner、Repository、Workflow、最近扫描、问题分布、趋势、Overdue 和历史 Run。
* Dashboard Admin 维护名称、重要程度、Owner、GitHub Repository、CI / CD / UAT Workflow、通知对象和扫描周期；保存前校验，写前后值审计。

#### 整改包下载

整改包是 Applications / Application Detail 的整改操作。Dashboard Admin 可为任意 Application 生成；Application Owner 只能为自己
负责的 Application 生成。~~用户可为单个 Finding 或同一 Application 内选中的一组 Finding 生成 ZIP。~~ ADR 0035 D5：一个 Application 一个 ZIP，
包含该 Application 当前全部 To do Finding，不受页面筛选影响。系统在生成时重新校验 Application Scope，记录下载人、生成时间、问题清单和文件校验值。

| 文件 | 内容 |
|---|---|
| `README.md` | Application、Repository、Workflow、Run、生成时间、问题数量和建议处理顺序 |
| `findings.json`、`findings.csv` | Finding ID、标题、严重程度、Priority、Rule / CVE、位置、首次及最近发现时间、SLA 和来源 Run |
| `report-evidence/` | 经过脱敏的 SARIF / JSON 原始片段、相关日志摘要、Artifact 引用和校验信息 |
| `remediation-guide.md` | 逐项说明风险、修复建议、可能受影响范围、验收标准和建议执行的安全回归测试 |
| `AI_PROMPT.md` | 要求 AI 先核对 Finding 与位置、只修改必要代码、补充或更新测试、说明安全影响，并在上下文不足时请求最少量相关代码 |
| `manifest.json` | 包内文件、版本、来源 Run、生成参数和 SHA-256 校验值 |

整改包不包含完整代码仓库、Secret、访问令牌或未经脱敏的敏感信息，也不会自动把内容发送给外部 AI。用户应在公司批准的
AI 环境中使用，并对 AI 生成的修改、测试结果和安全影响进行人工复核。系统保持 GitHub 只读，不写入代码、不创建 PR、
不 Push，也不自动标记问题已修复。

#### 整改完成判定

Application Owner 完成代码修改后无需在本平台重复上传材料。Applications 看板和 Application Detail 使用该 Finding 后续所属
安全检测的有效结果反馈整改是否完成：问题仍出现时保持 To do；所有 active、曾发现该 Fingerprint 的 Scan Series 都以更新且
有效的 absent 快照确认消失后进入 Done。数据缺失、扫描失败、解析异常、DQ 异常或尚未更新的 Series 不能作为完成依据。

### Reports & Audit

* Dashboard Admin、IT Head、Security Admin 按报告视图的页面筛选（时间、Application、负责人、严重程度、Finding State）生成 CSV / PDF；报告视图不显示指标带（ADR 0024 D10、D14）。
  页头以「报告 / 审计」切换两个视图（ADR 0024 D10 第五轮，Proposed）。Application Owner 也可访问两个视图，选项、数字、导出与审计事件只限本人负责的
  Application 与本人执行的事件（ADR 0027，Proposed）。
* 周期报告显示当前 To do、Critical / High / Medium / Low、Overdue、本期 Done、整改率、人均整改耗时、Application 重要程度、主要变化和待跟进事项。
* 每次生成保存数据快照和统计口径，可按日期查找、重新下载并比较周期（ADR 0024 D10 第六轮，Proposed：报告快照库移出范围，不保存、不按日期查找或
  重新下载报告快照；周期比较由报告视图「周期对比」的本期 / 上期给出；导出写审计，不生成快照）。
* 审计覆盖登录、角色切换、角色 / Scope 变化、应用 Priority 设置 / 工作说明、整改包下载、Owner 调整、报告导出、提醒、安全门禁审批和 Replay。
  审计视图按登录与权限、问题处理、整改包、导出、提醒、门禁与重放六类显示，有自己的时间、操作人、事件类型与内容筛选；扫描导入结果在 Run 记录中查看
  （ADR 0024 D10 / D14 第五轮，Proposed）。
* **ADR 0035 D4（2026-11-25）**：页面改名「报告」，删除审计视图、审计筛选与 `view_audit`；审计照常写入，界面不提供查看。上两条中关于审计视图的内容不再适用。

### API 契约变化

| 接口 | 要求 |
|---|---|
| `GET /api/me` | 返回四角色、当前视角、页面访问组合和 Application Scope |
| `GET /api/overview` | 返回 §Overview 模块和 `run_anomalies`；删除 Overview `run_health` 消费方 |
| `GET /api/findings`、`GET /api/findings/{id}` | 支持列表、筛选、详情与 Owner Scope |
| ~~`POST /api/findings/bulk`~~ | 删除（ADR 0034 D4）；~~工作字段走 `PATCH /api/findings/{id}`~~ `PATCH /api/findings/{id}` 随工作字段删除（ADR 0035 D1） |
| `GET /api/scan-runs/groups`、`GET /api/scan-runs`、`GET /api/scan-runs/{id}` | Findings 的 CI / CD / UAT 总览、历史、详情和四阶段状态 |
| `POST /api/scan-runs/{id}/replay` | Dashboard Admin、原因必填、幂等、审计 |
| `GET /api/applications`、`GET/PATCH /api/applications/{id}` | Owner / Dashboard Admin Scope；列表含精简 Pipeline 状态 |
| `POST /api/applications/{id}/remediation-package` | ~~单个 / 多选 Finding 整改包~~ 按 Application 生成、含全部 To do Finding，不接受 `finding_ids`（ADR 0035 D5）；Scope 复核、异步生成、校验值和下载审计 |
| `GET /api/reports`、~~`GET /api/audit-events`~~ | 仅 Dashboard Admin、IT Head、Security Admin（ADR 0027 Proposed：Application Owner 亦可，按其 Application Scope 过滤，范围外 `application_id` 返回 404）；`GET /api/audit-events` 下线（ADR 0035 D4） |

兼容期可保留 `/api/run-health`，但 Overview 不得请求、渲染或导出该接口的数据。

### 通知

* Critical / High 新问题立即通过 Teams 或邮件提醒。
* Due soon 是到期前 3 个香港工作日，每日向 Owner 发送摘要。
* Overdue 当日提醒 Owner；逾期满 3 个香港工作日仍未完成时提醒数据范围覆盖该应用的管理员（ADR 0034 D5）。
* 发送结果写审计；所有显示时间使用 HKT。

## 验收标准

1. 四角色登录、默认页、视角切换、角色专属导航和 Application Scope 正确；直接地址、参数、下载和导出均不能越权。
2. Application Owner 只能看到 Applications；IT Head / Security Admin 看不到 Applications；Dashboard Admin 可访问四页和 Auth Gateway 管理入口。
   （ADR 0027 Proposed：Application Owner 另可看到 Reports & Audit，只含本人负责的 Application 与本人执行的事件。）
3. Overview 的页面筛选只作用于 Overview，不改变其他页面的筛选；Overview 的指标、整改率、人均整改耗时、趋势、Application List、热点、AI 总结和运行异常提示与同一筛选集合一致。
4. Overview 页面、API 响应和导出没有 Run health 表、Workflow health 或 CI / CD / UAT 三条 Pipeline 状态明细。
5. Overview 异常提示覆盖扫描失败、长期未运行、解析失败和结果不完整，并能进入授权 Run 详情。
6. 整改率公式、分子分母、0 分母 `—`、未 Done Age 和 Done 样本耗时正确。
7. Findings 显示 Finding 列表和全部指定筛选；没有批量更新，任何操作都不允许人工写 To do / Done。
8. Findings 的 Scan Runs 总览按 Application 显示 CI / CD / UAT 最近状态，并可按 Workflow / Application 查看历史。
9. Run 四阶段、错误阶段、受影响范围、详情和 Replay 原因 / 幂等 / 审计正确。
10. Findings 和 Finding Detail 不显示整改包入口；整改包只从 Applications / Application Detail 生成。
11. 整改包文件齐全、校验值正确、权限在生成时复核，且不含 Secret、Token、完整代码仓库或未脱敏内容。
12. Application Owner 从 Applications 打开自己 Scope 内的 Finding Detail 和整改包；越权对象不返回数据。
13. Applications 概览、列表、两 lane、集中整改机会、详情和 Pipeline 摘要正确；Pipeline 摘要不出现在 Overview。
14. 有效扫描仍出现时保持 To do，全部 active bindings 确认消失后进入 Done；数据缺失、扫描失败、解析异常或 DQ 异常不能误判完成。
15. Dashboard Admin 的 Application / Owner / Workflow 配置校验、乐观锁和前后值审计正确。
16. Reports & Audit 的权限、筛选、快照、重新下载、周期比较和审计事件范围正确。（ADR 0024 D10 第六轮 Proposed：快照与重新下载移出范围；ADR 0027 Proposed：权限含 Application Owner 的本人范围；ADR 0035 D4：页面改为「报告」，没有审计视图。）
17. Critical / High、Due soon、Overdue 提醒的时间、收件人与审计符合本 spec。
18. Datafabric2、Intelligence Hub、Gold Bar management system 在首期 Registry、权限与页面中可用。
19. DQ 异常显示状态而不是 0；To do / Done 与 Spec 0009 的多 Series 状态一致。
20. 1440、1280、719、390 宽度下无页面级横向溢出，键盘可操作，扫描器文本按纯文本渲染。

## 测试策略

* 后端：四角色与 Scope、Overview 契约无 `run_health`、Finding 列表 / 工作字段、Application-scoped 整改包、Run 分组 / Replay、Applications 配置、Reports / Audit。
* 前端：角色导航、Overview 模块排除检查、Findings 双职责且无整改包入口、Applications Owner Scope / 整改包 / 完成反馈、Run 四阶段、路由与六态。
* 安全：直接 URL、查询参数、导出、ZIP 生成时的越权负测；ZIP Slip、CSV 注入、Secret / Token 脱敏。
* 浏览器：四种角色和四个目标宽度；逐页核对 Spec 0010 与最新功能需求。

## 工单

| # | 工单 | 阻塞于 | 验证方式 |
|---|---|---|---|
| 1 | 最小闭环：四角色 / 页面包 / Scope + 角色专属导航与默认页 | — | 后端权限测试 + 前端路由测试 |
| 2 | Overview 收敛并删除 Run health / Pipeline 消费方 | 1 | API 契约 + 前端测试 + 浏览器 |
| 3 | Findings 恢复列表、筛选、人工字段与批量更新 | 1 | API / 前端 / 浏览器 |
| 4 | Findings Scan Runs、四阶段、Run Detail 与 Dashboard Admin Replay | 1、3 | Run 查询 / DQ / Replay 测试 |
| 5 | Applications Owner 概览、列表、两 lane、扫描摘要与整改机会 | 1、3、4 | Scope + 前端 + 浏览器 |
| 6 | Applications 整改包、下载审计、安全校验与整改完成反馈 | 4、5 | 内容快照 + 状态投影 + 安全负测 |
| 7 | Dashboard Admin Auth Gateway 和 Application / Workflow 配置 | 1、5 | SSO / 配置 / 审计测试 |
| 8 | Reports & Audit、通知与首期三 Application UAT | 1–7 | 导出 / 通知 / UAT |

## 未决

无产品功能未决。Auth Gateway 的具体路由与 SSO 集成形态由实现设计确定，但不得改变本 spec 的角色、页面或 Scope。
