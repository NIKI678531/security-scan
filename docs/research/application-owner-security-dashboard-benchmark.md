# Application Owner 安全整改看板：行业实践与 SSCC 设计建议

核验时间：2026-11-08（HKT）。本文只使用厂商官方产品文档与一手产品说明，研究对象包括 GitHub、GitLab、Snyk、Wiz、Microsoft Defender for Cloud 与 Datadog。目的不是复制某一家产品，而是回答：当具体漏洞与每次 Run 已可从 SSCC / GitHub 下钻时，Application Owner 的看板还应提供什么更有价值的信息。

## 结论先行

成熟产品普遍不把“本月累计发现多少 / 已改多少”当成完整答案，而是把应用安全拆成六个问题：

1. **当前风险库存是多少？** 现在仍开放多少 Critical / High、多少逾期、积压多久。
2. **库存是在变好还是变坏？** 本期新增、真实整改、重开与期末库存的净变化。
3. **下一步先做什么？** 结合生产暴露、可达性、可利用性、业务关键性、修复可用性和 SLA 给出透明的优先顺序。
4. **整改是否真的在推进？** To do / In progress / Verifying / Remediated 各有多少，哪些工作停滞或将到期。
5. **一次修复能消掉多少风险？** 按共同组件、依赖、Rule、CWE、基础镜像或根因聚类，而不只是逐条列 Finding。
6. **数字是否可信？** 必需扫描是否覆盖、最新成功扫描多旧、DQ 是否正常；“没有数字”不得自动解释成 0。

因此 SSCC 面向 Application Owner 的首屏不应以单个“30 d progress”百分比为中心。更清楚的一句话应是：

> 本期新增 12，真实整改 18，重开 1，开放库存净减少 5；期末仍有 42，其中高危 2、逾期 3；必需扫描 3/4 健康。

如果业务确实要表达“本月出现的问题修了多少”，应单独显示**本期新增 cohort 的期末整改率**，例如“本期新增 12 项，其中 7 项已在本期整改”。它不能替代“本期共整改 18 项”，因为后者还包括清理历史积压。把二者混成 `已整改 ÷ 本期新增` 会出现超过 100%、忽略期初库存和鼓励只修新问题等误导。

## 为什么单看本月累计会误导

### 1. 流入和流出不是同一批 Finding

GitHub 的 Net resolve rate 明确定义为“本期保持关闭的 Alerts ÷ 本期创建的 Alerts”，并提示两组数据不一定来自同一 population；它把该指标解释为处理速度，而不是项目完成率。[GitHub Overview dashboard metrics][github-metrics]

对 SSCC 来说应同时显示：

```text
期末 Open = 期初 Carried in + New + Reopened - Remediated - 其他退出
```

其中 False positive、Risk accepted、Duplicate、Invalidated 必须作为独立 Outcome，不得混入 Remediated。这样 Owner 才能区分“风险被真正修复”和“记录因为其他业务决定不再开放”。

### 2. 数量上升可能来自覆盖变好，而非代码变差

Snyk 把 Coverage 与 Exposure 分开：既显示未扫描仓库和覆盖率趋势，也显示开放问题、新增问题和整改效率。[Snyk Analytics Overview][snyk-overview] GitLab 也明确说明安全看板只使用默认分支最近完成的 Pipeline，未合并分支不计入。[GitLab security dashboards][gitlab-dashboard]

因此风险指标旁必须有扫描可信度。应用从 50% 扫描覆盖提升到 100% 后发现量上升，不能被错误解释成 Owner 表现恶化。

### 3. Severity 不能独自决定修复顺序

多个平台都把“上下文”加入优先级：

- GitHub 支持按生产部署 Artifact 与 EPSS 过滤，优先处理真正进入生产的告警。[GitHub production context][github-production]
- GitLab Risk Score 使用 Severity、Finding age 与 CISA KEV 等因素。[GitLab security dashboards][gitlab-dashboard]
- Snyk Risk Score 分为 Impact 与 exploit likelihood，考虑业务关键性、Exploit maturity、EPSS、漏洞年龄、CVSS 可利用条件、恶意包、Reachability 等。[Snyk Risk Score][snyk-risk]
- Defender for Cloud 使用资源配置、网络连接、安全态势、可利用可能性与业务影响动态排序。[Defender risk prioritization][defender-risk]
- Datadog 把 Reachability、Exposure、Exploitability、Business criticality、Actionability 五个维度同时展示，并解释每项证据。[Datadog Runtime Prioritization Engine][datadog-runtime]
- Wiz 用 Security Graph 关联网络暴露、身份访问、数据敏感性等上下文，强调真正形成关键 Attack path 的风险。[Wiz vulnerability management][wiz-vm]

短期没有这些数据时，不应仓促造一个不透明的综合分。SSCC 可先用现有、可解释的 Priority、SLA、Age、Environment、是否有有效 Work Item / Fix evidence 排序；等 Production / Reachability / KEV / EPSS 数据来源明确后再扩充。

### 4. “关闭”不总是“整改”

GitLab 把 Needs triage、Confirmed、Dismissed、Resolved 分开；Dismissed 还要求 Acceptable risk、False positive、Mitigating control、Used in tests、Not applicable 等明确理由并保留历史。[GitLab vulnerability lifecycle][gitlab-vulnerability] GitHub Campaign 也将 Open、In progress、Fixed 分开跟踪，并以 Due date 判断是否按计划推进。[GitHub campaign tracking][github-campaign-tracking]

这与 SSCC spec 0005 将 Review State、Remediation State 和 Outcome 拆轴的方向一致。Application Owner 看到的 Done 必须按 Remediated / Risk accepted / False positive / Duplicate / Invalidated 分开，只有 Remediated 算整改产出。

### 5. 平均值不足以表达停滞与尾部风险

GitHub 同时显示 Open alert age、MTTR 与前期对比；GitLab 提供 Age bucket、每周 MTTR 趋势和整改数量；Snyk 直接把 SLA 分成 Within SLA、At Risk、Breached，并提供 Time until breach。[GitHub Overview dashboard metrics][github-metrics] [GitLab security dashboards][gitlab-dashboard] [Snyk remediation reports][snyk-remediation]

SSCC 应保留 median / P90 / 样本数，并让 Owner 首先看到逾期、临近到期和最长未推进项，而不是一个可能被少数快速修复稀释的平均数。

## 外部产品怎么组织信息

| 产品 | 面向处置者的核心做法 | 对 SSCC 的启示 |
|---|---|---|
| GitHub Security Overview | 分为 Detection / Remediation / Prevention；展示 Open age、MTTR、Net resolve rate、New 与 Closed 的净活动；Campaign 有负责人、Due date、Open / In progress / Fixed | 把风险库存、整改速度与预防成效分开；不要把所有信息压成一个完成率 |
| GitLab Security Dashboard | 30 / 60 / 90 天趋势、Severity、Risk score、Age buckets、Top CWE、每周 MTTR；Vulnerability Report 还能筛 Still detected、是否有关联 Issue / MR、是否有 Solution、Reachability | 首屏给趋势和停滞原因；详细处置仍下钻，不在摘要重复每条问题 |
| Snyk Analytics | Open / New / Resolved 同比；Coverage、Exposure、Remediation 分区；Identified vs Resolved、MTTR bucket；SLA 显示 Within / At risk / Breached | 将“看到了多少”和“修得多快”分开，并显式暴露盲区及即将违约项 |
| Wiz | 用图上下文把漏洞、Internet exposure、身份、敏感数据组合为 Attack path；找到 Owner；按根因、Base image、Patch recommendation 聚合；跟踪 MTTR | 看板要回答“为什么先修这个”和“修哪一个根因收益最大”，而不只是报数量 |
| Microsoft Defender for Cloud | 动态风险排序；按 Resource 汇总给同一 Owner；Owner + Due date + SLA；Graph 解释相关 Attack path | Application 是责任边界，Finding 应按应用聚合；优先级必须有证据解释和明确到期日 |
| Datadog | Runtime 证据区分理论依赖与实际运行；五维优先级含 Actionability；自动推断 Owner 并提供 confidence / evidence | 把是否运行、生产暴露、Owner 与 Fix 可用性当成优先级信号；推断值要展示置信度 |

一手资料还显示一个共同趋势：成熟工具不只给“发现列表”，而是在**风险选择、Owner 路由、修复工作流、验证关闭**之间构成闭环。GitHub Campaign 把同类告警分组、指定联系点并跟踪 Due date；Defender 可按资源分组并自动依据 Tag 路由 Owner；Wiz / Datadog 都把所有权证据和修复动作当成风险可执行性的一部分。[GitHub security campaigns][github-campaigns] [Defender recommendations][defender-recommendations] [Wiz vulnerability management][wiz-vm] [Datadog Ownership Agent][datadog-owner]

## 建议的 Application Owner 首屏

以下结构的目标是让 Owner 在 30 秒内做出三个决定：今天先处理什么、团队是否跟得上风险流入、数字是否可信。

### 1. Action strip：今天要处理什么

只放需要动作的信号，按风险与时间排序：

- Critical / High 且未开始；
- Overdue；
- 未来 7 天到期；
- Verifying 失败或 Reopened；
- 无 Work Item / 无修复证据；
- 最新必需 Run 失败、DQ 异常或已过期。

每个数字点击后进入已带好筛选的 Applications lane 或 Finding 集合。这里比“本月累计”更有行动价值，因为它直接形成 Owner 当天的工作队列。

### 2. Period outcome：本期风险流量

建议固定显示：

| 指标 | 定义 | 用户得到的答案 |
|---|---|---|
| New | `first_seen_at` 在 Reporting window 内的 distinct Finding | 本期新流入多少 |
| Remediated | `remediation_outcome=remediated` 且 `remediated_at` 在窗口内 | 本期真实消除多少风险 |
| Reopened | 本期从 Done / excepted 回到 Open 的 distinct Finding | 修复是否稳定 |
| Net backlog change | `Open at end - Open at start`，或等价的事件流计算 | 积压净增还是净减 |
| Carried in | 期初已经 Open 的 Finding | 本期开始时背了多少历史债务 |
| Open at end | 期末仍 Open | 现在还剩多少 |
| New-cohort remediated | `New ∩ Remediated by period end` | “本期出现的问题本期修了多少” |

每项都显示上一等长周期差值。不要把 `Remediated / New` 命名为“完成率”；若保留，只能叫 Throughput ratio，并附带期初库存。GitHub 的 Net resolve rate 也明确不是同 cohort 完成率。[GitHub Overview dashboard metrics][github-metrics]

### 3. Current exposure：现在还暴露什么

建议显示：

- Open Critical / High / Medium；
- Overdue / Due soon / On track；
- Age buckets：`0–7`、`8–30`、`31–90`、`>90 days`；
- Production / Internet exposed / Reachable / KEV / EPSS high（有可靠数据来源后再加）；
- Risk accepted 数量与最近到期日，始终与 Remediated 分开。

这部分是当前快照，不受“本月新增”筛选而隐藏旧风险。GitLab 与 GitHub 都分别展示当前开放库存和期间活动。[GitLab security dashboards][gitlab-dashboard] [GitHub Overview dashboard metrics][github-metrics]

### 4. Fix next：最高收益的整改顺序

这是相较 GitHub Run 明细最有机会增加价值的部分。建议按以下方式聚类并显示 Top 5：

- 相同 Component / vulnerable dependency；
- 相同 Rule / CWE / Finding type；
- 相同 Base image 或共同上游（数据可得时）；
- 相同 Repository / file path；
- 有现成修复或一次升级能关闭多项 Finding。

每一项展示：影响多少 Open Finding、最高 Priority、最早 Due、涉及哪些 Repository / Environment、是否已有 Work Item / Fix、为何排在这里。Wiz 的 Base image 与 Patch recommendation 正是把“一次修复影响多少问题”作为整改效率入口。[Wiz remediation workflows][wiz-remediation]

短期没有 Root cause 模型时，SSCC spec 0005 的确定性 Hotspots（Rule、CWE、Component、File path、Environment）已经足够做第一版；不要先依赖 AI 摘要。

### 5. Remediation pipeline：工作停在哪

保留 Applications 的三个 lane，但摘要必须把 Verifying 与 Done Outcome 说清楚：

```text
To do 12  →  In progress 8  →  Verifying 3  →  Remediated 18
                                            ↘  Other outcomes 4
```

每个阶段再显示最长停留时间与临期 / 逾期数。GitHub Campaign 使用 Open / In progress / Fixed 和 Due date 判断是否停滞；GitLab 也区分 Still detected、关联 MR / Issue、可用 Solution。[GitHub campaign tracking][github-campaign-tracking] [GitLab vulnerability report][gitlab-report]

### 6. Coverage & trust：这些数字能不能信

至少显示：

- 必需 Workflow 健康数 / 总数；
- 最近一次成功且 DQ 正常的默认分支 Run；
- 过期、失败、未导入、DQ blocked 的 Workflow；
- 当前统计窗口内是否存在 Not measured / Estimated；
- 若新增 Repository / Scanner 造成覆盖变化，标记“Coverage changed”。

GitHub 提醒 Dashboard 历史数据会因仓库删除或 Advisory 变化而变化，审计需使用 Audit log；Datadog 也特别说明未观察到 Runtime tag 不代表组件未使用。[GitHub security overview][github-overview] [Datadog Runtime Prioritization Engine][datadog-runtime] SSCC 的 count-or-status 与 Measurement confidence 规则应继续严格执行。

## 对当前 SSCC 方案的判断

### 已对齐行业实践的部分

- `Finding` 跨 Run 去重，`Observation` 保留每次观测：避免把每次扫描重复发现累计成问题数。
- spec 0005 的 New / Remediated / Reopened / Carried in / Open at end：已覆盖行业通用的风险流量模型。
- Remediation State 与 Outcome 分离：可避免把 Risk accepted / False positive 误算成整改。
- SLA 的 Due soon / Overdue、median / P90、Measurement confidence、DQ 不显示 0：都比单纯月累计更可靠。
- Hotspot 确定性聚合、Work Item、Qualifying Retest 与 Release Manifest：形成“工作开始—部署—复测—真实关闭”的证据链。

### 当前结构仍可能没达到 Owner 目的的原因

1. **Overview 的主要受众是 IT Head，而不是具体 Application Owner。** Owner 首屏更需要“我的应用今天要做什么”，不需要先比较所有应用。
2. **`30 d progress` 的名字无法让用户直接知道分子与分母。** 它可能混合期初 Open、期间 New 与当前 Closed，阅读成本高；建议降级为次级 cohort 指标，主位改成明确的 New / Remediated / Net change。
3. **应用头部仍偏结果计数，没有突出阻塞。** 应增加 Overdue、Due soon、Reopened / retest failed、No work item 和最早 Due。
4. **逐条 Finding 已能下钻，但缺“修哪个最划算”。** Root-fix / hotspot 聚类应成为看板独有价值。
5. **风险优先级目前主要是 Business Priority + SLA。** 在接入 Production、Reachability、KEV / EPSS、Fix availability 前，应透明说明排序依据，不造黑盒分数。

## 推荐的实施顺序

### P0：只用 SSCC 现有 / spec 0005 已规划数据

1. Application 卡头把 `30 d progress` 主位替换为 `New / Remediated / Net change / Open at end`。
2. 增加 Action strip：Critical / High unstarted、Overdue、Due soon、Reopened / failed verification。
3. Done 按 Outcome 分开；Remediated 才进入整改产出。
4. 显示 Age buckets、最早 Due、Workflow freshness / DQ。
5. 以 Rule / CWE / Component / Repository / file path 做 Top hotspot，并可下钻。

### P1：增加“修复收益”

1. 将同一 Component / dependency / Rule 的 Findings 聚类。
2. 显示“一个 Work Item / 升级预计覆盖 N 个 Open Finding”。
3. 对 In progress / Verifying 增加阶段停留时长和 stalled 标记。

### P2：有可靠外部数据后再做上下文风险排序

1. 生产部署 / Runtime 使用证据；
2. Internet exposure / Reachability；
3. KEV / EPSS / Exploit availability；
4. Application business criticality；
5. Fix availability 与修复成本。

届时可采用“Why prioritized”证据标签，而不是只给一个总分，例如：`Production`、`Internet exposed`、`KEV`、`Overdue 9d`、`Fix available`。Datadog 的五维可解释模型和 Defender / Wiz 的 Graph 上下文都支持这种设计方向。[Datadog Runtime Prioritization Engine][datadog-runtime] [Defender attack paths][defender-attack] [Wiz vulnerability management][wiz-vm]

## 建议用来验收看板的五个问题

让一个不看单条 Run 的 Application Owner 打开页面后，验证他能否在 30 秒内回答：

1. 我现在有哪几项必须先做，为什么？
2. 本期风险是净增加还是净减少？变化来自新增多、修复慢还是重开？
3. 哪些整改正在推进，哪些卡住或将逾期？
4. 做哪一个修复可以一次消掉最多高风险问题？
5. 这些数字覆盖完整、数据新鲜且 DQ 正常吗？

如果页面只能回答“本月出现 N 个、关闭 M 个”，但不能回答上述问题，它仍然是统计报表，不是 Owner 的整改工作台。

## 一手来源

- [GitHub: Security overview][github-overview]
- [GitHub: Security overview dashboard metrics][github-metrics]
- [GitHub: About security campaigns][github-campaigns]
- [GitHub: Tracking security campaigns][github-campaign-tracking]
- [GitHub: Prioritizing alerts using production context][github-production]
- [GitLab: Security dashboards][gitlab-dashboard]
- [GitLab: Vulnerability report][gitlab-report]
- [GitLab: Vulnerability lifecycle and due dates][gitlab-vulnerability]
- [Snyk: Analytics Overview][snyk-overview]
- [Snyk: Remediation reports and SLA Management][snyk-remediation]
- [Snyk: Risk Score][snyk-risk]
- [Snyk: Enterprise guide — manage and remediate issues][snyk-manage]
- [Wiz: Unified Vulnerability Management][wiz-vm]
- [Wiz: Operationalize vulnerability remediation][wiz-remediation]
- [Microsoft Defender for Cloud: Risk prioritization][defender-risk]
- [Microsoft Defender for Cloud: Security explorer and attack paths][defender-attack]
- [Microsoft Defender for Cloud: Review security recommendations][defender-recommendations]
- [Datadog: Runtime Prioritization Engine][datadog-runtime]
- [Datadog: Library Inventory / Runtime SCA][datadog-library]
- [Datadog: Ownership Agent][datadog-owner]

[github-overview]: https://docs.github.com/en/code-security/concepts/security-at-scale/security-overview
[github-metrics]: https://docs.github.com/en/code-security/reference/security-at-scale/overview-dashboard-metrics
[github-campaigns]: https://docs.github.com/en/code-security/concepts/security-at-scale/about-security-campaigns
[github-campaign-tracking]: https://docs.github.com/en/code-security/how-tos/manage-security-alerts/remediate-alerts-at-scale/tracking-security-campaigns
[github-production]: https://docs.github.com/en/code-security/tutorials/secure-your-organization/prioritize-alerts-in-production-code
[gitlab-dashboard]: https://docs.gitlab.com/user/application_security/security_dashboard/
[gitlab-report]: https://docs.gitlab.com/user/application_security/vulnerability_report/
[gitlab-vulnerability]: https://docs.gitlab.com/user/application_security/vulnerabilities/
[snyk-overview]: https://docs.snyk.io/scan-fix-and-prevent/prevent/analytics/overview-tab
[snyk-remediation]: https://docs.snyk.io/scan-fix-and-prevent/prevent/analytics/reports-tab/remediation-reports
[snyk-risk]: https://docs.snyk.io/scan-fix-and-prevent/fix/prioritize-issues-for-fixing/risk-score
[snyk-manage]: https://docs.snyk.io/implementation-guides/enterprise-implementation-guide/manage-and-remediate-issues
[wiz-vm]: https://www.wiz.io/solutions/vulnerability-management
[wiz-remediation]: https://www.wiz.io/blog/operationalize-vulnerability-remediation
[defender-risk]: https://learn.microsoft.com/en-us/azure/defender-for-cloud/risk-prioritization
[defender-attack]: https://learn.microsoft.com/en-us/azure/defender-for-cloud/concept-attack-path
[defender-recommendations]: https://learn.microsoft.com/en-us/azure/defender-for-cloud/review-security-recommendations
[datadog-runtime]: https://docs.datadoghq.com/security/cloud_security_management/triage_and_prioritize/runtime_prioritization_engine/
[datadog-library]: https://docs.datadoghq.com/security/code_security/software_composition_analysis/library_inventory/
[datadog-owner]: https://docs.datadoghq.com/security/cloud_security_management/review_remediate/ownership_agent/
