# Security Scan Control Center（SSCC）产品需求文档（PRD）

> 版本：1.15（删除工作字段与审计页签、应用负责人不进管理后台、重要程度驱动总览排序、整改包按应用下载；1.14：管理员与应用负责人分工、按应用设置 Priority、应用增删、手动上传简化；1.13：整改看板并入安全问题列表、功能可按人调整；1.12：删除 Applications 页、三个角色、手动上传）
> 日期：2026-11-25（Asia/Hong_Kong）
> 状态：已确认；功能范围以本 PRD、已批准 spec 与 ADR 为准（1.12–1.15 由 spec 0014–0016 于 2026-11-25 实施）
> 依据：最新确认的 v2 功能需求、[GitHub 输入契约](input-contract.md)、已批准的
> [Spec 0009](specs/0009-source-independent-fingerprint-and-series-state.md) 与当前代码。
>
> 每项需求标注与当前代码的对应关系：**已实现** / **部分实现** / **待实现**。
>
> 变更记录：
> - 1.15（2026-11-25 第四轮，需求方审阅第三轮原型后提出）：删除「更新工作字段」（预计完成时间、工作说明、处理中，`update_work_fields`），问题详情右栏改为只读「整改状态」卡，
>   整改进度只由扫描决定；`maintain_application`、`maintain_owners` 不能授予应用负责人，管理后台只对平台管理员与管理员开放；管理后台「应用」页签的「负责人」按钮改为
>   「负责人与重要程度」，重要程度决定总览应用列表的默认排序（关键 → 高 → 中，同级按风险分）；「报告与审计」改为「报告」，删除审计页签与 `view_audit`（审计照常写入）；
>   整改包一个应用一个、包含该应用全部待整改问题，组头「下载整改包（n）」不需勾选即可用，删除卡片勾选与卡片整改包按钮
>   （[ADR 0035](adr/0035-drop-work-fields-and-audit-view-importance-sort-package-per-application.md)；[Spec 0014](specs/0014-overview-remediation-board.md) / [Spec 0015](specs/0015-three-roles-configurable-permissions.md) 第四轮修订）。
> - 1.14（2026-11-25 第三轮，需求方第三轮 grill 确认）：角色按「谁决定 / 谁执行」划分——管理员决定 Priority 与期限、处理传错的上传、维护应用与负责人，
>   默认不再有 `update_work_fields`，新增默认 `maintain_application`、`maintain_owners`；应用负责人记录进度、下载整改包、上传与作废本人应用的扫描结果；只有 `manage_access` 不可下放。
>   管理员数据范围只剩全部 / 指定应用，删除直属上级与汇报链，逾期满 3 个香港工作日提醒覆盖该应用的管理员。Priority 改为按「应用 × 严重级别」在筛选卡「批量调整 Priority」设置，
>   只决定卡片 P 标签与排序，不改到期日与任何统计；删除选择条与批量更新。管理后台增加「应用」页签，「人员」可勾选应用负责人及其应用；「新增应用」移到扫描运行与管理后台，
>   新增「删除应用」（不物理删除，可恢复）。手动上传删除测试范围与复测类型，工具或厂商改选填，序列键为应用 + 测试类型，确认前列出将转为已完成的问题，支持 Word（`.docx`）；
>   总览应用列表的列与原型一致（[ADR 0034](adr/0034-admin-owner-split-priority-by-application-and-simpler-upload.md)，取代 ADR 0031 D2 / D4 / D5 / D7 / D8 / D11、ADR 0033 D4 / D6 / D7、
>   ADR 0032 D2 / D3 / D5 / D7 / D8 / D10 的相应部分；[Spec 0014](specs/0014-overview-remediation-board.md) / [Spec 0015](specs/0015-three-roles-configurable-permissions.md) / [Spec 0016](specs/0016-manual-scan-upload.md) 第三轮修订）。
> - 1.13（2026-11-24 第二轮，需求方两轮 grill 确认）：整改看板从总览移入安全问题的问题列表——按应用分组、组头不变，组内为「待整改 | 已完成」两列紧凑卡片，
>   整改包与批量调整都在列表中；安全问题的 Application 筛选改为与总览相同的多选；总览删除看板，应用列表的严重度 / 待整改 / 已逾期数字与应用名直接钻取到安全问题；
>   应用负责人默认可上传扫描结果；功能可在角色默认之上按人调整（个人调整）（[ADR 0033](adr/0033-board-in-findings-and-per-person-permissions.md)，取代 ADR 0030 D2–D4 / D6 / D8 / D9 与 ADR 0031 D1 的相应部分）。
> - 1.12（2026-11-24，需求方四轮 grill 确认）：
>   ① 删除 Applications 页，整改看板与整改包下载移到总览「应用风险趋势 | 应用列表」与「AI 风险总结 | 热点问题 | 运行异常」之间；总览 Application 筛选改为多选并作用于整页；
>   应用列表增加整改率与人均整改耗时；Application Detail 保留为详情页（[ADR 0030](adr/0030-overview-hosts-remediation-board.md)、[Spec 0014](specs/0014-overview-remediation-board.md)）。
>   ② 角色改为平台管理员、管理员、应用负责人三个；功能权限可由平台管理员在「管理后台」调整，管理员的数据范围按人设置（全部 / 指定 / 本人负责 / 本人及下属负责），
>   新增直属上级与汇报链；多角色按「功能 × 应用」合并，取消查看身份切换；权限修改保存即生效、不填原因；提醒沿汇报链升级
>   （[ADR 0031](adr/0031-three-roles-configurable-permissions-and-scope.md)、[Spec 0015](specs/0015-three-roles-configurable-permissions.md)）。
>   ③ 安全问题 › 扫描运行新增「上传扫描结果」：先选应用，用于数据接入或扫描结果补充；支持 SARIF / JSON、PDF（解析为待确认草稿）与手工录入；
>   确认入库后进入同一套状态与统计，只能作废不能删除；仅手动来源的应用可「新增应用」并显示「已接入（手动）」
>   （[ADR 0032](adr/0032-manual-scan-upload-and-pdf-parsing.md)、[Spec 0016](specs/0016-manual-scan-upload.md)）。
> - 1.11（2026-11-20，Spec 0011 / 0012 批准并实施）：ADR 0024 / 0026 / 0027 改为 Accepted；§11 接口清单按实现更新——人工字段统一为
>   `PATCH /api/findings/{id}`，应用 SLA 只保留批量预览与批量提交（天数为 §10.3 的香港工作日），删除保存视图与单个 Application 的 SLA 接口；
>   新增登录、视角切换、权限门户、接入状态与整改包下载接口。见 Spec 0011 / 0012「实施记录」。
> - 1.10（2026-11-20，ADR 0024 第六轮与 ADR 0027）：Reports & Audit 报告视图只保留周期对比与整改效率，已保存快照、快照对比与报告快照的
>   按日期重新下载移出范围，导出只写审计、不生成快照；Reports & Audit 开放给 Application Owner，只含本人负责的 Application 与本人执行的事件；
>   Applications 的 Application 多选改为勾选后点「应用」生效，指标带为所应用 Application 的合计，整改看板按 Application 分节（每节自己的整改包下载），
>   不再有看板自己的应用选择器。见 [ADR 0024](adr/0024-v2-ui-redesign-zh-default-and-owner-first.md) D7、D10、D14，
>   [ADR 0027](adr/0027-owner-access-to-reports-and-audit.md)，[Spec 0011](specs/0011-v2-ui-redesign-and-i18n.md)。
> - 1.9（2026-11-20，ADR 0024 第五轮）：Findings 页面顶部只有一张筛选卡（页面筛选 + SLA 状态 + 搜索、快捷视图、更多筛选、批量调整 SLA），
>   集中问题卡片的修复方式移入提示；应用 SLA 只从「批量调整 SLA」修改，分组头只读显示「SLA 已调整」；Applications 页面筛选的 Application 字段可多选，
>   整改看板两个 lane 默认折叠；Reports & Audit 分报告 / 审计两个视图（周期对比、整改效率、已保存快照、快照对比；审计事件与审计活动），导出时另存「导出」快照。
>   见 [ADR 0024](adr/0024-v2-ui-redesign-zh-default-and-owner-first.md) D6、D7、D10、D13、D14，[Spec 0011](specs/0011-v2-ui-redesign-and-i18n.md)。
> - 1.8（2026-11-19）：取消「全局筛选」，四个业务页面各有一条相同字段的页面筛选，互不同步，钻取只写入目标页的初始值；
>   Overview / Applications 指标带只突出严重、高危、中危三格，Applications 指标带跟随整改看板所选 Application，Reports & Audit
>   删除指标带并把「生成报告」并入页面筛选；Findings 集中问题恢复为卡片；应用 SLA 设置开放给 IT Head 与 Security Admin，并可在
>   Findings 列表顶端批量调整；侧栏与标题采用 DESIGN (2) 品牌蓝。见 [ADR 0024](adr/0024-v2-ui-redesign-zh-default-and-owner-first.md)
>   D6、D10、D13–D15，[Spec 0011](specs/0011-v2-ui-redesign-and-i18n.md)。
> - 1.7（2026-11-18）：整改包生成与下载、整改完成反馈统一归入 Applications / Application Detail；Findings 与
>   Finding Detail 不再提供整改包入口。Owner 无需上传完成材料，Finding 仍只由后续有效扫描判定 To do / Done；数据缺失、
>   扫描失败或解析异常不能作为完成依据。见 [ADR 0023](adr/0023-application-remediation-actions.md)、
>   [Spec 0010](specs/0010-v2-functional-scope-and-page-access.md)。
> - 1.6（2026-11-17）：采用 Dashboard Admin、IT Head、Security Admin、Application Owner 四角色与页面级权限包；
>   权限管理门户独立于四个业务页面。Overview 删除 Run health 表和 CI / CD / UAT 三条 Pipeline 运行状态，只保留
>   运行异常提示；Findings 恢复 Finding 管理并承载 Scan Runs 总览、Run 状态与 Replay；Applications 成为 Owner
>   唯一业务入口。首期 Application 为 Datafabric2、Intelligence Hub、Gold Bar management system。见
>   [ADR 0022](adr/0022-v2-page-boundaries-and-access.md)、[Spec 0010](specs/0010-v2-functional-scope-and-page-access.md)。
> - 1.5（2026-11-13）：Fingerprint 收敛为单一、位置级 `Rule + Finding + Location` 三元组，Source / Pipeline
>   不参与；不同规范化 Location 是不同 Finding。To do / Done 改为聚合所有 active、曾发现该 Fingerprint 的
>   Scan Series，并按事件时间处理乱序 Run。当前预生产 v1 直接替换并重建，不保留旧 mapping。见
>   [ADR 0021](adr/0021-source-independent-occurrence-fingerprint-and-series-state.md)、
>   [spec 0009](specs/0009-source-independent-fingerprint-and-series-state.md)。
> - 1.4（2026-11-10）：Finding 生命周期收敛为 `To do / Done` 两态；有效扫描中出现即 To do、后续有效扫描
>   不再出现即 Done，不判断 PR / commit / Work Item 是否在修复该问题；响应时间统一为本轮首次出现到首次消失。
>   见 [ADR 0020](adr/0020-scan-presence-two-state-lifecycle.md)、[spec 0008](specs/0008-scan-presence-two-state-lifecycle.md)。
> - 1.3（2026-11-10）：按“角色与需求 → 能力与页面 → Scope / 数据 → 状态流转”重整阅读路径；
>   补充角色价值主张、需求追踪、页面总数和 Scope 判定；状态流转只保留一张确认图。
> - 1.2（2026-11-04）：管理者视角改版——导航收敛为四页、Scan Runs 并入 Findings、删除 System 页（[ADR 0013](adr/0013-management-information-architecture.md)）；
>   Application Owners（1–2 人）取代 Assignee 与 `assigned` 状态（[ADR 0014](adr/0014-application-ownership-replaces-assignment.md)）；
>   统一 Portfolio 统计与 30 天进度口径。实施见 [spec 0002](specs/0002-management-portfolio.md)。
> - 1.1（2026-11-04）：本地数据库版。

---

## 1. 产品概述

### 1.1 定位

SSCC 是一个内部安全整改工作台。它**自己不扫描**：定时从 GitHub Actions 下载安全扫描 workflow 的原始结果
（Artifact 中的 SARIF / JSON），并接受人工上传 GitHub 上没有的检测结果（第三方渗透测试报告、其他工具的结果，ADR 0032），
存进数据库，再把它们变成有责任人、有期限、有证据、可审计的 Finding。

使用者包括 Security/IT、Application Owners、管理层与审计。大家按 Application 看「谁负责、风险如何流入与消化、
当前应先处理什么、扫描是否可信」。责任人是 **Application Owners**（每个 Application 1–2 人），不再逐条分派 Finding（ADR 0014）。

工作分三段：

| 阶段 | 做什么 | 落到哪里 |
|---|---|---|
| Scan（采集） | 定时拉取 Workflow Run 和 Artifact，原始文件落盘；人工上传的文件与报告经确认后入库 | `scan_runs`、`artifacts`、`manual_uploads`、`backend/.sscc-blobs/` |
| Identify（识别） | 版本化 Parser 解析、数据质量校验、指纹去重 | `artifact_parses`、`observations`、`findings` |
| Track（追踪） | Application Owner 负责制、SLA、扫描驱动的 To do / Done、整改包、安全门禁审批、报表和审计（1.15 起审计只在服务端） | `application_owners`、`finding_response_cycles`、`evidence`、`status_history`、`audit_events`（`assignments` 只读保留历史） |

### 1.2 要解决的问题

1. **汇总报告会“说谎”。** 真实数据中 Semgrep SARIF 有 13 条结果，HTML 汇总显示 0 条（结果全部带 `nosemgrep`
   in-source suppression，且严重度只存在于 rule default 中）。SSCC 只认原始 SARIF/JSON，HTML 不作为数据源。
2. **Artifact 只保留 7 天。** 过期后扫描结果永久丢失，必须在过期前下载并本地留存。
3. **扫描结果没有人负责。** 结果散落在 GitHub Actions 页面里，没有责任人、期限、证据和关闭记录；
   旧设计中责任人有三个互不一致的来源（联系字段、Entra 组、分派记录），双人负责会被重复统计。
4. **看不到全局。** 管理层无法跨 Application 查看风险、逾期、SLA 达标情况、近 30 天整改进度与需要调查的扫描异常。
5. **无法审计。** 没有办法还原“某次扫描发现了什么、谁在何时如何处理”。

### 1.3 目标与成功指标

| 目标 | 指标 |
|---|---|
| 扫描不漏 | 已登记 workflow 的 Run 100% 入库；Artifact 在过期前 100% 落盘 |
| 结果不丢 | 每个 Run 的原始记录数 = 导入 Observation 数；异常时显示数据质量状态，**绝不显示为 0** |
| 问题有人管 | 每个 active / official Application 有 1–2 位 Owner；每个 Finding 明确为 To do 或 Done，并有按严重度与应用 SLA 计算的到期日 |
| 整改在推进 | 每个 Reporting window 的 New、Done、Reappeared、To do at period end 与当前行动可见；组合汇总不重复计算共同 Owner |
| 时效 | Run 完成到 Finding 可见 ≤ 15 分钟（轮询周期）+ 处理时间 |
| 可审计 | 所有状态变更、审批、导出、重放都有追加式审计记录，哈希链校验通过 |

### 1.4 不做什么

- 不执行扫描，不重跑 workflow，不修改代码或配置；
- 不在 GitHub 上创建或修改 Issue、PR、Check（GitHub 权限全程只读）；
- 不自动修复漏洞，不提供单一综合安全分数；
- 不以 HTML / Markdown 报告作为统计来源；PDF / Word 报告只能先解析为待确认草稿、经人逐条确认后入库，报告本身不直接计数（ADR 0032 / 0034）；
- 不在 SSCC 中展示完整 GitHub Job 日志。

---

## 2. 用户角色与权限

ADR 0031 / Spec 0015（2026-11-24）起，权限不再按「角色看哪些页面」写死，而是「角色决定能做什么，数据范围决定对哪些 Application 做」，
由平台管理员在管理后台配置。取代 1.6 起的四角色与页面级权限包（ADR 0022 D1）。1.14 起角色按「谁决定 / 谁执行」划分：整改由应用负责人执行，优先级和期限由管理员决定（ADR 0034）；
1.15 起整改进度只由扫描决定，没有人工填写的工作字段（ADR 0035）。

### 2.1 角色与数据范围

| 角色 | 代码 | 要完成的工作 | 数据范围 | 获得方式 |
|---|---|---|---|---|
| 平台管理员（Dashboard Admin） | `dashboard_admin` | 系统管理者：管理账号、角色与功能权限、数据范围；Replay 与安全门禁审批；以及全部业务功能 | 固定为全部 Application | 管理后台授予；可以有多位，至少保留一位启用中的 |
| 管理员（Admin） | `admin` | 监督管控者（安全团队、部门主管）：查看组合风险与整改，决定先修什么、多久修完（Priority、应用 SLA），处理传错的上传，维护应用、重要程度与负责人，导出报告（按功能表） | 平台管理员逐人设置，二选一：全部应用（默认，含以后新增的）或指定应用（固定清单） | 管理后台授予 |
| 应用负责人（Application Owner） | `application_owner` | 整改执行者：在本人负责的 Application 上下载整改包、上传与作废扫描结果，查看报告（按功能表）；没有管理后台（ADR 0035 D2） | 固定为本人负责的 Application | 登记为 Application Owner 即自动获得（ADR 0014）；也可在管理后台「人员」勾选并选择负责的应用（ADR 0034） |

- 不提供新建角色；同一角色的功能默认对所有持有人相同，平台管理员可按人在角色默认之上开放或收回单项功能（个人调整，ADR 0033 D7），人与人之间的其余差异由数据范围区分。原 IT Head、Security Admin 授权迁移为管理员，界面不再出现这两个名称。
- **数据范围规则**：管理员 `all` 全部应用（之后新增的应用自动进入）或 `selected` 指定应用（数据范围为指定应用的管理员新增的应用自动加入其清单）；应用负责人固定 `owned` 本人负责；平台管理员固定 `all`。不设直属上级与汇报链（ADR 0034 D5）。
- **多角色**：一个人可同时是管理员与应用负责人。能否在 Application A 上执行功能 P = 是否存在一个角色分配拥有 P 且 A 在该分配的数据范围内（「功能 × 应用」取并集）。
  不提供「查看身份」切换。
- 没有任何角色、也不负责任何 Application 的人登录返回「账号尚未开通」（Spec 0012 不变）。

### 2.2 功能权限

每项功能只在持有人的数据范围内生效；下表为角色默认值（ADR 0034 D2，1.15 删除 `view_audit`、`update_work_fields`），平台管理员可调整管理员、应用负责人的角色默认，也可按人调整（个人调整只在该角色分配的数据范围内生效；修改角色默认时已个人调整的项保持不变）。`manage_access` 锁定在平台管理员，不可下放，也不能按人开放；`maintain_application`、`maintain_owners` 不能授予应用负责人（按角色与按人都锁定，ADR 0035 D2）。

| 功能 | 代码 | 平台管理员 | 管理员默认 | 应用负责人默认 |
|---|---|:-:|:-:|:-:|
| 查看总览 | `view_overview` | ✔ | ✔ | ✔ |
| 查看安全问题（含问题列表两列）与问题详情 | `view_findings` | ✔ | ✔ | ✔ |
| 查看扫描运行与运行详情 | `view_scan_runs` | ✔ | ✔ | ✔ |
| 查看报告、导出 CSV / PDF | `view_reports` | ✔ | ✔ | ✔ |
| 下载整改包（按应用，含该应用全部待整改问题） | `download_remediation_package` | ✔ | ✔ | ✔ |
| 调整 Priority（按应用 × 严重级别） | `set_priority` | ✔ | ✔ | — |
| 调整应用 SLA | `set_application_sla` | ✔ | ✔ | — |
| 上传扫描结果、手工录入 | `upload_scan_results` | ✔ | ✔ | ✔（ADR 0033） |
| 作废手动上传 | `void_manual_upload` | ✔ | ✔ | ✔（ADR 0034） |
| Replay | `replay` | ✔ | — | — |
| 安全门禁审批 | `decide_security_gate` | ✔ | — | — |
| 维护应用配置（含重要程度、新增、删除应用） | `maintain_application` | ✔ | ✔ | 不可授予 |
| 修改应用负责人 | `maintain_owners` | ✔ | ✔ | 不可授予 |
| 权限管理（人员、角色、数据范围、角色功能与个人调整） | `manage_access` | ✔（不可下放） | — | — |

- **页面由功能推导**：总览需要 `view_overview`；安全问题需要 `view_findings` 或 `view_scan_runs`；报告需要 `view_reports`。默认三个角色三页都可见；
  首页为总览（不可见时为第一个可见页面）。
- 页面、API、下载和导出使用同一套服务端判定；对象所属 Application 不在任何查看范围内一律 404，可见但缺功能时 403。任何功能都不能手工写 To do / Done。
- 持有 `maintain_application` / `maintain_owners` 的管理员能新增、删除应用和修改负责人，等于在其范围内间接授权（成为负责人即获得该应用的访问权）；靠管理后台「应用」页签与服务端审计事后核对。恢复已删除的应用需要 `manage_access`。
- 审计：所有写操作照常写入只追加的审计（铁律 4 / 6）；1.15 起界面不提供审计查看（删除审计页签与 `view_audit`，ADR 0035 D4），需要核查时由平台管理员在服务端调取。
- 本地免登录模式仅用于开发；该模式按平台管理员处理且只能监听本机地址。

### 2.3 登录与管理后台

登录（ADR 0026 / 0029 / Spec 0012 / 0013，已实施 2026-11-23）：CSOP 企业账号（@csopasset.com）。Entra 就绪前以 `SSCC_AUTH_MODE=password` 作为本机、UAT、Production 的正式登录方式。
平台管理员在管理后台为每个人添加账号并设置初始密码（默认随机生成，只显示一次），可重置密码、修改邮箱与姓名、停用 / 启用，并看到账号状态、密码状态与最近登录——**看不到任何密码**（只存 argon2id 哈希）。
初始密码首次登录必须修改、7 天未修改作废；用户在侧栏「修改密码」；忘记密码由管理员重置。Entra 就绪后整体切换并清除全部密码哈希。

管理后台（原「权限门户」，ADR 0031 / 0034 / 0035）独立于业务页面，只对平台管理员与管理员开放，三个页签：「人员」「角色与权限」只对持有 `manage_access` 的平台管理员开放；「应用」对持有 `maintain_application` 或 `maintain_owners` 的人开放（这两项不能授予应用负责人），只列其数据范围内的应用。

| 页签 | 内容 |
|---|---|
| 人员 | 账号区（ADR 0029）；角色（三个角色都可勾选：管理员选数据范围「全部应用 / 指定应用」，指定应用时选应用；应用负责人勾选此人负责的应用）；「功能」区：此人每个角色一列，默认跟随角色，与默认不同的项标「个人调整」，可恢复角色默认（ADR 0033） |
| 应用 | 数据范围内的应用：名称、重要程度、负责人、接入状态；新增、删除应用（`maintain_application`）；每行「负责人与重要程度」：对话框上方重要程度（关键 / 高 / 中，需 `maintain_application`），下方负责人（需 `maintain_owners`），缺少的一项只读；「已删除」中由平台管理员恢复（ADR 0034 D8、ADR 0035 D3） |
| 角色与权限 | 功能 × 三个角色勾选表；平台管理员列全部勾选且不可改，`manage_access` 一行锁定，应用负责人一列的 `maintain_application`、`maintain_owners` 锁定为不勾选；显示每个角色的持有人数与「n 人有个人调整」 |

- 人员、负责人、重要程度与角色功能的修改点「保存」直接生效，不填原因、不弹确认框（删除应用另有确认框，见 §6.2）；每次保存写审计（操作人、时间、变更前后值）并带 `row_version`；
  重要程度写 `application.importance_changed`，负责人写 `application.owners_changed`。
- 「人员」中勾选应用负责人的应用，与问题列表组头、Application Detail、「应用」页签修改负责人，改的是同一份负责人登记（`application_owners`），每个应用写一条 `application.owners_changed`。
  每个应用 1–2 位负责人：加入第三位或让某个应用没有负责人的修改不能保存，就地提示应用名与现有负责人。
- 不能撤销自己的平台管理员角色、不能停用自己、不能撤销或停用最后一位启用中的平台管理员。
- 登录、角色与数据范围变化、角色功能变化、负责人与重要程度变化、应用新增 / 删除 / 恢复、导出均写审计；会话过期后必须重新登录。

---

## 3. 核心概念

| 术语 | 含义 |
|---|---|
| 管理后台（Admin console） | 原「权限门户 / Auth Gateway 管理入口」；业务页面之外的三个页签：人员、角色与权限（平台管理员）与应用（持有 `maintain_application` / `maintain_owners` 的人，只列其数据范围内的应用）；只对平台管理员与管理员开放（ADR 0031 / 0034 / 0035） |
| 功能权限（Permission） | 角色能做的一件事（如 `view_overview`、`upload_scan_results`），只在数据范围内生效；页面由查看类功能推导。取代 Page access bundle（ADR 0031） |
| 个人调整（Personal adjustment） | 平台管理员在角色默认之上为某个人的某个角色单独开放或收回的功能；只在该角色分配的数据范围内生效，不随角色默认变化（ADR 0033） |
| 数据范围规则（Scope rule） | 一条角色分配作用于哪些 Application：管理员为全部 / 指定应用；应用负责人固定本人负责；平台管理员固定全部（ADR 0034） |
| Application | 被管理的业务系统，稳定 ID（如 `datafabric2`）。`tracking_mode=dry_run` 时结果不计入正式 KPI |
| 删除应用（Remove application） | 持有 `maintain_application` 的人移除一个应用：从所有页面、筛选、统计、提醒中消失并停止采集；问题、运行、上传原件与审计保留，平台管理员可恢复；不是物理删除（ADR 0034 D8） |
| Application Owners | 每个 Application 1–2 位责任人（`application_owners`），是责任的唯一来源，也自动带来应用负责人角色；持有 `maintain_owners` 的人（平台管理员、管理员；不能授予应用负责人）修改（ADR 0031 / 0034 / 0035） |
| Owner group（Owner 组合） | 按 Owner 有序组合分组的统计单位；双 Owner 的 Application 作为一个组合行，不拆分重复计数 |
| Repository / Environment / Workflow | Application 下登记的 GitHub 仓库、环境（如 UAT）和必需的扫描 workflow（带预期频率和 Artifact 契约） |
| Scan Tier / Stage / Profile | Basic / Deep 覆盖深度、PR / main / release / post-release 阶段，以及可版本化的 scanner + ruleset + target scope 契约；三者属于来源与覆盖，不是 Finding type |
| Scan Run | 一次 GitHub Workflow Run（含 attempt），或一次确认入库的手动上传（`M-000123`，ADR 0032） |
| 手动上传（Manual upload） | 先选应用，再上传 SARIF / JSON、PDF / Word 或手工录入，经待确认草稿逐条核对后入库；用途为数据接入或扫描结果补充；归属手动检测序列（应用 + 测试类型）；只能作废不能删除（ADR 0032 / 0034） |
| Artifact | Run 上传的产物 zip；首次下载即按 SHA-256 落盘，之后不可改 |
| Observation | 某次 Run 对某个问题的一次观测，**事实字段不可改写** |
| Fingerprint | 同一 Asset Scope 内一个具体漏洞位置的身份证：规范化 `Rule + Finding + Location`；Source、Pipeline、Run 与时间不参与 |
| Finding | 一个 Fingerprint 对应的一张漏洞卡；不同规范化 Location 是不同 Finding，不建立父级漏洞标识 |
| Scan Series | 持续产生某一资产 / target coverage 完整快照的登记扫描序列；只作 provenance 和状态聚合，不进入 Fingerprint |
| Finding State | 只有 `To do / Done`：任一 active Series Binding 仍出现即 To do；所有 active bindings 都有更新且有效的缺失快照才 Done |
| Response time | 本轮任一 active Binding 首次出现到所有 active bindings 首次 all-clear；未 Done 时只显示 Age，不记 0 |
| Scanner Severity / Priority | 扫描器原始严重度（不可改）/ 按「应用 × 严重级别」设置的处理优先级 P0–P3（默认 Critical P0、High P1、Medium P2、Low P3，Info 不设），只决定卡片 P 标签与排序，不改到期日与任何统计；问题上只读（ADR 0034 D3，取代 Triage 后的 Business Priority） |
| 30 d progress | 兼容指标：期初仍 To do 与期间新出现的 Finding 中，当前已 Done 的比例（口径见 §6.1） |
| Run anomaly | 扫描失败、长时间未运行（手动来源不适用）、SARIF / JSON 解析失败或结果不完整；Overview 只显示异常提示，不显示 Run health 表或三条 Pipeline 状态 |
| Scan run summary | Findings 中按 Application / Workflow 查看 CI、CD、UAT 最近 Run、处理阶段、结果数量和失败原因；按数据范围显示；手动上传按手动检测序列显示 |
| DQ Status | 数据质量状态：Passed、Passed with warnings、Missing Artifact、Unsupported Schema、Partial Import、Data Quality Failed、Not Applicable |
| Preliminary | PR candidate 等尚未成为正式交付基线的 Observation scope；不是 Finding type，不进入正式指标，不能只凭 branch 名推断 |
| Security gate decision | 持有 `decide_security_gate` 的人（默认平台管理员）在安全问题中作出的门禁审批决定；理由和前后值写审计，不改变 Finding State |

---

## 4. 部署形态

本期以**本地单机模式**运行，代码与目标 Azure 生产形态共用，通过环境变量切换。

| 组件 | 本地模式（本期） | 目标生产模式（Azure） | 状态 |
|---|---|---|---|
| 业务数据库 | SQLite 单文件 `backend/sscc-dev.db`（WAL） | Azure SQL Database | 已实现 |
| 原始 Artifact 存储 | 本地目录 `backend/.sscc-blobs/` | 私有 Blob Storage | 已实现 |
| 任务队列 | 数据库 `jobs` 表 | `jobs` 表 + Storage Queue 唤醒 | 已实现 |
| 同步触发 | **定时轮询**（本机无公网入口，Webhook 不可达） | Webhook + 定时轮询兜底 | 已实现（轮询） |
| GitHub 凭据 | Fine-grained PAT（推荐）或 GitHub App | GitHub App（私钥在 Key Vault） | PAT **待实现**，App 已实现但未安装 |
| 身份 | 免登录，匿名用户视为平台管理员（仅开发、本机）；或管理员开通的账号密码（`password` 模式，ADR 0029） | 过渡期：`password` 模式 + 管理后台；目标：Microsoft Entra ID SSO + 管理后台 | 免登录与 `password` 模式已实现（Spec 0013，取代 `local_test`）；Entra 待租户注册 |
| 通知 | `log` 模式：写入 `notifications` 表，不外发 | Teams + Graph 邮件 | 已实现 |
| 进程 | API（uvicorn）+ Worker + 前端（Vite / nginx） | 三个 Container App | 已实现 |

---

## 5. 信息架构

### 5.1 需求到能力与页面的追踪

| 需求 ID | 角色需求 | 首版能力 | 承载页面 | 关键数据 |
|---|---|---|---|---|
| N1 | 管理者与负责人看组合风险与整改情况 | 页面筛选（Application 多选）、核心指标、整改率、人均整改耗时、应用风险趋势、应用列表（数字钻取到问题）、热点、AI 风险总结、运行异常提示 | 总览 | Finding、SLA、Application、异常 Run |
| N2 | 集中处理问题、整改并核对扫描证据 | 按应用分组的「待整改 \| 已完成」两列问题列表、筛选排序、按应用批量调整 Priority 与 SLA、按应用下载整改包、Scan Runs 总览、Run 详情与 Replay | 安全问题、问题详情、运行详情、Application Detail | Finding、Observation、Run、Artifact、审计 |
| N3 | 应用负责人处理责任范围内的问题 | 按本人范围的总览指标、问题列表两列、整改包、上传扫描结果、扫描驱动的整改完成反馈 | 总览、安全问题、Application Detail、问题详情 | Owner、Finding、SLA、Run 摘要 |
| N4 | 复核周期结果 | 周期报告（周期对比、整改效率）、CSV / PDF 导出，按数据范围；操作历史照常写入审计，界面不提供查看（1.15，ADR 0035） | 报告 | Finding、SLA、导出记录 |
| N5 | 每个人只看到获授权的功能与 Application | 登录、三个角色、可调整的功能权限、数据范围规则、负责人登记、服务端判定 | 管理后台、全部业务页面 | Principal、Role、Permission、Scope rule、Application Owners |
| N6 | 补充 GitHub 上没有的检测结果，或接入没有流水线的应用 | 上传扫描结果（SARIF / JSON、PDF / Word、手工录入，均经待确认草稿）、确认入库、作废、新增与删除应用 | 安全问题 › 扫描运行、运行详情、管理后台 › 应用 | 手动上传、手动检测序列、Finding |

### 5.2 页面数量

共有 3 个业务导航页、1 个独立管理后台和 3 个详情页（1.12 起删除 Applications 导航页，ADR 0030）。旧地址重定向不算新页面。

| 类型 | 页面 | 路由 | 谁能看到（默认） |
|---|---|---|---|
| 独立入口 | 登录页 | `/login`（ADR 0026 / 0029） | 全部用户 |
| 独立入口 | 管理后台 | `/gateway` | 人员、角色与权限：平台管理员（`manage_access`）；应用：`maintain_application` / `maintain_owners`（平台管理员、管理员；不能授予应用负责人） |
| 主导航 | 总览 | `/` | `view_overview`（默认三个角色） |
| 主导航 | 安全问题 | `/findings` | `view_findings` / `view_scan_runs`（默认三个角色） |
| 主导航 | 报告 | `/reports` | `view_reports`（默认三个角色） |
| 详情 | 问题详情 | `/findings/:id` | 从安全问题或 Application Detail 进入；受数据范围限制 |
| 详情 | 运行详情 | `/findings/runs/:id` | `view_scan_runs`；受数据范围限制 |
| 详情 | Application Detail | `/applications/:id` | `view_overview`；从安全问题组头或总览应用列表的应用名进入；受数据范围限制 |

### 5.3 导航与层级

```text
登录页 → 按功能权限与数据范围计算导航（ADR 0031）
管理后台         /gateway              人员 · 角色与权限（仅平台管理员）· 应用（维护应用或负责人的管理员）

总览             /                     指标、应用风险趋势、应用列表（数字钻取到安全问题）、AI 风险总结、热点、运行异常
安全问题         /findings             按应用分组的「待整改 | 已完成」两列问题列表与整改包 + 扫描运行（含上传扫描结果、新增与删除应用）
├── Application Detail  /applications/:id
├── 问题详情         /findings/:id
└── 运行详情         /findings/runs/:id
报告             /reports              周期报告（没有审计页签，1.15）

重定向：/applications → /findings（带入 application_id）；/scan-runs → /findings；/scan-runs/:id → /findings/runs/:id；/system → Not found
```

`/findings` 的页面名称保持 Findings（界面「安全问题」）。Scan Runs 是该页内的运行监测模块，不取代 Finding 列表。Overview 不显示
Run health 表或 CI / CD / UAT 三条 Pipeline 状态。System 页保持删除。

### 5.4 Scope 如何确定

本 PRD 中的 `Scope` 有四种，不可混用：

| Scope | 判定方式 | 结果 |
|---|---|---|
| 产品 Scope | 只做 Scan 结果采集、Identify 与整改 Track；不执行扫描、不写 GitHub、不自动修代码 | 决定系统做什么和不做什么 |
| 访问 Scope | 每条角色分配的数据范围规则：平台管理员全部；管理员全部 / 指定应用；应用负责人为 `application_owners`（ADR 0031 / 0034） | 决定用户对每项功能能读取、写入和导出的 Application 集合；越权不返回业务数据 |
| 统计 Scope | 用户访问 Scope ∩ 页面选择的 Application ∩ 未删除的 `official` Application ∩ Reporting window；只有正式、DQ 合格、可计数的 Observation 进入 KPI | 决定 KPI、图表、报表的分子分母；异常显示状态，不伪装成 0 |
| 状态自动化 Scope | 有效 Run 已完整导入、DQ 合格并归属一个已登记 Scan Series；Finding 只绑定曾发现它的 Series | 任一 active binding present 即 To do；全部 active bindings 更新且 absent 才 Done；Pipeline / scanner 不进入 Fingerprint，但 stale / DQ / 未更新 Series 会阻止误关 |

数据存储边界：业务事实和状态事件进入 SQL 数据库；原始 Artifact 进入只写一次的 Blob / 本地文件存储；Secret 只保存脱敏值与带密钥 hash；HTML 报告不是数据源。详细表归属见 §8，字段见 [field-dictionary.md](field-dictionary.md)。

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

**页面筛选（ADR 0024 D14，ADR 0030 / 0033 修订）。** 总览、安全问题（问题列表）、报告页头下方都有同一组筛选：时间（本月、
近 14 天、本周、自选）、Application、负责人、严重程度、Finding State。每页的筛选只作用于本页，互不同步，从导航切换页面不带走筛选；
跨页钻取把来源页条件与钻取条件写入目标页 URL 作为初始值，之后两页各自变化。Finding State 默认「To do 和 Done」（安全问题即两列都显示，ADR 0033）。
Scan Runs 视图不显示页面筛选。安全问题的页面筛选与列表筛选合并为页面顶部一张筛选卡，第一行另加 SLA 状态（ADR 0024 第五轮）。
总览与安全问题的 Application 字段可多选：先勾选草稿，点「应用」后生效；「取消」、Esc 或点击弹层外丢弃草稿；报告为单选。从总览钻取到安全问题时，
带入总览所应用的全部 Application（ADR 0033）。

### 6.1 Overview（`/`）— spec 0010 / 0014

**角色**：持有 `view_overview` 的人（默认三个角色）。全部模块按数据范围计算：数据范围为全部应用的人首期看到 3 个应用，只负责 2 个应用的人只看到这 2 个。

**目的**：在选定周期内查看组合风险、整改变化、重点 Application、热点问题和需要调查的运行异常；整改动作在安全问题页（ADR 0033）。

自上而下：页面筛选 → 核心指标 → 应用风险趋势 | 应用列表 → AI 风险总结 | 热点问题 | 运行异常。

| 模块 | 内容 | 交互 |
|---|---|---|
| 页面筛选 | 时间、Application（多选 + 应用）、负责人、严重程度、Finding State | 所应用的范围作用于本页全部模块；钻取时作为目标页的初始条件，不与其他页面同步 |
| 核心指标 | Critical、High、Medium 三格在前并按严重度突出；其后依次为 Low、当前 To do、Overdue、本期 Done、整改率、人均整改耗时，不突出（ADR 0024 D10）；1.12 不增加「即将到期」 | 支持本月、14 天、本周和自选时间；每项显示环比，点击进入安全问题 |
| 整改率 | `本期 Done ÷（期初 To do + 本期首次出现 + 本期再次出现）`，同时显示已整改数 / 应整改数 | 分母为 0 显示 `—`；支持总体、Application 和负责人视角 |
| 人均整改耗时 | 单个 Finding 的整改耗时为本轮首次发现到有效扫描确认 Done 的天数；每位负责人的整改耗时 = 其负责 Application 本期 Done Finding 的整改耗时之和（双负责人各计一次）；人均整改耗时 = 各负责人整改耗时之和 ÷ 本期有 Done Finding 的负责人人数；未 Done 显示 Age，不以 0 计入 | 只对本期 Done 汇总，例外关闭不计；没有 Done 显示 `—`；环比不标好坏（ADR 0024） |
| 应用风险趋势 | 按周或月展示新增、Done、To do 和 Overdue 变化，可切换严重程度 | 图表钻取到对应 Finding 集合 |
| 应用列表 | 序号、应用（负责人）、待整改、已完成、整改率、人均整改耗时（口径同上，范围为单个 Application）、严重 / 高危 / 中危；搜索应用或负责人，快捷筛选全部 / 有严重 / 有逾期 / 未接入；不显示 CI / CD / UAT 状态（ADR 0034） | 排序：重要程度（默认，关键 → 高 → 中，同级按风险分；未接入置底；1.15，ADR 0035 D3）/ 风险优先 / 待整改最多 / 整改率最低 / 名称；应用名悬停显示重要程度。点击严重度数字 → 安全问题，筛选「该应用 + 该严重度 + To do」并展开该应用分组；点击待整改 / 已完成数字同样跳转（筛选对应 Finding State）；点击应用名 → 安全问题，只按该应用筛选（ADR 0033）；不提供「新增应用」（入口在扫描运行与管理后台，ADR 0034） |
| 热点问题 | 按 Rule、CVE、组件或问题类型汇总重复 Finding，显示受影响 Application 数量和近几期变化；承担原 Applications「集中整改机会」 | 钻取对应 Finding 集合 |
| AI 风险总结 | 基于当前筛选生成本期变化、需关注 Application、集中问题和下一步建议 | 每条结论引用对应 Finding 或 Run；AI 不写业务字段 |
| 运行异常提示 | 最近扫描失败、长时间未运行（手动来源不适用）、SARIF / JSON 解析失败或结果不完整的 Application | 直接进入相关 Run 详情 |

Overview **不显示** Run health 表，也不显示 CI、CD、UAT 三条 Pipeline 的最近运行时间、状态、结果数量或失败原因。
这些运行明细属于安全问题 › 扫描运行。

### 6.2 Findings（`/findings`）— spec 0010；运行监测细节见 spec 0004

**角色**：持有 `view_findings` 或 `view_scan_runs` 的人（默认三个角色），按数据范围显示；页内操作按 §2.2 的功能权限。

| 模块 | 内容与规则 |
|---|---|
| 问题列表 | 按 Application 分组，组头为名称、负责人（持有 `maintain_owners` 的人可改）、「SLA 已调整」、运行异常标签、各严重度数量与 To do / Done 计数环；组内为「待整改 \| 已完成」两列紧凑卡片与单行 AI 一句话，规则见 §6.5（ADR 0033） |
| 页面筛选 | 时间、Application（多选 + 应用）、负责人、严重程度、Finding State（默认 To do 和 Done；选其一时只显示对应一列），只作用于本页；时间按所选期间内曾处于 To do 过滤。与 SLA 状态同在页面顶部筛选卡的第一行（ADR 0024 第五轮） |
| 集中问题与隐患 | 集中问题按 Rule / CVE 以卡片展示：中文名、Rule / CVE、Application 数、To do 数、Overdue 数和涉及的 Application，点击即筛选列表；修复方式与全部涉及 Application 在悬停 / 键盘聚焦的提示中（ADR 0024 D6 第五轮）；隐患列出未接入、超期未运行与结果未计入的范围（ADR 0024 D6） |
| 筛选与排序 | 筛选卡第二行为搜索、快捷视图（全部、严重和高危：两列；已逾期、即将到期：只显示待整改；最近完成：只显示已完成）、清除筛选、更多筛选（扫描类型、Workflow、发现时间）、批量调整 SLA 与批量调整 Priority；问题列表标题行显示结果计数、分组排序（风险 / 待整改数 / 逾期数 / 名称）、卡片排序（紧急程度 / 到期日 / 发现时间 / 严重度 / Priority，作用于待整改列）、全部展开 / 收起和当前结果导出（ADR 0024 第五轮、ADR 0033 / 0034） |
| 应用 SLA 设置 | 持有 `set_application_sla` 的人（默认平台管理员、管理员）只从筛选卡的「批量调整 SLA」调整一个或多个 Application 的各严重度到期天数与逾期起算日（只改一个即只勾选一个）；原因必填，按 Application 写审计；Application 分组头不再有设置按钮，只在偏离公司默认时显示只读「SLA 已调整」，所有角色可见；其他人只读。待 ADR 0024 D13 批准后替代 §10.3 的相关条款（入口按第五轮评审） |
| 应用 Priority 设置 | 持有 `set_priority` 的人（默认平台管理员、管理员）在筛选卡「批量调整 Priority」（「批量调整 SLA」旁）为一个或多个 Application 设置 Critical / High / Medium / Low 对应的 P0–P3（默认 P0 / P1 / P2 / P3，Info 不设），作用于这些 Application 当前待整改与以后出现的问题；不填原因，每个 Application 写一条审计（前后值）。Priority 显示在待整改卡片上、可用于卡片排序；不改变到期日，也不进入任何统计、KPI 或提醒；单个问题不能单独修改（ADR 0034 D3） |
| 人工处理 | 没有人工填写的工作字段（1.15 删除预计完成时间、工作说明和处理中，ADR 0035 D1）；To do / Done 只由有效扫描决定，不能人工标记 Done |
| 整改包 | 组头「下载整改包（n）」下载该应用全部待整改问题（n = 该应用待整改数，不受筛选影响，不需勾选）；卡片没有勾选框与整改包按钮，没有选择条与批量更新；规则见 §6.5（ADR 0033，取代「安全问题不提供整改包」；ADR 0034 D4；ADR 0035 D5） |
| Scan Runs 总览 | 每个 Application 最近一次 CI、CD、UAT Workflow 的运行时间、状态、结果数量和失败原因；手动上传按手动检测序列显示，标「手动上传」与 `M-` 编号；可按 Workflow 或 Application 查看历史 |
| 新增与删除应用 | 持有 `maintain_application` 的人（默认平台管理员、管理员）在扫描运行列表标题行「新增应用」（仓库与 Workflow 可空；数据范围为指定应用的管理员新增的应用自动加入其清单），在应用行「⋯」中「删除应用」：不是物理删除，应用从所有页面、筛选、统计与提醒中移除并停止采集，问题、运行、上传原件与审计保留；确认框显示受影响的问题数，不填原因，写审计；平台管理员可在管理后台 › 应用「已删除」中恢复（ADR 0034 D8） |
| 上传扫描结果 | 扫描运行视图页头「上传扫描结果」（`upload_scan_results`，应用负责人默认也有，限本人负责的应用；ADR 0033），应用分组头可直接上传并预填应用。先选应用（用途：没有 GitHub 流水线的数据接入，或已接入应用的扫描结果补充），再选 SARIF / JSON 文件、PDF / Word（`.docx`）报告或手工录入，填写测试类型、测试完成日期与选填的工具或厂商、版本或 commit、备注；三种方式都先成为待确认草稿，核对后「确认入库」，确认前列出「确认后将转为已完成的问题（n）」。持有 `void_manual_upload` 的人（默认三个角色，应用负责人限本人负责的应用）可在运行详情作废（原因必填）。规则见 §7.10（ADR 0032 / 0034） |
| Run 处理状态 | 按接收报告、格式解析、规则处理、结果写入四个阶段展示；失败时显示失败阶段、错误信息和受影响范围 |
| Run 详情与 Replay | 查看仓库、Workflow、Run ID、触发时间、Artifact、解析日志、数据数量和错误摘要；持有 `replay` 的人（默认平台管理员）可用已保存原件重新解析，并记录原因和结果 |
| 安全门禁审批 | 持有 `decide_security_gate` 的人（默认平台管理员）在安全问题内处理；审批决定与前后值写审计 |

### 6.3 Run Detail（`/findings/runs/:id`）— spec 0010

面包屑 Findings › Application › Run。旧地址 `/scan-runs/:id` 重定向到此。

页面显示 GitHub Repository、Workflow、Run ID、触发时间、分支与 commit、Artifact 信息、接收报告 / 格式解析 /
规则处理 / 结果写入四阶段状态、解析日志、原始与导入数据数量、DQ 状态和错误摘要。持有 `replay` 的人（默认平台管理员）可在不重新运行
GitHub Actions 的情况下 Replay 已保存原件；Replay 必须填写原因、保持幂等并写审计。页面不展示完整 GitHub Job 日志。

手动上传的运行详情（ADR 0032 / 0034）显示应用、测试类型、工具或厂商（选填）、测试完成日期、上传人与确认人、文件与 SHA-256、
草稿 / 已确认 / 已作废状态、四阶段（结果写入在确认后发生）、条目与结果计数和作废记录；提供「继续核对草稿」与「作废本次上传」。

### 6.4 Finding Detail（`/findings/:id`）— spec 0010

详情显示标题、Application、负责人、Finding State、Priority（只读，来自应用 Priority 设置）、Scanner Severity、首次和最近发现时间、到期日、剩余工作日、
Response time 或 Age、来源 Run、问题含义、风险说明、代码或配置证据、位置、Rule、CVE 链接和修复建议。Observation 与
来源 Run 可追溯，证据按纯文本和脱敏规则展示。

从安全问题或 Application Detail 进入，只能访问数据范围内的 Application；手动来源显示「手动上传 M-000123」、
测试类型 / 厂商与原报告页码。右栏为只读「整改状态」卡：「状态由扫描决定，不能手工标记完成」与 Priority（按应用设置）；本页没有可编辑字段
（1.15 删除预计完成时间、工作说明和处理中，ADR 0035 D1），任何角色都不能人工把 Finding 改为 Done。状态变化与安全门禁审批均记录操作人、时间与前后值。本页不提供整改包入口。

### 6.5 问题列表两列与整改包（安全问题）— spec 0010 / 0014

Applications 页按 ADR 0030 删除（`/applications` 重定向到 `/findings`）；整改看板按 ADR 0033 并入安全问题的问题列表，不在总览；原应用表、集中整改机会与 10 格指标带删除。

| 模块 | 内容与规则 |
|---|---|
| 两列 | 每个应用分组内为「待整改 \| 已完成」两列。待整改为紧凑卡片：严重度、Priority（P0–P3）、CVE / 规则、SLA 标签、到期日（未逾期时显示剩余工作日）；问题名；说明（最多 2 行）；位置；「修复建议」展开；编号 · 扫描器 · 来源运行、详情（卡片没有勾选框与整改包按钮，ADR 0035 D5）。按紧急程度（已逾期 → 即将到期 → 严重度 → 到期日，可用卡片排序改变）并以严重度小标题分段。已完成为页面筛选时间段内完成的问题，最近在前，卡片显示由哪次运行确认与完成日期。两列各默认显示 5 张，末尾「展开其余 n 条」。两列上方为单行 AI 一句话，默认收起。所应用 ≤ 3 个时分组全部展开，否则只展开第一个；未接入的应用置底、没有两列，有上传权限的人可在组头直接上传。Due soon、Overdue 仅作为标签（ADR 0033；「处理中」信号 1.15 删除） |
| Finding 操作 | 打开完整详情（只读）；组头「下载整改包（n）」为该应用全部待整改问题生成并下载整改包（`download_remediation_package`），有待整改问题即可用，没有待整改问题或没有该功能时不显示；不得拖拽或手工改 To do / Done |
| 整改完成判定 | 负责人修改代码后无需在 SSCC 重复上传材料；系统用后续有效扫描反馈结果。问题仍出现时保持 To do，确认消失后进入 Done；数据缺失、扫描失败、解析异常或 DQ 异常不能作为完成依据 |

整改包入口在安全问题的问题列表组头与 Application Detail；问题详情、运行详情与待整改卡片不提供。一个 Application 一个整改包（1.15，ADR 0035 D5），
包含该 Application 当前全部待整改问题，不受页面筛选影响；生成时服务端重新取清单、校验数据范围，并记录下载人、生成时间、问题清单和文件校验值。整改包固定包括：

| 文件 | 内容 |
|---|---|
| `README.md` | Application、Repository、Workflow、Run、生成时间、问题数量和建议处理顺序 |
| `findings.json`、`findings.csv` | Finding ID、标题、严重程度、Priority、Rule / CVE、位置、首次及最近发现时间、SLA 和来源 Run |
| `report-evidence/` | 经过脱敏的 SARIF / JSON 原始片段（手动来源为确认后的结构化记录与原报告页码引用，ADR 0032）、相关日志摘要、Artifact 引用和校验信息 |
| `remediation-guide.md` | 逐项风险、修复建议、可能受影响范围、验收标准和建议执行的安全回归测试 |
| `AI_PROMPT.md` | 要求 AI 先核对 Finding 与位置、只修改必要代码、补充或更新测试、说明安全影响，并在上下文不足时请求最少量相关代码 |
| `manifest.json` | 包内文件、版本、来源 Run、生成参数和 SHA-256 校验值 |

整改包不包含完整代码仓库、Secret、访问令牌或未经脱敏的敏感信息，也不会自动把内容发送给外部 AI。用户应在公司批准的
AI 环境中使用，并人工复核 AI 生成的修改、测试结果和安全影响。系统保持 GitHub 只读，不写代码、不创建 PR、不 Push，
也不自动标记问题已修复。

### 6.6 Application Detail（`/applications/:id`）— spec 0010 / 0014

不在导航中，从安全问题组头或总览应用列表的应用名进入，面包屑「安全问题 › {应用}」（无安全问题页权限时为「总览 › {应用}」）。展示与问题列表相同、始终展开的两列、4 个指标、应用信息（基本信息、重要程度、
Owners、Repository、CI / CD / UAT Workflow 或「仅手动来源」、最近扫描）与历史 Run（含手动上传）、两列标题行的「下载整改包（n）」和后续扫描给出的整改完成反馈；
原「集中整改机会」卡删除。持有 `maintain_owners` 的人可修改负责人，持有 `maintain_application` 的人可维护名称、重要程度、通知对象和扫描周期（这两项都不能授予应用负责人）；
其他人只读配置摘要。所有配置写入使用乐观锁并记录前后值。首期接入 Datafabric2、Intelligence Hub、Gold Bar management system。

### 6.7 Reports（报告，`/reports`）— spec 0010

**角色**：持有 `view_reports` 的人（默认三个角色）；选项、数字与导出按其数据范围（ADR 0031 D10）。

1.15 起页面名为「报告」，删除审计页签（审计事件、审计活动与审计筛选）与 `view_audit`（ADR 0035 D4，取代 ADR 0027）。审计照常写入、只追加，界面不提供查看，需要核查时由平台管理员在服务端调取。

- 页面用 12 列网格、每行 8 : 4 分栏，卡片边缘对齐（ADR 0024 D10 第五轮）。
- 报告视图顶部为页面筛选（时间、Application、负责人、严重程度、Finding State），CSV / PDF 在页头，按本页筛选导出；导出写审计，记录导出人、时间、筛选条件、角色范围和数据口径。
- 报告视图只有一行：周期对比（本期 / 上期按严重度的 To do 构成；To do、Overdue、本期新增、本期 Done 的变化）与整改效率（整改率与人均整改耗时的本期 / 上期），
  不显示指标带（ADR 0024 D10，布局按第五、六轮）；导出的周期报告包含当前 To do、Critical / High / Medium / Low、Overdue、本期 Done、整改率、人均整改耗时、Application 重要程度、主要变化和待跟进事项。
- 报告快照库移出范围（ADR 0024 D10 第六轮，取代「每次生成报告时保存数据快照和统计口径，可按日期重新下载和比较」与第五轮的已保存快照、快照对比和「导出」快照）：
  不保存、不按日期重新下载报告快照；周期之间的比较由周期对比的本期 / 上期给出；导出不生成快照，提示「导出内容与当前筛选一致，已写入审计」。
- 服务端审计（不在界面显示）覆盖登录、角色与数据范围变更、角色功能变更、应用 Priority 设置、整改包下载、负责人与重要程度调整、报告导出、提醒发送、安全门禁审批、Run Replay，以及手动上传的上传、草稿修改、确认、放弃、作废与应用的新增、删除、恢复（历史的「角色切换」「工作说明」事件保留）。
- 数据范围（ADR 0031 D10）：报告的 Application / 负责人选项、数字与导出只来自 `view_reports` 的数据范围；范围外 `application_id` 返回 404。

### 6.8 System 页（已删除，ADR 0013）

System / Data Sync 页及其手动管理端点（sync-status、sync、jobs、retry、backup、audit-chain、holidays）已删除。
Worker 的自动 reconcile、一致性检查、每日备份、审计链校验、健康检查 API 和对应 CLI 全部保留（见 §7.2、附录 B），
但不形成第五个业务页面，也不在 Overview 增加 Run health 或 Pipeline 状态模块。

---

## 7. 数据 Pipeline

### 7.1 总体流程

| 顺序 | 边界 | 输入 → 输出 | 失败时 |
|---:|---|---|---|
| 1 | GitHub（只读） | 已登记 workflow → Run、Jobs、Artifact 列表 | 重试；连续失败通知；不创建或修改 GitHub 对象 |
| 2 | Reconcile / Queue | 新 Run 或状态变化 → `INGEST_RUN` 任务 | 指数退避，超过上限进入 dead-letter |
| 3 | Artifact archive | Artifact zip → SHA-256 内容寻址的 Blob / 本地文件 | 过期或缺失标 DQ 异常，不显示为 0 |
| 4 | Parser / DQ | 原始 SARIF / JSON → 版本化解析结果与 DQ 状态 | 整个 Run 隔离，不写正式 Observation / KPI |
| 5 | Finding engine | 合格 Observation → 三元组 Fingerprint Finding；更新所属 Scan Series 完整快照并聚合全部 active bindings 判定 To do / Done | DQ、身份或 Series 范围条件不足时不执行状态判定，保留原状态并记录 blocker |
| 6 | SQL / API / UI | 业务事实与追加式事件 → 页面、报表、通知与审计 | 服务端按 Application Scope 授权；写入冲突返回 409 |

人工上传（ADR 0032 / 0034）从第 3 步进入同一条路径：原件落盘 → Parser / DQ（SARIF / JSON、PDF / Word 与手工录入都先成为待确认草稿）→ 确认入库后进入 Finding engine，见 §7.10。

Worker 另行执行 SLA / Stale sweep、通知分发、每日一致性检查和审计链校验。状态流转只在 §10.1 用一张图表达。

### 7.2 调度

Worker（`python -m sscc.worker run`）是常驻进程，每 2 秒检查一次到期任务。启动时会立即执行一次 reconcile；若当天 02:00 HKT 之后尚未做一致性检查，也会立即执行。

| 任务 | 频率 | 内容 | 状态 |
|---|---|---|---|
| Reconcile | 每 15 分钟（`SSCC_RECONCILE_INTERVAL_MINUTES`） | 对每条已登记 workflow 列出最近 48 小时（`SSCC_RECONCILE_LOOKBACK_HOURS`）的 Run，发现新 Run / 未完成 / 重试次数增加 / 之前出错的 Run 即入队 | 已实现 |
| 一致性检查 | 每日 02:00 HKT 后一次 | 回看 7 天 reconcile；对最近 7 天 DQ 通过的 Run 重新计数 Observation，不一致则标 DQ Failed；校验审计哈希链 | 已实现 |
| SLA sweep | 每小时 | 计算临近到期 / 逾期，触发提醒与升级；必需 workflow 超期未见新 Run 标 Stale | 已实现 |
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

CI / CD 的规范边界见 [扫描分层、指纹与状态判定标准](scan-classification-and-fingerprint.md)：CD 发布证据
应引用 exact Source SHA 的 Basic source Artifact，再加本次 Deep Observations；copy 不重复解析。仅 scanner 名称
相同不足以证明复测覆盖可比，自动完成必须匹配 Scan Profile / Coverage Manifest（ADR 0018，spec 0006）。

### 7.6 Parser 与数据质量

| Parser | 输入 | 状态 |
|---|---|---|
| SARIF | Semgrep、Trivy、Gitleaks | 已实现 |
| Trivy JSON / Gitleaks JSON | 对应 JSON 输出 | 已实现 |
| ZAP JSON | ZAP baseline `-J`，与 marker 计数交叉核对 | 已实现 |
| Claude Code review | `claude-pentest-review.json` | 已实现 |
| Codex Security | `security-scan` skill 输出（其他应用用） | 已实现 |
| 手工录入 | 上传对话框表单条目 → 待确认草稿（ADR 0032） | 待实现（Spec 0016） |
| PDF / Word 报告模板解析器 | 已知厂商 PDF / Word（`.docx`，不支持 `.doc`）模板 → 待确认草稿，版本化、可重放 | 待实现（Spec 0016，首个模板待 §14.2 D9） |
| PDF / Word AI 抽取 | 公司批准的 AI 服务，默认关闭，抽取结果只进草稿 | 待决（§14.2 D8） |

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

Fingerprint 的精确字段、标准化、哈希公式、Parser 回退和示例见 [Fingerprint 生成规则](fingerprint-generation-rules.md)。

- **单一位置级指纹**：

  | 类型 | Rule | Finding | Location |
  |---|---|---|---|
  | SAST | CWE / stable Rule ID | 稳定内容摘要或 snippet hash | repo-relative 文件 + symbol |
  | Secret | Secret class / Rule ID | **带密钥的不可逆 HMAC** | repo-relative 文件 + symbol |
  | Dependency | CVE / GHSA / advisory | ecosystem + package | manifest / lockfile |
  | DAST | CWE / stable alert Rule | alert 语义签名 | 标准化 endpoint + method + parameter |
  | AI Review | CWE / category | stable ID 或 root-cause / title hash | 文件 + component / symbol |

- 精确公式为 `sha256(["v1", canonical_rule, canonical_finding, canonical_location])`；Source、scanner、Pipeline、
  Workflow、Run、Artifact、Source SHA、时间、Severity 和行列号均不进入；资产隔离由 `(asset_scope_key, fingerprint)` 完成；
- 不建立父级漏洞标识；不同规范化 Location 生成不同 Finding。完全相同三元组跨 Pipeline / scanner 只增加 Observation；
- 本次在首个真实生产导入前直接替换旧 v1 并重建合成数据，不生成旧 mapping，也不允许旧新算法混用；
- PR candidate Observation 标 Preliminary；main integration 与有 exact Source SHA / Release Manifest 的 release / post-release source scan 可进入正式 Backlog；branch 名本身不是充分条件；
- DAST Finding 绑定环境，UAT 与 Production 不合并；
- Done Finding 再次出现 → 自动回到 To do 并开始新的 Response cycle，历史 cycle 保留；
- In-source suppression（如 `nosemgrep`）仍按原始扫描事实导入，不产生 v2 之外的例外状态或审批功能；
- Observation 事实不可改写；Parser 升级重放或归属纠错只追加 `observation_corrections`。
- 状态按 Scan Series 的完整 Fingerprint 快照聚合：任一 active binding 的最新有效快照出现即 To do；所有 active、
  曾发现该 Fingerprint 的 Series 都有晚于各自最后出现的有效缺失快照才 Done；不判断哪次修改、PR、commit、Work Item、合并或部署解决了问题。
- SAST、Secret、Dependency、DAST 与 AI Review 使用相同规则；没有连续两次、人工确认、Release Manifest、Source SHA、Profile 或 Coverage 前置条件。
- 只有完整导入且 `dq_status=passed / passed_with_warnings` 的 source snapshot 可以更新 Series presence。DQ 异常、
  copy / reference、Not Applicable、Skipped、Missing Artifact、范围未知或身份歧义均不改变状态，也不结束 Response cycle。
- Series 只能由 Registry 明确 retired / replaced 后解除阻塞，不能因长期无 Run 自动忽略；
- Run 按 `completed_at + run identity` 排序。迟到事实改变历史投影时追加 `projection_corrected`，旧事件不删除；
- Response time = 本轮首次聚合 present 到所有 active bindings 首次 all-clear；Done 后再次出现时开始新一轮。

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

### 7.10 手动上传（ADR 0032 / 0034，spec 0016）

| # | 步骤 | 关键规则 |
|---:|---|---|
| 1 | 选应用 | 只列出 `upload_scan_results` 数据范围内的应用；用途为数据接入（无 GitHub 流水线）或扫描结果补充 |
| 2 | 上传 | SARIF 2.1.0 与已支持 JSON 走现有 Parser 与 DQ；PDF / Word（`.docx`，不支持 `.doc`）：已知模板用版本化解析器，其余经公司批准的 AI 服务抽取（§14.2 D8，获批前不启用，未识别时转手工录入）；手工录入逐条填写。单文件 ≤ 50 MB；原件 SHA-256 内容寻址只写一次；PDF / Word 在无网络、无脚本执行的进程中解析 |
| 3 | 上传信息 | 必填：应用、测试类型、测试完成日期；选填：工具或厂商、版本或 commit、备注。没有测试范围与复测类型 |
| 4 | 待确认草稿 | 三种方式都先成为草稿；上传人逐条核对、修改、排除或新增；草稿不进入任何统计、看板或提醒；可放弃（写审计） |
| 5 | 确认入库 | 确认前列出「确认后将转为已完成的问题（n）」；条目为 0 时只有在该序列有待整改问题时才能确认（即「本次未发现问题」）。生成手动 Scan Run（`M-000123`）与手动检测序列快照（键：应用 + 测试类型，工具或厂商不参与）；首次出现、SLA 起算与整改耗时以确认时间计，测试完成日期作为事实保留 |
| 6 | 状态 | 出现即 To do；同一序列下一次确认入库的上传中没有再出现的问题获得有效 absent；序列内按测试完成日期 + 上传编号排序；仍按 §10.1 聚合全部 active bindings，手动序列与 GitHub 序列互不关闭对方发现的问题 |
| 7 | 作废 | `void_manual_upload`（应用负责人默认可作废本人负责应用上的任何一次上传），原因必填；追加记录排除该次 Observation 与快照并重新投影；只由它发现的问题撤下并标「来源已作废」；不删除原件、草稿与审计 |
| 8 | 新增应用 | `maintain_application` 在扫描运行列表标题行或管理后台 › 应用登记应用（仓库与 Workflow 可空）；首次确认入库后为「已接入（手动）」，手动序列不产生「长时间未运行」 |

Fingerprint：Rule 按 CVE → CWE → 厂商问题编号 → 规范化标题取第一个；Location 为规范化 endpoint + method + parameter 或仓库相对文件 + symbol
（行号只作证据）；Asset Scope 按每条位置判断：文件路径 → 该应用登记的仓库（无法唯一确定时不与 GitHub 问题合并），URL → 按域名匹配的已登记环境（匹配不上为「应用 + 域名」），
没有位置 → 应用（ADR 0034 D10）；Asset Scope 与三元组完全一致才与 GitHub 结果合并。
详见 [Fingerprint 生成规则](fingerprint-generation-rules.md)、[输入契约](input-contract.md)。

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
| 注册配置 | `applications`、`repositories`、`environments`、`workflows` | CLI `sscc-seed --registry`；API（新增、编辑、删除与恢复 Application，应用 Priority 设置；仅手动来源应用可无仓库，ADR 0032） | 可更新；`applications` 带乐观锁；退役与删除都不物理删除（`removed_at` / `removed_by`，删除后所有列表、统计、提醒与采集排除）；`priority_policy` 为应用 Priority 设置（JSON，空为默认，ADR 0034） |
| | `application_owners` | API（`PUT /api/applications/{id}/owners` 与管理后台 `PUT /api/gateway/users/{oid}/access` 的 `owned_application_ids`，持有 `maintain_owners` 的人）；CLI（Registry、迁移、种子） | 每个 Application 1–2 人，整组替换；每个 Application 完整前后列表写审计 `application.owners_changed`，同时刷新 Application `row_version` |
| 采集 | `scan_runs`、`artifacts`、`artifact_parses`、`webhook_deliveries` | Worker；API（手动上传确认时写 `source=manual_upload` 的 Run） | 按唯一键 upsert（repo+run、run+artifact、artifact+file+parser version），可重复执行 |
| | `manual_uploads`、`manual_upload_files`、`manual_draft_items` | API（上传、编辑草稿、确认、放弃） | 草稿可改直到确认；确认后只读；原件 SHA-256 内容寻址只写一次（Spec 0016） |
| | `manual_upload_voids` | API | **只追加**；作废通过它与 `observation_corrections` 排除 Observation（Spec 0016） |
| 识别 | `observations` | Worker | 只插入；事实字段不可改，只有 `finding_id` 可随 Merge / Split 变化 |
| | `observation_corrections` | Worker / API | **只追加** |
| | `findings`、`finding_links` | Worker（新建、Last seen、To do / Done / Reappeared）；1.15 起没有 API 写入（工作字段删除，ADR 0035 D1） | 可更新，带乐观锁；不硬删除；任何 API 都不能手工写 To do / Done；Priority 由应用 `priority_policy` 推导、只读（ADR 0034） |
| 状态投影 | `scan_series`、`scan_snapshots` | Registry / Worker | Series 只能显式 retired / replaced；Snapshot 按 source Run 幂等并以完成时间排序 |
| | `finding_scan_bindings` | Worker | 只为曾在该 Series 出现的 Fingerprint 建立；保存最新 present / absent 与 watermark |
| | `finding_response_cycles` | Worker | projection revision 只追加；乱序纠错标记旧 revision superseded，不删除 |
| 整改流程 | `evidence` | API | 保存 Finding 详情与整改包引用；不驱动 To do / Done |
| 历史兼容 | `exception_requests`、`exception_decisions` | 无 v2 产品写入 | 仅保留旧数据与审计回放，不形成 v2 页面、API 能力或通知 |
| | `assignments` | 无（迁移 CLI 写一次 `ended_at`） | **只读保留**的分派历史（ADR 0014） |
| | `status_history`、`priority_changes` | API / Worker（`priority_changes` 不再写入，只读保留历史，ADR 0034） | **只追加** |
| 审计 | `audit_events` | API / Worker / CLI | **只追加**，哈希链（`prev_hash` → `hash`） |
| 通知 | `notifications` | Worker / API | 按 `dedupe_key` 唯一；记录发送状态 |
| 身份 | `people` | API（登录时缓存、管理后台添加 / 编辑 / 停用）；CLI（Registry owners、`sscc-auth set-password`） | Owner 选择与通知收件人的目录缓存；`disabled_at` 停用账号（ADR 0029）；不记录直属上级（ADR 0034） |
| | `local_credentials` | API（管理后台设置 / 重置、本人修改）；CLI（`sscc-auth set-password` / `purge-passwords`） | 仅 `password` 模式；只存 argon2id 哈希，不可读回明文（Spec 0013） |
| | `user_roles` | 管理后台 / CLI | 生效角色为 `dashboard_admin`、`admin`，每行带数据范围规则（`scope_rule`：`admin` 为 `all` / `selected`，`dashboard_admin` 固定 `all`；`application_ids`）；应用负责人由 `application_owners` 推导；`it_head` / `security_admin` 由 Spec 0015 迁移为 `admin`；旧 `auditor`、`assignee`、`app_owner` 仅迁移兼容 |
| | `role_permission_sets` | 管理后台 | 管理员、应用负责人的功能列表；平台管理员固定全部、不存；保存即生效，写审计 `access.role_permissions_changed`（Spec 0015） |
| 平台 | `holidays` | Registry 加载（香港公众假期） | 现有公司假期保留；产品内无维护入口（ADR 0013，见 §13 G14） |
| | `jobs`、`sync_state` | Worker | 队列和同步状态 |
| 历史兼容 | `saved_views` | 无 v2 产品写入；迁移 CLI 可修正旧记录 | 最新确认需求未包含 Saved View，不形成 v2 页面或 API 能力 |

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
- **只追加约束在 SQLite 上尚未落到数据库层**（待实现）：Azure SQL 已有触发器，SQLite 没有。需为 `audit_events`、`status_history`、`priority_changes`、`observation_corrections` 及保留的历史兼容表增加 `BEFORE UPDATE / DELETE … RAISE(ABORT)` 触发器，并为 `observations` 的事实字段增加不可改触发器。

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
| GitHub App | 生产 | Metadata: Read、Actions: Read；全部只读 | Actions client 已实现；**App 尚未安装**，`installation_id` 未知 |
| Fine-grained PAT | 本地模式 | 资源归属 `csop-ai`，仅 `datafabric2` 仓库；Actions: Read、Metadata: Read；有效期 ≤ 90 天 | **待实现**：新增 `SSCC_GITHUB_TOKEN`，设置后不再需要 `installation_id`；组织可能需要审批 PAT |

凭据只放 `.env`（已 gitignore）或系统凭据管理器，不写进数据库和日志。PAT 到期前 14 天由 Worker 写日志并发通知（System 页已删除，ADR 0013；待随 PAT 实现）。

### 9.3 其他

- Webhook：本地无公网入口，关闭；完全依赖轮询，最长延迟 15 分钟。
- 用量估算：3 条 workflow × 每 15 分钟 1 次列表 ≈ 12 次 / 小时，每个新 Run 约 4 次 + Artifact 下载，远低于 5000 次 / 小时的限额。

---

## 10. 业务规则

### 10.1 Finding 两态生命周期（spec 0009，ADR 0021）

```mermaid
flowchart TD
    A[Run / replay 导入] --> B{Source snapshot 完整、<br/>DQ 合格、Series 范围明确?}
    B -- 否 --> C[隔离或记录 blocker<br/>不改变 Finding 状态]
    B -- 是 --> D[规范化 Rule + Finding + Location<br/>每个位置生成一个 Fingerprint]
    D --> E{身份完整且无歧义?}
    E -- 否 --> C
    E -- 是 --> F[按完成时间更新对应 Scan Series 快照]
    F --> G{任一 active binding 的<br/>最新有效快照仍出现?}
    G -- 是 --> H[To do<br/>开始或继续计时]
    G -- 否 --> I{所有 active、曾发现它的 Series<br/>都有更新且有效的缺失快照?}
    I -- 否 --> J[保持原状态<br/>显示等待 / DQ blocker]
    I -- 是 --> K[Done<br/>all-clear 时停止计时]
    K --> L{以后任一 active Series<br/>再次出现?}
    L -- 是 --> H
    L -- 否 --> K
```

- Finding 只有 To do / Done 两个当前状态；Priority 和安全门禁审批不是另一条状态轴（工作说明、处理中信号 1.15 删除）。
- Fingerprint 只由规范化 Rule、Finding 和 Location 生成；不同 Location 是不同 Finding，Source / Pipeline 不参与。
- “有效快照”必须是 source 报告完整、系统成功读入、身份无歧义且 DQ 合格；失败或没结果的 Run 不能证明消失。
- 单个 Pipeline 未出现不等于 Done；必须等待所有 active、曾发现该 Fingerprint 的 Series 完成各自的更新缺失快照。
- Series 长期无 Run 只形成 blocker；只有 Registry 明确 retired / replaced 才退出聚合。
- 乱序导入按 Run 完成时间重算；必要时追加 Projection Correction，不按导入先后翻转状态。
- PR、commit、工作说明、部署和修改意图不参与状态判断；它们只作上下文。
- 安全门禁审批不改变状态：扫描仍出现就是 To do，所有 active bindings 有有效缺失快照才是 Done。
- 每次状态变化与 Response cycle 都追加记录触发 Run / Series、旧值、新值、事件时间和算法 revision；旧历史不改写。
- Fingerprint 的详细生成规则见 [Fingerprint 生成规则](fingerprint-generation-rules.md)。

- 手动上传（ADR 0032 / 0034）归属手动检测序列（应用 + 测试类型），按同一规则聚合：同一序列下一次确认入库的上传中没有再出现的问题才产生 absent；手动序列不能关闭 GitHub 序列发现的问题，反之亦然；任何人都不能手工改 Done。

Application Owner 完成代码修改后无需在 SSCC 重复上传材料。安全问题的问题列表两列 / Application Detail 展示上述状态投影：后续有效扫描
仍出现该 Finding 时保持 To do；所有 active bindings 都以更新且有效的 absent 快照确认消失后进入 Done。数据缺失、扫描失败、
解析异常、DQ 异常或尚未更新的 Series 都不能作为整改完成依据。

### 10.2 安全门禁审批

安全门禁审批只在安全问题中提供给持有 `decide_security_gate` 的人（默认平台管理员）。每次决定必须包含原因并记录操作人、时间和前后值；审批结果不允许
直接把 Finding 改为 Done，也不改变 §10.1 的扫描事实判定。

### 10.3 SLA 与 Response time

| 严重度 | 从本轮出现到 Done 的时限 |
|---|---:|
| Critical | 1 个香港工作日 |
| High | 5 个香港工作日 |
| Medium | 15 个香港工作日 |
| Low | 30 个香港工作日 |
| Info | 按 Backlog 管理，无强制时限 |

到期日只由严重度与应用 SLA 设置决定；Priority 不改变到期日、SLA、KPI、统计与提醒（ADR 0034 D3）。
每轮时钟从聚合状态首次 present 开始，到所有 active Series Bindings 首次 all-clear 时结束；
`Response time = done_at - response_started_at`，其中 `done_at` 是最后一个必要 absent 快照的完成时间。
未 Done 只显示 Age，不计为 0。所有 Finding 类型同口径；严重度升高重新通知，降低不延长原 SLA。手动上传的问题以确认入库时间为首次出现与 SLA 起算点（ADR 0032 D9）。详见 [sla-policy.md](sla-policy.md)。

### 10.4 通知事件（ADR 0031 D11，ADR 0034 D5 修订）

Critical / High 新问题立即提醒负责人。Due soon 定义为到期前 3 个香港工作日，每日向负责人发送摘要。Overdue 当天提醒负责人；
逾期满 `SSCC_ESCALATION_STEP_BUSINESS_DAYS`（默认 3）个香港工作日仍未 Done 时，提醒数据范围覆盖该应用的管理员；
同一层级不重复发送；已删除的应用不发提醒。提醒通过 Teams 或邮件发送，并记录发送结果。打开提醒或页面不结束 Response time，只有有效扫描确认 Done 才停止计时。

---

## 11. 接口清单（v2 功能范围）

| 方法 / 路径 | 用途 |
|---|---|
| `GET /api/auth/config`、`POST /api/auth/login`、`POST /api/auth/logout` | 登录页配置、账号密码登录（HttpOnly Cookie 会话，失败计数与锁定）与退出（Spec 0012）；Spec 0013 起为 `password` 模式，初始密码在同一请求中设置新密码（`new_password`） |
| `POST /api/auth/password` | 本人修改密码（需当前密码；其他会话失效；Spec 0013） |
| `GET /api/config`、`GET /api/me` | 当前用户、角色分配与数据范围、每项功能的有效范围、可见页面与首页、是否可进管理后台（ADR 0031；不再有当前视角） |
| `GET /api/scope` | 页面筛选可选的 Application（含接入状态）与负责人 |
| `GET /api/people?q=` | 持有 `maintain_owners` 或 `manage_access` 的人在负责人编辑与管理后台中搜索用户 |
| `GET /api/overview`、`GET /api/overview/risk-series` | Overview 页面筛选（时间 / Application（可重复）/ 负责人 / 严重程度 / 状态）；核心指标与上期、整改率、人均整改耗时、Application List（含每个应用的整改率与人均整改耗时）、热点、AI 风险总结和 `run_anomalies`；应用风险趋势按周 / 月返回每个已接入 Application 的序列（未接入或 DQ 阻断的点为 `null`）；响应不得含 Run health 或 Pipeline 状态表 |
| `GET /api/scan-runs/groups` | Findings 的 Scan Runs 总览；按 Application 汇总 CI / UAT / CD 最近 Run、四阶段与异常 |
| `GET /api/scan-runs`、`GET /api/scan-runs/{id}`、`POST /api/scan-runs/{id}/replay` | Run 历史、详情（四阶段、DQ、失败阶段、影响范围、关联问题；手动上传含 `source`、`manual_number` 与上传信息）、重放（`replay`，理由必填，幂等键，写审计） |
| `POST /api/manual-uploads`、`GET /api/manual-uploads/{id}`、`POST …/items`、`PATCH …/items/{seq}`、`POST …/confirm`、`POST …/discard`、`GET …/files/{file_id}` | 手动上传（`upload_scan_results` × 应用）：上传并解析为草稿、核对条目、确认入库、放弃草稿、以附件下载原件；写审计（Spec 0016） |
| `POST /api/scan-runs/{id}/void` | 作废一次手动上传（`void_manual_upload`）；`row_version`、原因必填；写审计 `scan.manual_voided` |
| `POST /api/security-gates/{id}/decision` | 安全门禁审批（`decide_security_gate`）；理由必填，写审计，不改变 Finding State |
| `GET /api/findings`、`GET /api/findings/{id}` | Finding 列表、筛选、排序与详情（中文说明、证据、生命周期、Series 绑定、相关运行、手动来源）；按数据范围 |
| `GET /api/findings/groups`、`GET /api/findings/groups/{application_id}/lane/{todo\|done}`、`GET /api/findings/summary`、`GET /api/findings/export` | 按 Application 分组（`application_id` 可重复，未接入置底），每组返回待整改 / 已完成两列前 5 条与总数、AI 一句话与权限位，`card_sort` 排序，lane 端点分页取其余（ADR 0033）；集中问题与隐患摘要；CSV 导出（防公式注入，写审计） |
| ~~`PATCH /api/findings/{id}`~~ | 删除（405，ADR 0035 D1）：工作字段删除，Priority 由应用设置推导、只读（ADR 0034）；任何接口都不得写 To do / Done |
| `GET /api/applications`、`POST /api/applications`、`GET/PATCH /api/applications/{id}` | Application 列表（默认不含已删除）、新增（`maintain_application`；仓库与 Workflow 可空，ADR 0032；数据范围为指定应用的管理员新增后加入其清单，ADR 0034）与详情；持有 `maintain_application` 的人维护名称、重要程度、通知对象和扫描周期 |
| `POST /api/applications/{id}/remove`、`POST /api/applications/{id}/restore` | 删除应用（`maintain_application`；不物理删除，写 `removed_at` / `removed_by`，从所有列表、筛选、统计、提醒与采集中排除；不填原因；审计 `application.removed`）与恢复（`manage_access`，即平台管理员；审计 `application.restored`）；`row_version`（ADR 0034 D8） |
| `PUT /api/applications/priority-policy` | 应用 Priority 设置（需对每个所列 Application 持有 `set_priority`）：`{ applications: [{ id, row_version }], priorities: { critical, high, medium, low } }`，取值 P0–P3；不填原因；每个 Application 写一条 `application.priority_policy_changed`（前后值）；不改变到期日与任何统计（ADR 0034 D3） |
| `POST /api/applications/{id}/remediation-package`、`GET /api/applications/{id}/remediation-packages/{pid}/download` | 对该 Application 当前全部 To do Finding 生成一个整改包（ZIP + SHA-256 清单；不接受 `finding_ids`，不受页面筛选影响，ADR 0035 D5）；生成与下载重新校验 Scope 并写审计 |
| `GET /api/applications/sla-policy/preview`、`PUT /api/applications/sla-policy` | 应用 SLA 设置，只有批量接口（`set_application_sla`）：预览不写入；提交需 `row_version` 与原因，全部成功或全部失败，重算 To do 到期日，每个 Application 写 `application.sla_policy_changed`（ADR 0024 D13） |
| `PUT /api/applications/{id}/owners` | `{ row_version, owner_oids }` 指定 1–2 位 Owner（`maintain_owners`，平台管理员、管理员）；404 / 403 / 422 / 409；审计 `application.owners_changed`。重要程度走 `PATCH /api/applications/{id}`（`maintain_application`），审计 `application.importance_changed`（ADR 0035 D3） |
| `POST /api/applications/{id}/onboarding/complete`、`/onboarding/reopen` | 平台管理员置为已接入 / 退回未接入（ADR 0025），写审计；仅手动来源应用由首次确认入库自动置为「已接入（手动）」（ADR 0032） |
| `GET /api/reports`、`GET /api/reports/export` | 报告视图的周期对比与整改效率；CSV / PDF 导出写审计、不生成快照；按 `view_reports` 的数据范围过滤，范围外 `application_id` 返回 404（ADR 0031） |
| ~~`GET /api/audit-events`~~ | 下线（404，ADR 0035 D4）：界面不提供审计查看；审计照常写入 |
| `GET /api/gateway/users`、`POST /api/gateway/users`、`PUT /api/gateway/users/{oid}/access`、`PUT /api/gateway/users/{oid}/permissions` | 管理后台 › 人员（`manage_access`）：用户列表、添加用户、角色与数据范围（管理员 `scope_rule` 为 `all` / `selected`；应用负责人带 `owned_application_ids`，写入 `application_owners`，应用已有 2 位负责人返回 422 `owners_full`、应用将没有负责人返回 422 `owners_empty`，每个应用写一条 `application.owners_changed`）、个人调整（ADR 0033）；不填原因、保存即生效；`row_version`，写审计（Spec 0015，ADR 0034） |
| `GET /api/gateway/roles`、`PUT /api/gateway/roles/{role}/permissions` | 管理后台 › 角色与权限（`manage_access`）：三个角色的功能、锁定项与持有人数；修改管理员 / 应用负责人的功能，保存即生效，写审计 |
| `PUT /api/gateway/users/{oid}/password`、`PATCH /api/gateway/users/{oid}`、`PUT /api/gateway/users/{oid}/status` | 管理后台（平台管理员）：设置 / 重置初始密码（只显示一次）、修改邮箱与姓名、停用 / 启用；`row_version`，写审计，审计不含密码（Spec 0013） |
| `GET /api/system/health` | 平台健康检查（平台管理员）；不形成 Overview Run health 或 Pipeline 状态模块 |
| `POST /api/webhooks/github` | Webhook（本地关闭） |
| `GET /health/live`、`GET /health/ready` | 健康检查 |

已删除或按 spec 0008 / 0011 / 0014 / 0015 退役（返回 404）：`GET /api/applications/remediation-dashboard`、`…/remediation-board`、`…/remediation-lanes/{lane}`、`…/risk-summary`（并入 `findings/groups`）、`POST /api/me/active-role`、`POST /api/findings/{id}/assign`、`/transition`、`/retest`、`/priority`、`/work-note`、`/expected-completion`（由 `PATCH /api/findings/{id}` 取代）、bulk `assign` / `retest`、`POST /api/findings/bulk`（ADR 0034 D4）、`PUT /api/gateway/users/{oid}/manager`（ADR 0034 D5）、`GET /api/audit-events`（ADR 0035 D4；`PATCH /api/findings/{id}` 返回 405）、`/api/saved-views`、单个 Application 的 `PUT /api/applications/{id}/sla-policy`、`/api/admin/sync-status`、
`/api/admin/sync`、`/api/admin/jobs`、`/api/admin/jobs/{id}/retry`、`/api/admin/backup`、`/api/admin/audit-chain`、
`/api/admin/holidays`。审计链校验改用 CLI `verify-audit-chain`（Worker 每日自动执行）。

`ApplicationPortfolioItem` 至少包含：Application 名称与重要程度、Owners、最近扫描、CI / CD / UAT 摘要、To do、
Critical / High / Medium / Low、Due soon、Overdue、本期 Done、整改率、人均整改耗时和 `row_version`。DQ 异常位置显示状态，不显示伪 0。

---

## 12. 非功能需求

| 类别 | 要求 |
|---|---|
| 性能 | 列表和 Overview API p95 < 2 秒；筛选首屏 < 3 秒 |
| 时效 | Run 完成到 Finding 可见 ≤ 15 分钟 + 处理时间（Worker 在线时） |
| 安全 | Secret 只存脱敏值和带密钥 hash；日志不含 token；扫描器文本按纯文本渲染；CSV 注入转义；压缩炸弹 / 路径穿越防护 |
| 安全（密码登录） | `password` 模式（ADR 0029）：密码只存 argon2id 哈希，明文只在设置时显示一次，审计与日志从不含密码；12–128 位、不含账号名、非常见密码；5 次失败锁定 15 分钟；没有 MFA 为已接受风险，Production 启用前须安全负责人签字 |
| 安全（手动上传） | 单文件 ≤ 50 MB；ZIP 安全解压限制沿用 §7.3；PDF / Word 在无网络、无脚本执行的进程中解析；原件只以附件下载；报告文本按纯文本渲染；AI 抽取获批前关闭（ADR 0032 / 0034） |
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
| G3 | `SSCC_AUTH_MODE=none` 未限制在 dev / test | 误配到 UAT / Production 时任何人都是 Dashboard Admin | P0 |
| G4 | Worker 没有开机自启 / 崩溃重启（Windows 本机） | 停机超过 7 天永久丢失结果 | P1 |
| G5 | SQLite 缺少只追加触发器 | 审计和历史可被直接 SQL 篡改（事后可被哈希链发现） | P1 |
| G6 | ~~无备份命令和每日备份~~ 已实现（`worker backup` + 每日调度；产品内入口按 ADR 0013 删除） | — | 已关闭 |
| G7 | ~~无 System / Data Sync 页面~~ spec 0001 实现后，System 页已按 ADR 0013 删除；运维靠健康检查、Worker 日志和 CLI，业务运行异常在 Overview 提示 | — | 已关闭 |
| G8 | 数据库 URL 为相对路径 | 不同目录启动会读写不同的库 | P2 |
| G9 | 停机恢复后 reconcile 只回看 48 小时 | 依赖当日一致性检查才补齐 7 天 | P2 |
| G10 | `docker-compose.yml` 使用命名卷 `/data/sscc.db`，与 `backend/sscc-dev.db` 不是同一个库 | 两种启动方式数据不一致 | P2 |
| G11 | SQLite 忙等待超时未显式配置 | 并发写时可能 `database is locked` | P2 |
| G12 | Dashboard Admin 尚无 Application / Workflow 注册与配置页面，只能 CLI | 不满足 v2 Applications 配置要求 | P1 |
| G13 | 当前 Findings 已被改造成纯 Run Monitoring，缺少最新需求要求的 Finding 列表 | 主要问题管理入口缺失 | P0 |
| G14 | 公司假期无维护入口（`/api/admin/holidays` 已删除），只能保留现有数据与内置香港日历 | 新增公司假期需新的受控 CLI | P3 |
| G15 | dead-letter 任务无产品内可视化与重试（System 页已删除） | 只能通过 Worker 日志与 CLI 发现、处理 | P3 |
| G16 | 存量库升级需按顺序执行 `alembic upgrade 0003` → 迁移 CLI → 处理被标记的应用 → `alembic upgrade head`（附录 B） | 顺序错误时 `0004` 守卫拒绝执行 | P1（一次性） |
| G17 | ~~Applications 尚无整改包入口~~ 已实现（Spec 0010）；入口按 ADR 0033 移到安全问题的问题列表 | — | 已关闭 |
| G18 | 权限写死在代码中（`ROLE_CAPS` / `ROLE_PAGES`），没有三角色、功能调整与数据范围规则 | 不属于固定角色的人无法开通；需求方无法自行调整 | P0（Spec 0015） |
| G19 | 没有手动上传入口与非 GitHub 来源的数据模型 | GitHub 之外的检测结果与无流水线的应用无法管理 | P1（Spec 0016） |
| G20 | Applications 页仍存在，整改看板不在安全问题的问题列表 | 与 ADR 0030 / 0033 不符 | P1（Spec 0014） |
| G21 | 代码中 Priority 按 Finding 逐条修改（`business_priority`、`priority_changes`、`POST /api/findings/bulk`），没有应用 Priority 设置与删除应用 | 与 ADR 0034 不符；迁移时丢弃逐条 Priority 修改，迁移报告列出曾被修改过的 Finding | P1（Spec 0014–0016） |

---

## 14. 假设与待决策事项

### 14.1 需要验证的假设

| # | 假设 | 若不成立的影响 | 验证方式 |
|---|---|---|---|
| A1 | 已登记 workflow 会持续产出符合 Registry 契约的 SARIF / JSON Artifact | Run 无法稳定导入，KPI 不可信 | 用真实 Run 做输入契约与原始数/解析数对账 |
| A2 | Worker 能在 GitHub Artifact 7 天过期前运行并完成下载 | 原始证据永久丢失 | 确定常开运行位置，并做停机恢复演练 |
| A3 | 每个 active / official Application 都能确定 1–2 位有效 Owner | 责任和访问 Scope 无法落地 | 上线前完成 Owner 清单签署与权限测试 |
| A4 | 每个 workflow / job 能稳定映射到一个 Scan Series，并声明 Asset Scope、target 与 scanner coverage | 空结果可能错误关闭其他 Series 的 Finding，或永久形成 blocker | 用 spec 0009 多 Series 正反例验证；范围未知时不改变状态 |
| A5 | Run `completed_at + run identity` 足以确定 Series 内事件顺序 | 乱序导入可能误算状态和 Response cycle | 对跨 Series 交错、迟到、重放与 Projection Correction 做属性测试 |

### 14.2 待决策事项

| # | 问题 | 选项 | 建议 |
|---|---|---|---|
| D1 | 本地模式用哪种 GitHub 凭据？ | Fine-grained PAT / 尽快安装 GitHub App | 先用 PAT 打通本地同步，生产仍用 App |
| D2 | 现有 demo 库怎么处理？ | 改名为 `sscc-demo.db` 留作演示，重建干净的 `sscc-dev.db` 并导入真实 Registry / 保留 demo 并叠加真实数据 | 前者；后者会混淆数据，不可接受 |
| D4 | 本地模式是过渡还是长期？ | 过渡到 Azure / 长期本地 | 影响 G4–G7 的投入深度 |
| D5 | Worker 跑在哪台机器？ | 个人电脑 / 常开的服务器或 VM | 常开机器；个人电脑关机超过 7 天会丢数据 |
| D6 | 本地是否需要多人访问？ | 仅本机 / 局域网多人 | 多人访问必须开启 Entra 登录，不能用免登录模式 |
| D7 | 本地是否外发通知？ | 仅记录 / 开启 Teams webhook | 先仅记录 |
| D8 | PDF / Word 报告用哪家 AI 服务抽取？ | 沿用 CI 已使用的 Claude / 其他公司批准的服务 / 不用 AI | 先只做模板解析；获批并完成 threat-model 评估、安全负责人确认后启用（ADR 0032 D5、ADR 0034 D11） |
| D9 | 首批 PDF / Word 模板来自哪几家厂商？ | 需求方提供 1–2 份样例 | 拿到样例再实现首个模板（Spec 0016 工单 6） |
| D10 | 是否需要 Excel 模板批量导入？ | 做 / 不做 | 看实际来源后再定 |

### 14.3 已决事项

已决（spec 0002，2026-11-04）：

| # | 问题 | 决定 |
|---|---|---|
| R1 | 责任人模型 | Application Owners（1–2 人）取代 Finding 分派与 Assignee 角色（ADR 0014） |
| R2 | 导航与 System 页 | 四个业务页；Scan Runs 是 Findings 内的模块；System 页与手动管理端点删除（ADR 0022） |
| R3 | Critical / High / Medium 用哪个优先级 | KPI、统计与 SLA 按严重度；Priority（按应用设置的 P0–P3）不进入任何 KPI、统计或提醒；Run Result 用 Scanner Severity（1.14，ADR 0034 D3） |
| R4 | Overview 范围 | 只显示问题、整改、趋势、Application、热点、AI 总结与运行异常；不显示 Run health 表或 CI / CD / UAT Pipeline 状态；整改看板不在总览（R26） |
| R5 | 无法映射 Owner 的应用 | 标记 `owner_migration_required`，仅管理员处理；active / official 应用全部处理前不执行 Schema 清理 |
| R6 | 公司假期维护 | 现有数据与内置香港日历保留，不提供产品内维护入口（G14） |
| R7 | Reports & Audit | Dashboard Admin、IT Head、Security Admin；Application Owner 仅本人 Application（ADR 0027）；周期报告、导出和审计记录（报告快照库按 ADR 0024 第六轮移出范围）；1.12 起按 `view_reports` / `view_audit` 的功能与数据范围（R21）；1.15 起页面改为「报告」，删除审计页签与 `view_audit`（R31） |
| R8 | SSCC 与工程任务系统边界 | 不判断 PR / commit / Work Item 是否修复问题；Evidence 可展示但不驱动状态；GitHub 只读且不需要 PR 自动关联（ADR 0020） |
| R9 | 状态模型 | Finding 只有 To do / Done 两态；没有独立 Review / In progress / Verifying 状态轴（ADR 0020） |
| R10 | 自动 Done | 任一 active Series Binding 最新有效快照仍出现即 To do；所有 active、曾发现该 Fingerprint 的 Series 都有更新且有效的 absent 快照才 Done |
| R11 | 响应时间 | 只计算本轮首次聚合 present 到所有 active bindings 首次 all-clear；再次出现开始新 cycle |
| R12 | Overview 周期 | 本月、14 天、本周或自选时间；整改率与人均整改耗时按 §6.1，指标显示环比 |
| R13 | 通知 | Critical / High 新问题立即提醒；Due soon 每日摘要给 Owner；Overdue 当日提醒 Owner 和 Security Admin（1.12 由 R23 取代） |
| R14 | 角色与入口 | Dashboard Admin、IT Head、Security Admin、Application Owner 四角色；Auth Gateway 独立于四个业务页面（1.12 由 R21 取代） |
| R15 | Fingerprint 身份 | 单一位置级 `Rule + Finding + Location`；Source / Pipeline / Run / time 不参与；不同规范化 Location 是不同 Finding（ADR 0021） |
| R16 | Fingerprint 切换 | 首个真实生产导入前直接替换当前 v1、重建合成数据，不保留旧 mapping，不允许旧新算法混用 |
| R17 | 乱序 Run | 按事件时间重算；Observation / 原事件不改写，追加 `projection_corrected` 并 supersede 旧投影 |
| R18 | Findings 边界 | Findings 同时承载 Finding 管理和 Scan Runs；不再将页面改名或收敛为纯 Run Monitoring |
| R19 | Applications 边界 | 仅 Dashboard Admin 与 Application Owner；Owner 只看自己负责的 Application，三条 Pipeline 仅在此显示精简摘要（1.12 Applications 页删除，由 R22 取代） |
| R20 | 首期 Application | Datafabric2、Intelligence Hub、Gold Bar management system |
| R21 | 角色与权限 | 平台管理员、管理员、应用负责人三个角色；功能可在管理后台调整（只有 `manage_access` 不可下放，ADR 0034），管理员数据范围按人设置（全部 / 指定应用）；多角色按功能 × 应用合并；保存即生效、不填原因（ADR 0031） |
| R22 | 整改看板位置 | 总览「应用风险趋势 \| 应用列表」与「AI 风险总结 \| 热点问题 \| 运行异常」之间；Application 多选作用于整页；Applications 页删除，Application Detail 保留（ADR 0030；1.13 由 R26 取代） |
| R23 | 通知升级 | Overdue 当日提醒负责人；逾期满 3 个香港工作日仍未 Done 时提醒数据范围覆盖该应用的管理员；不设直属上级与汇报链（ADR 0034 D5，取代 ADR 0031 D11 的汇报链升级） |
| R24 | 手动上传 | 安全问题 › 扫描运行上传；先选应用；SARIF / JSON、PDF / Word、手工录入都经待确认草稿；确认入库；作废不删除；Done 由同一手动检测序列（应用 + 测试类型）的下一次确认入库决定（ADR 0032 / 0034） |
| R25 | 仅手动来源的应用 | 「新增应用」（扫描运行或管理后台 › 应用）登记，首次确认入库后为「已接入（手动）」，不报长时间未运行（ADR 0032 D10、ADR 0034 D8） |
| R26 | 整改看板位置（1.13） | 并入安全问题的问题列表：按应用分组、组头不变、「待整改 \| 已完成」两列紧凑卡片，整改包在列表中；安全问题 Application 多选；总览不放看板，应用列表数字与应用名钻取到安全问题（ADR 0033） |
| R27 | 按人开放功能（1.13） | 角色默认之上的个人调整，按人 × 角色保存，只在该分配范围内生效；应用负责人默认可上传扫描结果（ADR 0033） |
| R28 | 管理员与应用负责人分工（1.14） | 管理员决定 Priority 与期限、处理传错的上传、维护应用与负责人；应用负责人下载整改包、上传与作废本人应用的扫描结果（1.15 删除「记录进度」）；管理后台「人员」可勾选应用负责人及其应用（ADR 0034 D1–D2、D6；1.15 起 `maintain_owners` 不能下放给应用负责人，R31） |
| R29 | Priority（1.14） | 按「应用 × 严重级别」设置 P0–P3，只从筛选卡「批量调整 Priority」修改；只决定卡片 P 标签与排序，不改到期日、不进统计与提醒；单个问题只读；删除选择条与批量更新（ADR 0034 D3–D4） |
| R30 | 应用增删与手动上传简化（1.14） | 新增应用在扫描运行与管理后台 › 应用，总览不提供；删除应用不物理删除、平台管理员可恢复；上传删除测试范围与复测类型，工具或厂商选填，确认前列出将转为已完成的问题；支持 Word（`.docx`）；手动问题的 Asset Scope 按位置判断（ADR 0034 D8–D11） |
| R31 | 工作字段、管理后台、重要程度、审计页签与整改包（1.15） | 删除工作字段（预计完成时间、工作说明、处理中）与 `update_work_fields`；`maintain_application`、`maintain_owners` 不能授予应用负责人，管理后台只对平台管理员与管理员；管理后台 › 应用「负责人与重要程度」，重要程度决定总览应用列表默认排序；「报告与审计」改为「报告」，删除审计页签与 `view_audit`；整改包一个应用一个、含全部待整改问题，删除卡片勾选（ADR 0035） |

---

## 15. Release

| 阶段 | 范围 | 进入下一阶段的条件 |
|---|---|---|
| v2 功能对齐 | Spec 0010：Auth Gateway 四角色、四页权限包、Overview / Findings / Applications / Reports & Audit 最新范围、整改包 | §16.2–§16.4 通过；Overview 无 Run health / Pipeline 状态，Findings 与 Applications 边界符合 §6 |
| 状态与身份 | Spec 0009：Source-independent Fingerprint、多 Scan Series 两态生命周期与单一 Response time | §16.5 通过；三元组身份、Series 聚合、乱序、DQ 和一次性重建完成 UAT |
| 生产推广 | Azure SQL / Blob / Queue、Entra SSO、GitHub App、Teams / Email、受控运维 | Threat model、备份恢复、权限负测、两周 UAT 和上线审批通过 |
| v2.1 问题列表两列、三角色与个人调整、手动上传 | Spec 0014–0016：删除 Applications 页、可调整权限与数据范围、应用 Priority 设置、应用增删、手动上传与 PDF / Word 草稿 | §16.6 通过；PDF / Word AI 抽取待 §14.2 D8 |
| 后续 | 多 Application 自助接入、受控公司假期 CLI、dead-letter 可视化、Excel 批量导入（D10）等 | 另开 spec，不阻塞首版价值验证 |

首版明确不包含：执行扫描、写 GitHub、自动改代码、单一安全总分和完整 Job 日志。未在 §6 或 Spec 0010 列出的旧提案不进入 v2 功能范围。

---

## 16. 验收标准

### 16.1 本地数据同步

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

### 16.2 产品 MVP

沿用[实施计划](plan/implementation-plan.md) §20，按 1.4 口径调整：导航页面（1.12 起为总览、安全问题、报告与审计；1.15 起「报告」；ADR 0030 / 0035）与详情钻取可用；SLA、审批、证据、To do / Done 与再次出现可用；每个 active / official Application 有 1–2 位 Owner；
导出与审计一致；未授权用户无法读取或导出其他 Application 数据；两周 UAT 签署。

### 16.3 v2 页面与权限（spec 0010）

（1.12：第 1、2、6、8 条由 §16.6 取代；第 7 条中 Owner 的范围规则改按 ADR 0031 D10。）

1. SSO 识别四角色，多角色可切换视角；页面导航、API、下载和导出使用同一 Scope；越权不返回业务数据。
2. Dashboard Admin / IT Head / Security Admin 默认进入 Overview；Application Owner 默认进入 Applications。
3. 四个业务页面各有一条页面筛选，修改一页的筛选不改变其他页面；钻取只把来源页条件作为目标页初始值。Overview 具备 §6.1 九个模块，且 DOM、API 响应和导出均不含 Run health 表或 CI / CD / UAT 三条 Pipeline 状态。
4. Overview 的运行异常提示只显示失败、长期未运行、解析失败或结果不完整，并可进入授权范围内的 Run 详情。
5. Findings 保留 Finding 列表、筛选排序与允许的人工字段，并包含 Scan Runs 总览、四阶段处理状态、Run Detail 与 Replay；不显示整改包入口。
6. Applications 只对 Dashboard Admin 和 Owner 可见；Owner 只见自己 Application，列表可显示最近扫描和 CI / CD / UAT 摘要，并在本页或 Application Detail 使用整改包和查看整改完成反馈。
7. Reports & Audit 对 Dashboard Admin、IT Head、Security Admin 可见，并对 Application Owner 开放本人 Application 的报告与审计（ADR 0027）；报告视图不显示指标带，导出与报告视图筛选、审计 Scope 和页面一致；报告 / 审计两个视图按 8 : 4 网格对齐（ADR 0024 第五轮）；报告视图没有快照库，导出只写审计（ADR 0024 第六轮）。1.15 起页面为「报告」，没有审计视图（ADR 0035 D4）。
8. Dashboard Admin 可在独立 Auth Gateway 管理角色 / 页面组合，并在 Applications 管理 Application / Owner / Workflow 配置；所有变更写审计。

### 16.4 整改与报告功能（spec 0010）

（1.12 / 1.13：第 4 条的入口改为安全问题的问题列表 / Application Detail；第 7 条改为「总览 Application 筛选结果与各人数据范围一致」。）

1. 整改率严格按 `本期 Done ÷（期初 To do + 本期首次出现 + 本期再次出现）`，0 分母显示 `—`。
2. 人均整改耗时 = 各负责人本期 Done Finding 的整改耗时之和 ÷ 本期有 Done Finding 的负责人人数；单个 Finding 的整改耗时从本轮首次发现到有效扫描确认 Done，双负责人各计一次；未 Done 显示 Age，不以 0 计入；没有 Done 显示 `—`。
3. To do / Done 不可人工修改；问题上没有人工工作字段（1.15，ADR 0035 D1）；Priority 只按应用设置，问题上只读。
4. 整改包只从 Applications / Application Detail 生成，包含 §6.5 固定文件；权限在生成时重新校验，包内无 Secret、Token、完整代码仓库或未脱敏内容。
5. Owner 修改代码后无需上传完成材料；有效扫描仍出现时保持 To do，全部 active bindings 确认消失后才 Done，数据缺失、失败或解析异常不能误判完成。
6. Critical / High、Due soon、Overdue 通知符合 §10.4；所有时间显示 HKT。
7. 首期三项 Application 均可在授权页面查看；Overview Application 筛选与 Applications Owner Scope 结果一致。

### 16.5 Source-independent Fingerprint 与多 Series 两态生命周期（spec 0009）

1. Fingerprint 严格由规范化 `Rule + Finding + Location` 生成，不含 Source / Pipeline / Run / time；不同非等价 Location 是不同 Finding。
2. 相同 Asset Scope 的同一三元组跨 Pipeline / scanner 只产生一个 Finding；不同 Asset Scope 不合并。
3. 任一 active Series Binding 最新有效快照仍出现即 To do；所有 active bindings 都有更新且有效的 absent 快照才 Done；Done 后再次出现重新 To do。
4. Applications 与 Application Detail 只展示 To do / Done 两个 lane，无 In progress、Verifying、拖拽或手工状态操作。
5. DQ 异常、身份歧义、未完整导入、copy / reference、Not Applicable、Skipped、Missing Artifact 或范围未知均不改变状态。
6. Stale / Missing Series 不会自动退出；只有 Registry 明确 retired / replaced 后才解除阻塞。
7. 乱序 Run 按完成时间投影；必要时追加 Projection Correction，重放、重试和并发均幂等。
8. Response time 等于本轮首次聚合 present 到全部 active bindings 首次 all-clear；未 Done 显示 Age，不显示 0。
9. 直接替换后数据库不存在旧新两种 v1 material，raw record、Observation、Finding、cycle 和审计链全部对账。
10. GitHub App 只有 Metadata / Actions Read 权限；SSCC 不读取 PR 来判断修复，也不写 GitHub。

### 16.6 问题列表两列、三个角色与手动上传（spec 0014–0016）

1. 侧栏没有 Applications；安全问题的问题列表按应用分组、组内为「待整改 | 已完成」两列；数据范围为全部应用的人首期看到 3 个分组，只负责 2 个应用的人看到 2 个（Spec 0014）。
2. 总览没有整改看板，也没有「新增应用」；应用列表的列与排序符合 §6.1（默认按重要程度，修改重要程度后顺序随之变化，ADR 0035 D3）；总览与安全问题的 Application 多选一致，钻取带入全部所应用的 Application；点击应用列表的严重度数字落到该应用 + 该严重度的待整改问题；总览 DOM、API 与导出不含 CI / CD / UAT 状态或 Run health。
2a. 整改包在问题列表组头与 Application Detail：一个应用一个，含该应用全部待整改问题，不需勾选即可下载（ADR 0035 D5）；卡片没有勾选框与整改包按钮，没有选择条与批量更新；问题详情与运行详情没有整改包。
3. 只有平台管理员、管理员、应用负责人三个角色；默认功能符合 §2.2（没有 `update_work_fields`、`view_audit`；管理员有 `maintain_application`、`maintain_owners`；应用负责人有 `void_manual_upload`）；平台管理员调整角色功能后下一次请求生效，不需原因；`manage_access` 不可下放，`maintain_application`、`maintain_owners` 不能授予应用负责人，应用负责人没有管理后台（Spec 0015，ADR 0035）。
4. 管理员数据范围只能为全部或指定应用，数据范围为指定应用的管理员新增的应用自动加入其清单；多角色按功能 × 应用合并，无查看身份切换；最后一位平台管理员受保护。
4a. 个人调整只对该人、该角色分配的范围生效，修改角色默认后保持；`manage_access` 不能按人开放，应用负责人一列不能开放 `maintain_application` / `maintain_owners`；应用负责人默认可在本人负责的应用上传与作废扫描结果（ADR 0033 / 0034）。
4b. 在管理后台「人员」勾选应用负责人的应用，与问题列表组头、Application Detail、管理后台 › 应用修改负责人结果一致；加入第三位或让应用没有负责人被拒（422 `owners_full` / `owners_empty`）；每个应用一条 `application.owners_changed`。管理后台「应用」页签只对持有 `maintain_application` 或 `maintain_owners` 的人（平台管理员、管理员）可见，只列其数据范围内的应用；每行「负责人与重要程度」修改重要程度写 `application.importance_changed`。
4c. 「批量调整 Priority」修改所选应用后，这些应用的待整改与以后出现的问题的 P 标签与 Priority 卡片排序随之变化，到期日、KPI、统计、导出计数与提醒不变；每个应用一条 `application.priority_policy_changed`；问题详情的 Priority 只读，`PATCH /api/findings/{id}` 返回 405，`POST /api/findings/bulk` 返回 404（ADR 0034 / 0035）。
4d. 删除应用后该应用从所有页面、筛选、统计、提醒与采集中消失，问题、运行、上传原件与审计保留；平台管理员恢复后重新出现；删除与恢复写审计。
4e. 逾期当日提醒负责人；逾期满 3 个香港工作日仍未完成时提醒数据范围覆盖该应用的管理员；同一层级不重复发送。
5. 手动上传先选应用，三种方式都经待确认草稿与确认入库；必填只有应用、测试类型、测试完成日期；草稿不影响任何统计；同一手动检测序列（应用 + 测试类型）下一次确认入库时没有再出现的问题转为 Done，确认前列出「确认后将转为已完成的问题（n）」，与 §10.1 聚合一致；作废不删除（Spec 0016）。
6. 未识别的 PDF / Word 在 AI 服务获批前只存证并转手工录入；`.doc` 被拒绝；所有上传、确认、作废与权限变更写审计并在适用时带 `application_id`。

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
5. 启动 API，Dashboard Admin 在 Applications 页为被标记 `Owners required` 的应用指定 Owners。
6. `uv run alembic upgrade head` —— `0004` 删除旧 assignee / owner 字段；仍有 `assigned` Finding、未经迁移 CLI 处理的应用
   或 blocking 应用时拒绝执行。
7. 执行 `verify-audit-chain` 确认审计链完整。

2026-11-04 已按此流程迁移本机 `backend/sscc-dev.db` 与 `backend/sscc-local.db`（均为 demo 合成数据，`sscc-local.db` 先 stamp
`0002`）；迁移前备份在 `backend/backups/pre-spec0002-*.db`。

## 附录 C：参考文档

- 设计决策：[docs/adr/](adr/)（本版相关：[ADR 0034](adr/0034-admin-owner-split-priority-by-application-and-simpler-upload.md)、[ADR 0033](adr/0033-board-in-findings-and-per-person-permissions.md)、[ADR 0030](adr/0030-overview-hosts-remediation-board.md)、[ADR 0031](adr/0031-three-roles-configurable-permissions-and-scope.md)、[ADR 0032](adr/0032-manual-scan-upload-and-pdf-parsing.md)、[ADR 0023](adr/0023-application-remediation-actions.md)、[ADR 0022](adr/0022-v2-page-boundaries-and-access.md)、[ADR 0014](adr/0014-application-ownership-replaces-assignment.md)、[ADR 0021](adr/0021-source-independent-occurrence-fingerprint-and-series-state.md)）
- 实施 spec：[docs/specs/](specs/)（本版：[spec 0014](specs/0014-overview-remediation-board.md)、[spec 0015](specs/0015-three-roles-configurable-permissions.md)、[spec 0016](specs/0016-manual-scan-upload.md)、[spec 0010](specs/0010-v2-functional-scope-and-page-access.md)、[spec 0009](specs/0009-source-independent-fingerprint-and-series-state.md)）
- 字段字典：[field-dictionary.md](field-dictionary.md)
- 权限矩阵：[rbac-matrix.md](rbac-matrix.md)
- 运维模型与 Runbook：[operations-model.md](operations-model.md)、[runbooks/](runbooks/)
- 威胁模型：[threat-model.md](threat-model.md)
- UAT 脚本：[uat/uat-script.md](uat/uat-script.md)
