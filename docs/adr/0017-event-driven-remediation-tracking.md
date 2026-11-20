# ADR 0017 — 以外部工作项与有效复测驱动自动整改状态

* Status: Accepted (2026-11-06)
* Related: [ADR 0014](0014-application-ownership-replaces-assignment.md)、[ADR 0015](0015-remediation-progress-board.md)、[ADR 0008](0008-job-aware-artifact-contract.md)、[Application Owner dashboard benchmark](../research/application-owner-security-dashboard-benchmark.md)
* 部分取代：PRD §10.1“系统不会自动关闭”的规则；具体迁移以获批实施 spec 为准

## Context

SSCC 的职责是汇总、跟踪和提醒，而实际代码、配置与部署修改发生在 GitHub / Jira 及交付系统。现有看板 lane 虽然是 Finding Status 的只读投影，但 Start remediation、Request retest、复测失败回退和 Close 仍依赖人工点击；这会把操作看板的及时性误当成实际整改进度，也无法为 IT Head 提供稳定的响应速度与完成量统计。另一方面，仅凭“出现新 commit”或“某次扫描没有结果”自动判定完成，会把无关改动、未运行的扫描、Missing Artifact 和 DQ 失败误当作修复。

## Decision

1. **SSCC 仍是跟踪系统，不是工程任务系统。** 实际整改由 GitHub / Jira 的 `Remediation Work Item` 承载；Application Owners 对结果与 SLA 负责，工程师不恢复为 SSCC Assignee。第一期由 Owner / Admin 在 SSCC 粘贴外部工作项链接；后续只读接入 GitHub PR / Issue 自动识别 Finding key，Jira 有明确需求后再接。SSCC 不创建或修改外部工作项。
2. **Security Review 与 Remediation Progress 是两条独立状态轴。** Review State 表达 Untriaged / Confirmed / Exception，Remediation State 表达 To do / In progress / Verifying / Done。关联 Work Item 即记录 `work_started_at` 并进入 In progress，不必等待 Security Triage；合并 / 部署后进入 Verifying。lane 只投影 Remediation State，仍不可拖拽。
3. **状态由可审计事件推进。** 复测失败自动回到 In progress、保留失败证据并通知 Owner；完成后再次出现同一 Fingerprint，自动 Reopened 并回到 To do。视觉上的 Done 可以包含生效例外，但必须以 Remediation Outcome 区分 Remediated / False positive / Risk accepted / Duplicate / Invalidated，只有 Remediated 计入完成量。
4. **只有 Qualifying Retest 能自动判定确定性 Finding 完成。** Run 必须发生在修复候选之后，DQ 为 `passed` / `passed_with_warnings`，并覆盖同一 Scanner、Repository 以及适用的 Branch / Environment。Missing、Skipped、Not Applicable、隔离或 DQ 异常绝不计作通过。
5. **部署事实来自 Release Manifest，不从时间猜测。** CD workflow 产出只读 Artifact，至少包含 Application、Environment、Source SHA、Image Tag、部署时间与 Workflow Run ID。SAST / Secret / Dependency 以默认分支合并 SHA 为验证基线；DAST 以同环境 Release Manifest 为验证基线。
6. **按 Finding 类型使用不同完成规则。** SAST、Secret、Dependency 在修复合入默认分支后，一次有效扫描不再出现 Fingerprint即可自动完成；DAST 在修复部署到同一环境后，需要连续两次有效扫描不再出现；AI Review 只提供建议，仍需 Security/IT 确认，或由覆盖同一问题的确定性扫描证据完成。自动完成规则不得降低 Business Priority 或批准例外。
7. **Management 与 Owner 使用不同工作面。** Overview 是 IT Head 的管理分析页；Applications 是 Owner 的组合成绩与当前行动页，默认汇总其负责的全部 Application，再钻取单个 Application Detail；Finding Detail 是 Work Item、证据、Review 与例外的单项事实页。Owner 页先呈现周期成绩，再呈现当前行动，不复制 GitHub 的代码与 Run 明细。
8. **Owner 成绩采用明确的风险流量，不使用模糊完成率。** Applications 固定显示 New、Remediated、Net backlog change、Open at period end，另列 Reopened、Carried in、本期新增 cohort 已整改和 Other outcomes。只有 `remediation_outcome=remediated` 计整改产出；Risk accepted、False positive、Duplicate、Invalidated 汇总后可展开，但不进入 Remediated。不得把 `Remediated ÷ New` 命名为完成率。
9. **周期成绩与当前快照分离。** Owner 页默认本月累计，支持今日、本周、本月、自定义 HKT Reporting window；趋势可按日、周、月聚合，并比较上一相同进度或紧邻等长周期。Period outcome、比较和趋势随窗口变化；当前暴露、行动、External blockers 与 Run health 始终表示现在并显式标记 `Current`。
10. **当前行动使用透明规则并区分责任方。** Owner actions 按逾期 Critical / High、Critical / High 未开始、复测失败 / Reopened、Due soon、无 Work Item / Stalled 排序，同级使用 Priority、逾期天数、Severity、Age；每项显示 `Why prioritized`。待 Triage、待例外审批、DQ / 同步异常属于 External blockers，不计为 Owner 整改表现。应用按关注程度排序但不显示名次；数据异常应用单独置顶分组。
11. **热点以确定性 Fix opportunity 为首版增值。** 按 Application、Finding type、Scanner / Rule、CWE / Category、Repository / Component / dependency / File path、Environment 和 Business Priority 聚类。默认只声称“关联 N 个 Open Findings”；有共同修复证据时才估计可处理数量。AI 以后只能生成带底层集合链接的文字摘要，不得自动改 Priority、状态、例外或 SLA，也不得绕过复测证据。
12. **Run 监测与 Owner 整改分面。** 兼容路由 `/findings` 的导航和页面标题改为 Run Monitoring / 扫描运行，继续展示 Application → required workflow → Runs、Artifact、Import 与 DQ；Applications 只显示精简数据可信度，异常再钻取 Run Monitoring。既有路由、Saved View 与深链不迁移。
13. **历史与数据质量不得伪造。** 能从 `status_history`、Evidence 与关闭时间可靠近似的旧记录标为 Estimated；证据不足的显示 Not measured；只有新事件直接记录的指标才是 Measured。DQ 异常显示状态而非 0；总体 Measured 正常时可只显示页级状态，受影响指标必须单独标记 Estimated / Not measured。
14. **归属是 Application 责任，不是个人绩效。** 同一 Application 即使有两位 Owner 也只统计一次；每位共同 Owner 都能看到同一结果，但不拆分个人贡献，不显示应用或 Owner 排名编号。
15. **通知由事件驱动并去重。** Critical / High 新增、复测失败、Reopened、Overdue 使用 Teams 与 Email 即时发送；Due soon 每日一次；Medium / Low 新增进入每日 09:00 HKT digest；未响应按 SLA 升级到 escalation contact。通知链接同时指向 Finding 与关联的 Remediation Work Item；发送与升级记录只在 Finding Timeline / Audit 展示，不占 Owner 组合页。

## Consequences

* 看板反映外部整改事实，而不是依赖 Owner 及时拖卡或点击状态；Management 与 Owner 都能在明确 Reporting window 比较风险流入、完成量和存量，Owner 另有不随历史窗口回放的当前行动面。
* Applications 从“每个应用一张 30 d progress + 三 lane 大卡”改为“组合成绩 → 趋势 → 当前行动 → 紧凑应用列表 → Fix opportunities”；单个 lane 下沉 Application Detail。
* `/findings` 的 URL 保持兼容，但产品语言改为 Run Monitoring，避免把扫描运行健康与整改 Finding 清单混为一谈。
* 第一阶段无需外部写权限，但需要新增 Work Item 引用、双状态轴、Release Manifest 契约、复测自动机和管理时间窗口；没有可靠关联时只能保持 To do / In progress，不能猜测完成。
* 自动完成改变现有关闭语义，必须在实施 spec 中补齐 Triage、例外、审计 actor、历史数据迁移、连续 DAST 计数及回滚规则后才可上线。
