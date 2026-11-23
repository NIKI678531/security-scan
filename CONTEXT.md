# CONTEXT.md — SSCC 领域词汇表

唯一词汇表。`docs/PRD.md` §4、`docs/field-dictionary.md`、`frontend/src/lib/vocab.ts` 中的术语以本文件为准；
英文为代码和界面用词，中文为文档用词。新增术语先写这里，再写代码。

## 对象

| 术语 | 含义 | 代码位置 |
|---|---|---|
| Application | 被管理的业务系统，稳定 ID（如 `datafabric2`）。`tracking_mode` 为 `official` 或 `dry_run`；dry-run 不计入正式 KPI | `applications` |
| Scan onboarding status（扫描接入状态） | Application 对 SSCC 扫描采集的二态状态：未接入或已接入。仅 Dashboard Admin 在接入检查全部通过后以受审计的原子操作置为已接入；后续运行失败、长时间未运行或 DQ 异常只形成运行异常，不改变接入状态 | ADR 0025 · `applications.status` · `applications.tracking_mode` · `applications.onboarded_at` |
| Auth Gateway | 四个业务页面之外的 SSO 与权限验证门户；识别角色、页面访问组合和 Application Scope；管理入口仅 Dashboard Admin。登录页与测试账号（ADR 0026 / Spec 0012）：CSOP 企业账号（@csopasset.com）登录；测试阶段一个测试账号；之后由权限门户开通权限。ADR 0029 / Spec 0013 起：管理员在门户为每个人开账号、设初始密码、重置密码、改邮箱、停用，并查看账号状态与密码状态（看不到密码） | ADR-0022 · spec 0010 |
| 密码登录（`password` 模式） | Entra 就绪前的正式登录方式（ADR 0029 D1）：本机、UAT、Production 都可启用，取代只用于测试的 `local_test` 模式与 `SSCC_TEST_ACCOUNTS` 白名单（已取代）。账号为 `@csopasset.com` 邮箱，密码由管理员开通、只存 argon2id 哈希；Entra 就绪后整体切换为 `entra` 并清除全部哈希 | `SSCC_AUTH_MODE=password` · `local_credentials` · Spec 0013 |
| 初始密码（Initial password） | 管理员在门户添加用户、设置或重置密码，或用 CLI `sscc-auth set-password` 设置的密码；默认随机生成 16 位，首次登录必须改为本人的新密码，7 天内未修改即作废 | `local_credentials.kind=initial` · ADR 0029 D3 |
| 密码状态（Password status） | 门户中代替密码本身显示的信息：未设置 / 初始密码（谁于何时设置、何时作废）/ 初始密码已作废 / 用户已于何时修改。管理员看不到任何密码 | `GET /api/gateway/users` `password_status` · ADR 0029 D2 |
| 一次性显示（Shown once） | 生成或重置的密码明文只在当次对话框中显示并可复制，关闭后任何人与任何接口都取不到 | `SecretReveal` · ADR 0029 D2 |
| 停用账号（Disabled account） | 管理员在门户停用的人员：保留角色、页面组合、Scope 与 Owner 关系，但不能登录，现有会话立即失效；启用后原配置恢复。不做物理删除 | `people.disabled_at` · ADR 0029 D7 |
| Page access bundle | Overview、Findings、Applications、Reports & Audit 四个页面级权限包；获得页面后使用该页定义的功能，不建立第二套页面内访问角色 | ADR-0022 · spec 0010 |
| Application Owners | 每个 Application 1–2 位责任人，是责任与权限的唯一来源；只有 Dashboard Admin 可修改，整组替换并写审计 `application.owners_changed`（ADR 0014 / 0022） | `application_owners` · `sscc/ownership/` |
| Owner group（Owner 组合） | 按 Owner oid 有序组合形成的统计单位。双 Owner 的 Application 作为一个组合行，不拆给两人重复计数；无 Owner 的应用归入空组合 | `GET /api/applications/owner-workloads` |
| Owner migration required | 迁移或 Registry 加载时无法完整确定 Owners 的应用标记，仅管理员处理；成功指定 Owners 后清零。非退役且 active / official 的此类应用会阻止 Schema 清理迁移 `0004` | `applications.owner_migration_required` |
| Portfolio item | 兼容的 Application 统计行：Owners、30 d progress、To do critical / high / medium、Backlog、Overdue、SLA met、Done 30 d、Scans；Owner 新工作面以 Remediation dashboard 为目标口径 | `ApplicationPortfolioItem` · `sscc/overview/portfolio.py` |
| Remediation dashboard | Applications 的 Owner 工作面：当前工作概览、Application 列表、To do / Done 看板、集中整改机会、扫描摘要、整改包和整改完成反馈 | `GET /api/applications/remediation-dashboard` · spec 0010 · ADR 0023 |
| Remediation package | 只从 Applications / Application Detail 为单个 Finding 或同一 Application 的选择集生成的整改 ZIP；生成时复核 Scope 并写下载审计 | `POST /api/applications/{id}/remediation-package` · ADR 0023 |
| Remediation completion determination | Owner 无需上传完成材料；后续有效扫描仍出现即保持 To do，全部 active bindings 更新且 absent 才 Done；缺失、失败、解析或 DQ 异常不能证明完成 | ADR 0021 · ADR 0023 · spec 0009 / 0010 |
| Remediation board | 单个 Application 的 Finding 两 lane：To do / Done；只读投影扫描中 Fingerprint 的出现 / 消失，禁止拖拽。Applications 页的整改看板按页面筛选所应用的 Application 分节，每节是一个 Application 的两 lane 与该节自己的整改包下载；Application Detail 为一个分节（ADR 0024 D7 第六轮） | `GET /api/applications/remediation-board` · ADR-0020 · spec 0008 |
| 看板分节（Board section） | Applications 整改看板中一个 Application 的区块：节头（名称、负责人、待整改 / 已逾期 / 已完成计数、本节整改包下载）+ AI 一句话 + To do / Done 两 lane；已接入按风险排序，未接入置底且没有 lane；所应用 ≤ 3 个时全部展开，否则只展开第一节（ADR 0024 D7 第六轮 · spec 0011） | `RemediationBoard` |
| Finding lane | Finding State 的只读展示：To do / Done；例外不改变 lane，禁止拖拽写状态 | ADR-0020 · spec 0008 |
| Remediation Work Item (optional evidence) | GitHub / Jira 中的外部工作项；可以作为 Evidence 展示，但 SSCC 不判断它是否修复 Finding，也不以它推进状态 | ADR-0020 |
| GitHub Remediation Connector (retired proposal) | ADR 0019 / spec 0007 中的 PR 修复归因组件；产品已决定不实施 | ADR-0020 |
| Comparable PR Scan Pair (retired proposal) | ADR 0019 / spec 0007 的 base/head 可比较扫描设计；不再用于 Finding 状态 | ADR-0020 |
| Deterministic / Ambiguous Remediation Correlation (retired proposal) | ADR 0019 / spec 0007 的修复归因概念；产品已决定不建立 PR ↔ Finding 状态关联 | ADR-0020 |
| Qualifying Retest (retired) | 原多阶段状态机的完成门槛；已由“有效扫描中出现 / 消失”规则取代 | ADR-0020 · spec 0008 |
| Release Manifest | CD workflow 的部署事实，可用于来源展示与审计；不再驱动 Finding 状态 | ADR-0020 |
| Scan run summary | Findings 内按 Application 展示 CI / CD / UAT 最近 Run 的时间、状态、结果数量和失败原因；Applications 只显示 Owner Scope 的精简摘要 | `GET /api/scan-runs/groups` · spec 0010 |
| Run anomaly | 扫描失败、长时间未运行、SARIF / JSON 解析失败或结果不完整；Overview 只提示异常并链接 Run，不展示 Pipeline 状态表 | ADR-0022 · spec 0010 |
| Run monitoring group | Findings 内 Scan Runs 模块的 Application → workflow → Runs 只读结构；不取代 Finding 列表 | `GET /api/scan-runs/groups` · spec 0004 / 0010 |
| Workflow run history | 某条 workflow 在所选时间与状态筛选下的所有分支 Runs | `GET /api/scan-runs?workflow_id=` |
| Repository / Environment / Workflow | Application 下登记的 GitHub 仓库、环境（UAT / Production）、必需扫描 workflow（带预期频率和 Artifact 契约） | `repositories` · `environments` · `workflows` |
| Scan Tier | 扫描覆盖深度：Basic 是高频静态基线，Deep 是发布候选或发布后的环境 / 业务逻辑深度验证；它描述执行覆盖，不是 Finding 类型 | ADR-0018 · spec 0006 |
| Scan Stage | 扫描所处交付阶段：PR candidate / main integration / release candidate / post-release；它属于 Observation 来源，不进入 Fingerprint | ADR-0018 · spec 0006 |
| Scan Profile | 一组可版本化、可比较的 scanner、规则集与 target scope 契约；仅 scanner 名称相同不表示覆盖可比 | ADR-0018 · spec 0006 |
| Coverage Manifest | source scan 的不可变覆盖声明：Profile、scanner / ruleset、target scope、Source SHA / image digest、Environment、Run / Artifact 身份 | ADR-0018 · spec 0006 |
| Comparable Scan | Profile / Coverage 可比的 source scan；可用于来源分析，但 ADR 0020 后不再是 To do / Done 的前置条件 | ADR-0018 · ADR-0020 |
| Source Artifact | scanner 本次执行直接产出的机器可解析原件；与 copy / reference 相对，只解析 source，副本不产生新 Observation | ADR-0018 · spec 0006 |
| Registry | Application 及其仓库、环境、workflow 的 JSON 登记文档，由 `sscc-seed --registry` 导入 | `backend/registry/*.json` · `sscc/registry.py` |
| Scan Run | 一次 GitHub Workflow Run（含 attempt） | `scan_runs` |
| Artifact | Run 上传的 zip。首次下载按 SHA-256 内容寻址落盘，之后不可改 | `artifacts` · blobstore |
| Artifact Parse | 一个 Parser 版本对 Artifact 中一个文件的一次解析 | `artifact_parses` |
| Asset Scope | Fingerprint 之外的资产隔离边界：代码类使用 Repository ID，DAST 使用 Application + Environment；相同 Fingerprint 在不同 Asset Scope 不合并 | ADR-0021 · spec 0009 |
| Scan Series | 持续产生同一资产 / target coverage 完整快照的一条登记扫描序列；Pipeline、workflow、scanner coverage 属于 Series provenance，不进入 Fingerprint | ADR-0021 · spec 0009 |
| Series Binding | 某 Finding 曾在某 Scan Series 出现后建立的 presence 关系；只有 active bindings 全部获得更新且有效的 absent 快照，Finding 才能 Done | `finding_scan_bindings` · spec 0009 |
| Observation（单次发现记录） | 某一次扫描对某个具体漏洞位置的一次记录；相同三元组跨 Run / Pipeline 可有多条 Observation 并归到同一 Finding。事实字段不可改写 | `observations` |
| Observation Correction | 对 Observation 归属的追加式修正记录 | `observation_corrections` |
| Canonical Identity Triple | 规范化 `Rule + Finding + Location`；Source、Pipeline、Run 和时间不属于身份。三项任一非等价变化都产生不同 Fingerprint | ADR-0021 · spec 0009 |
| Finding（漏洞问题卡） | 同一 Asset Scope 内具有一个 Fingerprint 的具体漏洞位置；不同 Location 是不同 Finding，不建立父级漏洞卡。编号显示为 `F-000123` | `findings` |
| Fingerprint（问题身份证） | `sha256(["v1", canonical_rule, canonical_finding, canonical_location])`；Source 不参与。本次在真实生产导入前直接替换旧 v1 | `sscc/ingestion/fingerprint.py` · ADR-0021 |
| Evidence | 整改证据：PR、commit、部署、配置、扫描复测、人工验证、备注 | `evidence` |
| Exception (legacy) | 旧版 False Positive、Risk Accepted、Duplicate、Invalidated 数据；仅保留兼容与审计回放，不是 v2 页面、API、状态或审批功能 | `exception_requests` · `exception_decisions` |
| Saved View (legacy) | 旧版保存筛选数据；最新确认需求未将其列入 v2 功能范围 | `saved_views` |
| Assignment | 已退役的逐条分派历史。只读保留，不再写入、不再授权（ADR 0014） | `assignments` |
| Job | Worker 的一个持久化任务（如 `INGEST_RUN`），带去重键、重试次数、dead-letter | `jobs`（ADR-0002） |

## 严重度与状态

| 术语 | 含义 |
|---|---|
| Scanner Severity | 扫描器原始严重度，不可改 |
| Business Priority | Triage 后的业务优先级：Critical / High / Medium / Low / Info，改动写 `priority_changes`。组合统计中未 Triage 的 Finding 用 Scanner Severity 暂代 |
| Finding State | 唯一当前生命周期状态：To do / Done。任一 active Series Binding 最新有效快照仍出现即 To do；所有 active bindings 都有更新且有效的 absent 快照才 Done | ADR-0020 · ADR-0021 · spec 0009 |
| Finding Review State (retired) | 原 Untriaged / Confirmed / Exception 双轴设计；仅用于旧数据回放，不是 v2 属性、决策或当前状态轴 | ADR-0020 |
| Remediation State / Outcome (retired) | 原 In progress / Verifying / Done 与 Outcome 设计；当前状态只认 Finding State，例外不改变状态 | ADR-0020 |
| Finding Status (legacy) | 旧单轴状态 `new → triage → in_remediation → ready_for_retest → closed` 及例外态；迁移后只用于历史回放，不再作为 lane 真相源 | spec 0005 |
| Assigned (legacy) | 已退役的 `assigned` 状态。迁移时转为 `in_remediation`；`status_history` 中的历史记录不改写，Timeline 显示此文案；历史回放时视为 Open |
| Response cycle | 同一 Finding 从本轮任一 active Binding 首次 present 到全部 active bindings 首次 all-clear 的一轮；Done 后再次出现开始新轮 | ADR-0021 · spec 0009 |
| To do | 至少一个 active Series Binding 的最新有效快照仍出现该 Fingerprint；无论是否有 PR、Evidence 或例外都仍为 To do |
| Done | 所有 active、曾发现该 Fingerprint 的 Series 都有晚于各自最后出现的有效 absent 快照；只由扫描事实产生 |
| Reappeared | Done 后同一 Fingerprint 再次出现，自动回 To do 并开始新 Response cycle |
| Projection Correction | 迟到 / 乱序 Run 改变历史 presence 时追加的投影纠错；原 Observation 和状态事件不改写，旧投影标记 superseded | `status_history` · spec 0009 |
| Four-eyes (legacy) | 旧版 Risk Accepted 审批规则；不进入 v2 功能范围 |

## 统计口径

| 术语 | 含义 |
|---|---|
| 30 d progress | `t0 = now − 30 d`。`total` = t0 时仍 To do 的 Finding ＋期间首次出现的 Finding；`completed` = 期间结束 Response cycle 的数量；`total = 0` 时 `rate = null`，显示 `—` |
| Reporting window | 用户选择的 HKT 起止区间；分别统计 New、Done、Reappeared、Carried in 和 To do at end，不把 Observation 数混成 Finding 数 |
| Net backlog change | Reporting window 期末 To do 减期初 To do；用于说明库存净增 / 净减，不命名为完成率 |
| Current action (retired proposal) | Spec 0005 的 Owner actions / External blockers 模块；未被最新 v2 需求采纳，不进入当前产品范围 |
| Fix opportunity | 按共同 Component / dependency、Rule、CWE、Repository、File path 等聚类的整改机会；默认只声称“关联 N 个 To do Findings”，有共同修复证据才估计可处理数量 |
| 集中问题（Concentrated issues） | 同一 Rule / CVE 的 To do Finding 出现在 ≥ 2 个 Application；Findings 摘要以卡片按待整改数列出（中文名、Rule / CVE、Application 数、待整改数、逾期数、涉及的 Application），知识库修复方式与全部涉及 Application 在卡片的悬停 / 键盘聚焦提示中（第五轮评审）；AI 风险总结引用同一结果（ADR 0024 D6 · spec 0011） |
| 隐患（Blind spots） | 风险无法确认的范围：未接入、超期未运行、结果未计入（扫描失败、解析失败、结果不完整）；不计入任何数字，只列出范围和引用（ADR 0024 / 0025 · spec 0011） |
| Done findings under ownership | Reporting window 内结束 Response cycle 的 Finding 数，归属于 Application 的 Owner 组合；不是 Owner 本人的代码提交数，双 Owner 不重复计数（组合计数口径；人均整改耗时按人计算，不去重） |
| Response time | 当前 Response cycle 的首次聚合 present 到所有 active Series Bindings 首次 all-clear；只统计 Done cycle，汇总用 median、P90、样本数；v2 指标带与列表改用人均整改耗时 |
| 人均整改耗时（Remediation time per owner） | 各负责人本期 Done Finding 的整改耗时（Response time，天）之和 ÷ 本期有 Done Finding 的负责人人数；严格按人计算：Done Finding 计入其 Application 的每一位负责人，不区分实际由谁修复，每人合计覆盖其负责的全部 Application；不适用「双 Owner 不重复计数」；例外关闭不计；没有 Done 显示 `—`（ADR 0024 · spec 0011） |
| Measurement confidence (retired proposal) | Spec 0005 的 Measured / Estimated / Not measured 页面功能；未被最新 v2 需求采纳 |
| 已保存快照 / 覆盖周期 / 快照对比（Saved snapshot / Periods covered / Snapshot comparison，retired） | 第五轮原型中 Reports & Audit 的报告快照库（生成时冻结数值、导出另存「导出」快照）、快照覆盖周期条带与两快照差值对比；第六轮评审连同页面设计说明 §10.3 原有的 Snapshot library / Snapshot comparison 一并移出范围：报告不保存快照、不按日期重新下载，导出只写审计。周期比较用「周期对比」的本期 / 上期。不要与 Scan Series 的扫描快照混用（ADR 0024 D10 第六轮） |
| 周期对比（Period comparison） | 报告视图中本期与上期的对比卡：按严重度的待整改构成，以及待整改、已逾期、本期新增、本期完成的变化（ADR 0024 D10 · spec 0011） |
| 整改效率（Remediation pace） | 报告视图中整改率与人均整改耗时的本期 / 上期对比卡（ADR 0024 D10 第五轮） |
| SLA met | 90 天窗口内结束且有解决到期日的 Response cycle 中按期 Done 的 `met / total` |
| Scans | 必需 workflow 中 `fresh` 的数量 / 必需总数（`healthy_required / required_total`）、30 天内 Run 数（`runs_30d`）、最差 Freshness |
| 分子分母累加 | 任何组合汇总（Owner 组合、Overview KPI）累加分子与分母后再算比率，禁止平均百分比 |
| Run health (retired Overview module) | 旧 Overview 表和兼容 API。v2 Overview 不显示或消费；运行明细使用 Scan run summary，首页只使用 Run anomaly |
| Run progress | Findings → Scan Runs 中固定四阶段：接收报告、格式解析、规则处理、结果写入；显示实际阶段状态，不伪造百分比 |
| Run result | 该 Run 有效 Observation 按 Scanner Severity 的计数；仅已导入且 DQ 正常时有值，DQ 异常显示 `⊘ Not counted` |

## 数据质量

| 术语 | 含义 |
|---|---|
| DQ Status | Run 级数据质量状态：`pending` · `passed` · `passed_with_warnings` · `missing_artifact` · `unsupported_schema` · `partial_import` · `failed` · `not_applicable` |
| DQ 异常 | `missing_artifact` / `unsupported_schema` / `partial_import` / `failed`。Run 被隔离，不计入统计，**页面显示状态而不是 0** |
| Not Applicable | 产出 Artifact 的 Job 全部被跳过（如 Daily workflow 当天无 PRD 发布）。算「按时触发」，不算 Missing，不算 0 |
| Missing Artifact | Run 完成超过 30 分钟仍无应有 Artifact |
| Partial Import | 原始记录数 ≠ 解析数 |
| Quarantine（隔离） | DQ 异常的 Run 不生成 Observation、不更新 Finding 和 KPI |
| Preliminary | PR candidate 等尚未成为正式交付基线的 Observation scope；不是 Finding type，不进入正式 KPI，不能只凭 branch 名推断 | ADR-0018 · spec 0006 |
| Copy artifact | Registry 标记为 `copy` 的 Artifact：只存档不解析，避免同一扫描计数两次；其 source Run / Artifact 应可追溯 | ADR-0008 · ADR-0018 |
| Required when jobs | Artifact 仅在对应 Job 运行时才被要求（ADR-0008） |
| Marker | `*.marker.json`、`post-uat-pentest-report.json` 等伴随文件，只用于交叉核对计数 |
| In-source suppression | 源码内的 `nosemgrep` 等抑制标记；仍按原始扫描事实导入，不产生 v2 例外状态或审批流程 |
| Freshness | 必需 workflow 的新鲜度：`fresh` / `stale` / `missing` / `dq_failed` |

## 流程与时间

| 术语 | 含义 |
|---|---|
| Reconcile | 定时（15 分钟）按 workflow 列出最近 Run 并入队的同步过程 |
| Consistency check | 每日 02:00 HKT：回看 7 天 reconcile、重新计数 Observation、校验审计链 |
| Replay | 用当前 Parser 重新解析已落盘的 Artifact，幂等、审计；旧 parser 版本被取代而非重复 |
| Import local | 离线导入手工下载的 Run JSON + Artifact 目录，走同一条处理路径 |
| Ownership migration | **已退役**（v2 基线迁移 `20261120_0001`，生产前切换不迁移旧数据）。原一次性 CLI `worker migrate-ownership`：映射 Owners、退役 Assignment 与 `assigned`、撤销旧授权（ADR 0014） |
| SLA 时钟 | 一条从本轮问题首次出现到 Done 的时钟；所有 Finding 类型同口径，例外不暂停；应用 SLA 设置可改变到期天数与起算日（ADR 0024 D13） |
| 应用 SLA 设置（Application SLA settings） | Dashboard Admin、IT Head、Security Admin 设置某个 Application 严重 / 高危 / 中危 / 低危的到期天数与逾期起算日：只从 Findings 筛选卡的「批量调整 SLA」修改，一次一个或多个 Application（只改一个即只勾选一个；全部成功或全部失败，每个 Application 各写一条审计）；必填原因、`row_version`、追加审计 `application.sla_policy_changed`；作用于当前 To do 与之后的 Finding，不改写 Done 的按期 / 逾期结果；偏离公司默认时分组头显示只读「SLA 已调整」，所有角色可见（ADR 0024 D13，入口按第五轮评审 · spec 0011） |
| 页面筛选（Page filters） | Overview、Findings、Applications、Reports & Audit 页头下方的同一组筛选（时间、Application、负责人、严重程度、Finding State）；每页独立，互不同步；钻取只把来源页条件写入目标页作为初始值。取代「全局筛选」（ADR 0024 D14）。Findings 的页面筛选与 SLA 状态、搜索、快捷视图、更多筛选、批量调整 SLA 合为一张筛选卡；Applications 的 Application 字段可多选，其余页单选（第五轮评审）；Applications 的多选先勾选草稿、点「应用」后生效，取消 / Esc / 点击外部丢弃草稿（第六轮评审） |
| 逾期起算日（Overdue clock start） | 应用 SLA 设置中计算到期日的起点：默认为首次发现日；指定日期时，首次发现早于该日的 Finding 从该日起算，到期日 = max(首次发现日, 起算日) + 天数（ADR 0024 D13） |
| Response clock start | 当前 Response cycle 的首次出现时间；Done 后再次出现时重置 | `findings.response_started_at` |
| SLA State | `on_track` · `due_soon`（到期前 3 个香港工作日内）· `overdue` · `done` · `none`（无到期日）；两状态生命周期下没有 `paused` / `met` / `missed` | `findings/sla.py` `sla_state` |
| 查看身份（Active role） | 多角色用户当前使用的角色；前端以 `X-SSCC-Role` 请求头携带，服务端校验属于本人角色后才生效，切换写审计 `me.role_switched`；导航与首页跟随当前角色 | `identity/dependencies.py` · `POST /api/me/active-role` |
| HK business day | 香港公众假期 + 公司假期之外的工作日，存 `holidays` |
| Audit event / Hash chain | 每个写操作一条追加式审计记录，`prev_hash → hash` 链接（ADR-0005） |
| 审计事件类型（Audit event type） | Reports & Audit 审计视图对事件的六类分组：登录与权限（Sign-in & access）、问题处理（Finding work）、整改包（Packages）、导出（Exports）、提醒（Reminders）、门禁与重放（Gate & replay）；扫描导入结果是 Run 记录，不作为审计事件显示（ADR 0024 D10 第五轮 · spec 0011）。Application Owner 只看到本人 Application 的事件与本人执行的事件（ADR 0027） |
| Row version | 乐观锁版本号，冲突返回 409 |
| Request ID | 每个请求的追踪 ID，写入审计 |
| 数据更新时间（Data updated） | 页面所用数据的最近更新时间（HKT），显示在四个业务页面与权限门户页头；页面 API 每 60 秒自动刷新且不改变筛选；不同于扫描快照（ADR 0024 / 0025） |

## 角色

| 术语 | 含义 |
|---|---|
| Dashboard Admin | 四页与全部 Application 的管理员；管理角色 / Scope、Application / Owners / Workflow 配置、Priority、Replay Run 和安全门禁审批 |
| IT Head | 访问 Overview、Findings、Reports & Audit 的管理角色；查看组合风险、报告与审计 |
| Security Admin | 访问 Overview、Findings、Reports & Audit 的安全运维角色；管理 Finding、核对 Run 与扫描证据 |
| Application Owner | 应用负责人（`application_owners` 中的 1–2 人）：访问 Applications（默认首页）与 Reports & Audit（ADR 0027），只看并处理自己负责的 Application |
| Assignee | **已退役**（ADR 0014）。原「工程师：整改、提交证据、申请复测」；`assignee` 授权已撤销，不再授予任何能力 |
| Management / Auditor (legacy) | 旧合并角色名；v2 分为 IT Head 与页面权限包，不再作为界面角色 |
| Scope | 用户可见的 Application 集合；越权一律 404 |
| Persona switcher | dev 模式顶栏的身份切换器，仅本地 |

## 运行形态

| 术语 | 含义 |
|---|---|
| Local single-node mode（本地单机模式） | SQLite + 本地文件 Blob + 数据库队列 + 轮询 + 免登录（`SSCC_AUTH_MODE=none`）。仅用于开发，本地身份按 Dashboard Admin；可观测性使用健康检查、Run anomaly、Worker 日志与 CLI | ADR-0010 · ADR-0022 |
| Azure target mode | Azure SQL + Blob + Storage Queue + Entra + GitHub App + Container Apps。ADR-0001 |
| Workspace（工作区） | 页面中除侧栏、顶栏之外的主内容区；设计要求 ≥ 视口 80%（ADR-0011） |
| Token | `tokens.css` 中的 CSS 变量，唯一的颜色 / 字号 / 间距来源 |
