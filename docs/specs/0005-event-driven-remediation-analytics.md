# Spec 0005 — 事件驱动整改与 Owner / 管理分析

* Status: Superseded（2026-11-17；生命周期由 [Spec 0009](0009-source-independent-fingerprint-and-series-state.md) 取代，页面、分析、Work Item / Release Manifest、Owner actions / External blockers 与 Measurement confidence 功能由 [Spec 0010](0010-v2-functional-scope-and-page-access.md) 取代且不进入 v2 范围）
* PRD: §6.1、§6.2、§6.4、§6.5、§6.6、§7.7、§10.1、§10.4、§15.4
* ADR: [0017](../adr/0017-event-driven-remediation-tracking.md)
* Research: [Application Owner dashboard benchmark](../research/application-owner-security-dashboard-benchmark.md)
* CONTEXT 新词: Remediation Work Item、Qualifying Retest、Release Manifest、Finding Review State、Remediation State、Remediation Outcome、Reporting window、Net backlog change、Current action、Fix opportunity、Measurement confidence
* Coverage clarification: [Spec 0006](0006-scan-provenance-and-fingerprint.md) proposes the required Scan Profile / Coverage comparison. Before it is approved and implemented, Basic / Deep coverage that cannot be proven comparable must not auto-complete a Finding.
* Work Item supersession: [Spec 0007](0007-automatic-github-remediation-linking.md) replaces the normal manual-link path with deterministic PR base/head scan-delta correlation. PR / commit text does not carry a Finding ID; manual linking remains correction-only.
* Current authority: 本文只保留历史设计。实施不得引用本文新增产品功能；当前页面范围以 Spec 0010、当前状态与 Fingerprint 以 Spec 0009 为准。

## 问题

SSCC 已能导入扫描结果、按 Application 展示 Finding、计算 SLA 并保存证据，但整改进度仍依赖人工点击 Start remediation、Request retest 和 Close。IT Head 只能看到当前快照或固定 30 天进度，不能在自选时间范围内区分风险流入、真实整改、例外、重开、期初存量和期末存量；Owner 页面又把 30 d progress、To do / In progress / Done 与风险快照混在大卡片里，既不能准确汇报本期成绩，也不能说明今天先处理什么、哪里停滞、哪项修复收益最高、数字是否可信。

## 范围

做：

* 把 Security Review 与 Remediation Progress 拆成独立状态轴；保留旧 StatusHistory 供历史回放。
* 第一期允许 Owner / Security Admin 为 Finding 关联一个或多个外部 Remediation Work Item；SSCC 不创建外部任务。
* 导入 CD `release-manifest.json`，以合并 / 部署事实和 Qualifying Retest 自动推进 In progress、Verifying、Done、Reopened。
* SAST / Secret / Dependency 一次合格缺失、DAST 同环境连续两次合格缺失自动 Remediated；AI Review 保持人工确认或确定性证据。
* Overview 增加 HKT Reporting window、上一等长周期比较、Application performance、热点、响应时间和 Measurement confidence。
* Applications 改为 Owner 组合工作面：本期成绩优先，随后是趋势、当前行动 / 外部阻塞、紧凑 Application 列表和 Fix opportunities；单 Application lane 下沉详情。
* Application Detail 的 lane 改为 Remediation State 投影；Done Outcome 分开呈现与统计。
* `/findings` 保留路由但产品名称改为 Run Monitoring / 扫描运行，Owner 从数据可信度告警钻取。
* 按 ADR 0017 发送并去重 Teams / Email / digest 通知。

不做：

* 不创建、修改或关闭 GitHub Issue / PR / Jira ticket；不恢复 SSCC Assignee。
* 本期不实现 GitHub PR / Issue 自动发现 connector，不接 Jira API；只保存用户提供的 HTTPS 引用。
* 不用 commit 时间、Run 时间或“没有 Artifact”猜测部署或复测通过。
* 不让 AI 改 Business Priority、Review / Remediation State、例外决定或 SLA。
* 不要求 Owner 为旧 Finding 批量补录 Work Item。

## 方案

### 数据

#### Finding 当前投影

`findings` 增加：

| 字段 | 类型 / 值 | 规则 |
|---|---|---|
| `review_state` | `untriaged / confirmed / exception_pending / excepted` | Security Review 轴；例外详情仍以 `exception_*` 为真相源 |
| `remediation_state` | `to_do / in_progress / verifying / done` | lane 真相源；只由领域服务推进 |
| `remediation_outcome` | nullable：`remediated / false_positive / risk_accepted / duplicate / invalidated` | 非 Done 必须 null；只有 `remediated` 计完成量 |
| `work_started_at` | UTC nullable | 第一个有效 Work Item 关联时间；不可因打开页面而填写 |
| `verification_started_at` | UTC nullable | 默认分支合并或适用 Release Manifest 的基线时间 |
| `remediated_at` | UTC nullable | 自动复测或获准的 AI 人工确认时间 |
| `qualifying_pass_count` | integer default 0 | 仅 DAST 使用；有效失败重置，DQ 异常不增加也不重置 |
| `measurement_confidence` | `measured / estimated / not_measured` | 当前周期关键时间的最低置信度 |
| `automation_version` | string | 产生当前自动投影的规则版本 |

保留旧 `status`、`closed_at`、`ready_for_retest_*` 兼容读取一个发布周期；新 UI 和新统计不得再用旧 `status` 判 lane。迁移完成后是否删除旧列另开 ADR，不在本 spec 内完成。

#### 追加式状态事件

新增 `finding_state_events`：

| 字段 | 内容 |
|---|---|
| `finding_id` | Finding |
| `axis` | `review / remediation / outcome` |
| `from_value / to_value` | 变化前后值 |
| `trigger` | `ingested / work_item_linked / merge_baseline / release_manifest / retest_passed / retest_failed / exception_decided / exception_expired / reobserved / migrated` |
| `source_type / source_id / source_uri` | Work Item、Run、Artifact、Exception 或迁移批次 |
| `actor / actor_oid` | 用户或 `system` |
| `automation_version` | 规则版本 |
| `request_id / created_at` | 追踪字段 |

该表只追加，加入 ADR 0005 的数据库防改写 trigger 与 hash-chain 审计。每次投影变化与事件插入在同一事务；重复处理同一 source 使用唯一去重键，不重复推进。

#### Remediation Work Item

新增 `remediation_work_items`：`finding_id`、`provider`（首期 `github / jira / other`）、`external_key`、`uri`、`title`（可选纯文本）、`linked_at`、`linked_by(_oid)`、`source=manual`、`supersedes_id`（纠错时追加新引用）。

* URI 必须 HTTPS；拒绝凭据、fragment 中的 token 与非登记 host（允许 host 由 Registry 配置）。
* 同一 Finding + provider + external key 唯一；错误引用不删除，追加 superseding 引用并写审计。
* 第一条有效引用记录 `work_started_at` 并推进到 In progress；后续引用不重置 SLA 或响应计时。

#### Release Manifest

Registry 的 Artifact contract 新增 `release_manifest` 类型，解析 `release-manifest.json`：

```json
{
  "schema_version": "1",
  "application_id": "datafabric2",
  "environment": "uat",
  "source_sha": "40-hex-sha",
  "image_tag": "2.4.1",
  "deployed_at": "2026-11-06T00:00:00Z",
  "workflow_run_id": 123456789
}
```

所有字段必填；Application / Environment / Run 必须能映射 Registry，SHA 必须为 40 位十六进制，时间库存 UTC。Schema 不支持或映射失败时 Artifact / Run 进入 DQ 异常，不产生部署基线。

新增 `release_manifests`，关联 `artifact_id`、`scan_run_id`、Application、Environment，并保存上述语义字段与原件 SHA-256。原件仍在 blobstore，不以数据库行替代。

### 自动状态机

1. 新 Finding：Review=`untriaged`，Remediation=`to_do`，Outcome=null。
2. Security/IT Triage：Review=`confirmed`；不改变 Remediation State。
3. 首次有效 Work Item：记录 `work_started_at`，Remediation=`in_progress`；即使 Review 仍 untriaged 也允许。
4. SAST / Secret / Dependency：Work Item 关联的修复 commit 合入登记默认分支后，记录 merge baseline 并进入 `verifying`。第一期没有只读 GitHub connector时，Owner 以 PR / commit Evidence 建立候选 SHA；只有后续默认分支 Run 的 `head_sha` 包含该候选或明确等于部署基线才可验证。
5. DAST：同 Environment Release Manifest 的 `source_sha` 对应修复候选后进入 `verifying`。
6. Qualifying Retest：发生在 baseline 之后；Run DQ 正常；Scanner、Repository、Branch / Environment 匹配；该 Run 的 scanners 确实执行并产出契约 Artifact。
7. 有相同 Fingerprint：追加 failed scanner-retest Evidence，pass count 归零，自动进入 `in_progress`，即时通知。
8. 无相同 Fingerprint：SAST / Secret / Dependency 一次即 Done / Remediated；DAST pass count +1，连续两次后 Done / Remediated。DQ 异常、Skipped、Not Applicable 不改变 count 或状态。
9. AI Review：只有 Security/IT manual verification passed，或映射到确定性 scanner 的 Qualifying Retest，才 Done / Remediated。
10. Done 后同 Fingerprint 再出现：清除 Remediated outcome 与验证计数，进入 To do，Review 保持 confirmed（生效例外到期按例外规则处理），写 Reopened 通知。
11. 生效例外：Remediation=`done`，Outcome 为具体例外；Risk Accepted 到期自动回 Review=`confirmed`、Remediation=`to_do`、Outcome=null。

### 历史迁移

一次性 CLI `python -m sscc.worker migrate-remediation-state [--apply]`，默认 dry-run：

| 旧状态 | 新 Review | 新 Remediation / Outcome |
|---|---|---|
| `new / reopened` | `untriaged`（有 triage 历史则 confirmed） | `to_do` |
| `triage` | `confirmed` | `to_do` |
| `in_remediation / assigned legacy` | `confirmed` | `in_progress` |
| `ready_for_retest` | `confirmed` | `verifying` |
| `closed` | `confirmed` | `done / remediated` |
| 四类例外 | `excepted` | `done / 对应 outcome` |

* 可由旧 transition / Evidence 确认的时间标 `estimated`；不存在证据的时间保持 null、标 `not_measured`。
* 不修改旧 StatusHistory、Evidence、Observation 或审计事件；迁移追加 `finding_state_events` 与审计。
* dry-run 输出各映射数量、冲突与 Not measured 数；重复 apply 为零变化。

### API

| 方法 / 路径 | 角色 | 请求 / 响应 | 错误与审计 |
|---|---|---|---|
| `POST /api/findings/{id}/work-items` | Owner own app / Admin | `row_version, provider, uri, external_key?, title?`；返回 Finding Detail | 404 越权；409 并发；422 host / URI / 重复；`finding.work_item_linked` |
| `POST /api/findings/{id}/work-items/{wid}/supersede` | Owner own app / Admin | 原因 + 新引用；不删除旧引用 | confirm + reason；`finding.work_item_superseded` |
| `GET /api/overview/remediation` | 可见范围 | `application_id*、date_from、date_to、compare_previous` | HKT；倒置 / > 366 天为 422；导出同口径 |
| `GET /api/overview/hotspots` | 可见范围 | 同窗口 + `dimension、limit<=20` | 返回 count、趋势、drilldown query、confidence |
| `GET /api/applications/remediation-dashboard` | Owner own apps / Admin / Auditor 可见范围 | `application_id*、preset=today\|week\|month\|custom、date_from、date_to、granularity=day\|week\|month、compare_previous` | 默认 HKT month-to-date；返回 period、comparison、confidence、risk flow、trend、current actions、external blockers、applications、fix opportunities；倒置 / > 366 天 422 |
| `GET /api/applications/remediation-board` | 可见范围 | 现有筛选 + `date_from/date_to` 仅控制窗口标签与钻取，不隐藏期末 Open | 返回 Review / Remediation / Outcome、Work Item、confidence |
| `GET /api/findings/{id}` | 可见范围 | 扩展双状态、Outcome、events、work items、completion blockers | 越权仍 404 |

移除前端对 Start remediation、Request retest、Close 的依赖；旧写 API 保留一个发布周期并返回 deprecation metadata，自动迁移稳定后另开删除 spec。False Positive、Risk Accepted、Duplicate、Invalidated、Triage、Priority、Merge / Split 仍使用现有显式确认与 RBAC。

### Overview 页面

URL：`/?within_days=30` 为默认；预设 `7 / 30 / 90`，自定义使用 `date_from=YYYY-MM-DD&date_to=YYYY-MM-DD` 并清除 `within_days`。`compare_previous=true` 比较紧邻的上一等长 HKT 区间。

| 模块 | 内容 | 操作 |
|---|---|---|
| Header | Application scope、时间预设 / 自定义、上一周期比较、同步徽标 | URL 真相源、前进后退可恢复 |
| Risk flow KPI | New、Remediated、Reopened、Carried in、Open at end、Overdue、SLA met | 数量、比率、差值；点击钻取 |
| Application performance | Owner 组合、流入 / 完成 / 期末存量、MTTA / start / MTTR median 与 P90、SLA met、confidence | 排序和 Application 钻取；双 Owner 不重复 |
| Hotspots | dimension 切换和 Top 10；severity 只用 severity 色 | 点击进入同窗口 Finding 集合 |
| Advisory insights | 有证据链接的根因聚类与建议顺序；未配置 AI 时显示确定性 Top pattern | 只读，不出现 Apply 按钮 |
| Run health | required workflow 最新 health + 当前窗口异常 | DQ 状态优先于数字 |

所有模块覆盖 design system 六态。`estimated` 显示标签；`not_measured` 显示 `— / Not measured`，永不补 0。响应时间显示 median、P90、样本数；样本数 0 时比率与时长为 null。

### Applications Owner dashboard

#### 时间与比较

* 默认 `preset=month`，范围为当前 HKT 日历月月初至当前时刻；`today`、`week` 分别使用 HKT 当日与周一至当前时刻；`custom` 必须提供起止。
* 当前未完成周期比较上一周期的相同进度：今日对昨日相同时间、本周对上周相同星期 / 时间、本月对上月相同日期 / 时间；完整历史周期比较前一个完整周期；自定义比较紧邻等长区间。
* `granularity` 只控制趋势聚合；Period outcome、comparison、trend 随 Reporting window 变化。Current exposure、Owner actions、External blockers、Top 5 与 workflow trust 永远查询当前投影，不随历史窗口回放。
* 所有筛选写 URL。HKT 周从周一开始；库存 UTC。期末 Open 不因 date filter 被隐藏。

#### Period outcome 与趋势

| 字段 | 定义 |
|---|---|
| `new` | `first_seen_at` 在窗口内的 distinct Finding |
| `remediated` | `remediation_outcome=remediated` 且 `remediated_at` 在窗口内；例外 Outcome 不计入 |
| `reopened` | 窗口内发生 `reobserved / reopened` 事件的 distinct Finding |
| `carried_in` | 窗口开始时仍 Open |
| `open_at_end` | 窗口结束时仍 Open |
| `net_backlog_change` | `open_at_end - carried_in`；显示正负号，不命名为完成率 |
| `new_cohort_remediated` | `new` 集合中截至窗口结束已 Remediated 的数量 / `new` 总数 |
| `other_outcomes` | 窗口内 False positive / Risk accepted / Duplicate / Invalidated 的 distinct Finding，汇总后可展开 |

趋势返回按 `granularity` 对齐的 New / Remediated 柱形、Open backlog 点和 Reopened 标记；每个 bucket 带 HKT 起止与 confidence。不得显示 `Remediated ÷ New` 的“完成率”。

#### Current action 与责任边界

* `owner_actions` 的确定性顺序为：逾期 Critical / High → Critical / High 未开始 → Retest failed / Reopened → Due soon → No Work Item / Stalled；同级按 Business Priority、逾期天数、Scanner Severity、Age。每项返回 `reason_code`、纯文本 `why_prioritized` 与 Finding drilldown query。
* `no_work_item`：Critical / High 超过 acknowledgement deadline 仍无有效 Work Item；Medium / Low 仅在 Due soon / Overdue 时触发。
* `stalled`：In progress 连续 `SSCC_REMEDIATION_STALLED_BUSINESS_DAYS`（默认 5）个香港工作日没有新的 Work Item、commit、deployment 或 retest Evidence。
* `external_blockers`：待 Security/IT Triage、待例外审批、DQ / 同步异常；不得进入 Owner 绩效。Risk Acceptance 即将到期 / 已到期和待处理例外显示；有效稳定例外不占行动区。
* Dashboard 先显示行动计数，再显示跨全部可见 Application 的 Top 5。通知发送 / 升级状态只在 Finding Timeline / Audit 显示。

#### Applications 紧凑列表与 Fix opportunities

* 行固定为 `Application｜New｜Remediated｜Net change｜Open｜Critical/High｜Overdue/Due soon｜最高行动信号｜数据可信度`；点击数字进入同窗口 / 条件的 Finding 集合，点击名称进入 Application Detail。
* 数据异常 Application 单独置顶分组；其余按 Current action 的最高规则、数量和 tie-breaker 排序，不返回或显示名次。双 Owner Application 只计一次，不按人数分摊；每位共同 Owner 看到相同结果。
* 跨应用 Top 3 Fix opportunity 与单应用完整列表使用确定性维度：Component / dependency、Rule、CWE、Repository、File path。返回关联 Open 数、最高 Priority、最早 Due、涉及 Application / Environment、Work Item / Fix evidence、排序理由和 drilldown query。
* 默认文案是“关联 N 个 Open Findings”；只有同一依赖 / 基础镜像 / 明确共同修复证据时，响应才可设置 `estimated_fix_coverage` 并显示“预计可处理 N 个”。

#### Measurement confidence

* 全部指标均 Measured 时页头显示一次 `Measured`；任一指标 Estimated / Not measured 时在该指标旁单独返回并显示 confidence。
* required workflow health、最新 DQ、同步新鲜度形成独立 trust 摘要。DQ 非 passed / passed_with_warnings 时按 count-or-status 显示状态，禁止返回伪 0。

### Application Detail、Finding Detail 与 Run Monitoring

* Application Detail 顺序固定：Period & trust → Period outcome & trend → Current action → Remediation pipeline → Current exposure → Fix opportunities → Workflow coverage；People、Repositories、Policy、Recent activity 置于其后。
* Remediation pipeline 显示 To do → In progress → Verifying → Remediated，并把 Other outcomes 作为独立分支；每阶段显示最长停留、Due soon、Overdue、Stalled。卡片显示 Review State、Remediation State、Outcome、Work Item key、Priority、SLA、completion blockers；无手工状态按钮或拖拽。
* Current exposure 显示 Open Critical / High / Medium、SLA 与 Age buckets `0–7 / 8–30 / 31–90 / >90 days`，始终表示现在。
* Finding Detail 新增 Work & evidence Tab，首期提供 “Link work item”；显示 merge / deployment baseline、Qualifying Retest 序列和事件来源。Completion blockers 是只读解释；任何自动变化后通过查询失效刷新，409 仍要求重新加载。
* 导航与页面标题使用 Run Monitoring / 扫描运行；保留 `/findings`、`/findings/runs/:id` 与 `page=scan_runs`。页面只展示 Application → required workflow → Runs 与 Artifact / Import / DQ；不展示 Owner 绩效或整改队列。

### 通知与升级

| 事件 | 渠道 / 时机 | 收件人 |
|---|---|---|
| New Critical / High | Teams + Email 即时 | Owners + Security/IT |
| Retest failed / Reopened / Overdue | Teams + Email 即时 | Owners + Security/IT；逾期按 SLA 加 escalation contact |
| Due soon | 每 Finding / 到期日每日最多一次 | Owners；必要时 Security/IT |
| New Medium / Low | 09:00 HKT daily digest | Owners |
| Work Item linked | 站内记录；不发无价值“已响应”邮件 | Audit / Timeline |

去重键包含事件、Finding、收件人和窗口 / Run。Teams / Email 正文必须含 Finding URL、Work Item URL、Priority、Due 和触发事实；不得包含 secret 或未脱敏 scanner evidence。本地 LogProvider 仍不外发。

### Advisory insights

第一期必须先有确定性聚合：Top Finding type、Rule、CWE、Component、File path、Environment 与 Priority。可选 AI narrative 只能消费这些聚合及脱敏标题，输出每条 insight 的底层 drilldown query；失败、未配置或预算耗尽时回退确定性聚合。AI 输出不进入 Finding 事实字段，不参与自动状态或 SLA。

## 验收标准

1. Review 与 Remediation 可独立变化；未 Triage Finding 关联 Work Item 后进入 In progress，但 Review 仍 Untriaged。
2. Work Item URI / host / 唯一性 / supersede / RBAC / row version 正确；SSCC 不调用外部写 API。
3. 每次状态变化有唯一追加式 `finding_state_events`、审计 actor、trigger、source 与 automation version；重放不重复。
4. Release Manifest 正确解析并内容寻址；缺字段、错误 SHA、未知 Application / Environment 使 Run DQ 异常且不推进状态。
5. SAST / Secret / Dependency 只在 baseline 后一次匹配扫描缺失 Fingerprint时自动 Remediated；错误 scanner / repo / branch 不得通过。
6. DAST 只在同 Environment baseline 后连续两次有效缺失时 Remediated；中间有效失败归零，DQ 异常不增加也不归零。
7. 复测失败自动回 In progress、保留 failed Evidence 并即时通知；Done 后重现自动 To do / Reopened。
8. AI Review 不因单次“未出现”自动完成；需 Security manual verification 或确定性 scanner 映射证据。
9. 例外视觉上进入 Done，但 Outcome 分开；Risk Accepted 到期回 To do；任何例外不计 Remediated / MTTR completion。
10. 迁移 dry-run 不落库；apply 不改旧历史，映射与 confidence 正确，重复执行零变化。
11. Overview 默认 30 天，7 / 90 / 自定义与上一等长周期 HKT 边界正确；URL 可分享和前进后退。
12. New、Remediated、Reopened、Carried in、Open at end 的集合定义互不混淆；期末 Open 不因 date filter 被隐藏。
13. MTTA / start / MTTR median、P90、样本数、SLA met 和 Owner 组合归属正确；双 Owner 不重复，Not measured 不显示 0。
14. Hotspot Top N 与 drilldown 集合一致；AI 或配置失败时显示确定性聚合且不改变业务字段。
15. Applications 默认 HKT month-to-date，today / week / month / custom、上一相同进度或等长周期比较、day / week / month 趋势聚合正确；Period outcome 随窗口变化，当前行动、当前暴露和 trust 始终表示现在。
16. Applications 按 Period outcome → trend → Current action → compact applications → Fix opportunities 排列；New、Remediated、Net change、Open at end、new cohort 与 Other outcomes 集合互不混淆。
17. Owner actions / External blockers 责任边界、Top 5 排序、No Work Item、5 HK business-day Stalled、Risk Acceptance 到期信号与 `why_prioritized` 正确且可钻取。
18. 数据异常 Application 单独分组，正常应用按关注程度排序但无排名；双 Owner Application 只计一次，两个 Owner 看到相同结果。
19. Fix opportunity 的关联数与 drilldown 一致；无共同修复证据时不得声称可关闭 N 项。AI 或配置失败时仍显示确定性聚类。
20. Application Detail lane total 与 Remediation State 一致，无拖拽 / Start / Retest / Close 控件；Finding Detail 显示完整自动事件链与 blockers。
21. `/findings` 的导航、标题与面包屑显示 Run Monitoring / 扫描运行；既有路由、Saved View 与深链兼容，Owner trust 告警可钻取异常 Run。
22. 通知即时 / digest / 去重 / escalation 正确；正文链接齐全且不泄露 scanner 敏感文本，发送状态只进 Timeline / Audit。
23. out-of-scope Overview、Dashboard、Finding、Work Item、事件和导出均不泄漏，详情返回 404；Auditor 无写权限。
24. 所有新数据区块覆盖 loading、empty、error、out-of-scope、DQ blocked、not available 六态；1440、1280、719、390 宽度无页面级横向溢出。
25. Owner 在 30 秒内不打开单条 Run 即可回答：所选周期流入 / 真实整改 / 净变化、当前 Top 5 及理由、停滞位置、最高收益 Fix opportunity、数据是否可信。

## 测试策略

* 后端：状态自动机属性测试、每 Finding type 的 qualifying / non-qualifying Run、DAST 连续计数、DQ fail-closed、例外到期、重开、事件幂等、迁移、RBAC、时间窗口和分位数。
* Parser：Release Manifest schema / mapping / 原件 SHA、错误 fixture 与重放。
* 前端：URL 时间筛选与粒度、六态、Outcome / confidence、Owner actions / External blockers、Application 紧凑行、Fix opportunities、Work Item 表单、Application Detail lane 与 drilldown。
* 通知：即时 / digest / dedupe / retry / escalation，LogProvider 与 LiveProvider 契约测试。
* 浏览器：四个目标宽度；IT Head Overview；Owner month-to-date → Top 5 → prefiltered Finding → GitHub；Application Detail link → verifying → failed / done；Security Review / exception；Run Monitoring 兼容深链。

## 工单

| # | 工单 | 阻塞于 | 验证方式 |
|---|---|---|---|
| 1 | 最小闭环：双状态字段 / 事件、手工 Work Item、SAST baseline 后一次合格复测自动 Done | — | 后端迁移 + API + e2e 测试 |
| 2 | Finding Detail Work Item / 双状态 / 自动 Timeline，移除手工整改状态控件 | 1 | 前端测试 + 浏览器 |
| 3 | Release Manifest parser / contract / DQ 与部署基线 | 1 | Parser fixtures + 重放测试 |
| 4 | DAST 同环境连续两次、AI 人工确认、例外 Outcome 与重开 | 1、3 | 状态机集成测试 |
| 5 | Application Detail lane 改用 Remediation State 与 Outcome | 1、4 | API / 前端 / 浏览器 |
| 6 | Reporting window 与 Application performance API | 1 | 查询、HKT、分位数、RBAC 测试 |
| 7 | Overview Risk flow、performance、时间筛选和上一周期 | 6 | 前端测试 + 浏览器 |
| 8 | Hotspots 与 fail-safe advisory insights | 6 | 聚合 / drilldown / fallback 测试 |
| 9 | Owner remediation dashboard API：MTD / today / week / custom、比较、趋势、Current action、紧凑行、confidence | 1、5、6、8 | 查询 / RBAC / API contract 测试 |
| 10 | Applications Owner UI：成绩优先、Top 5、External blockers、应用列表、跨应用 Fix opportunities | 9 | 前端测试 + 30 秒浏览器验收 |
| 11 | Application Detail：pipeline、当前暴露、Fix opportunities、Workflow trust | 5、8、9 | 前端测试 + 浏览器 |
| 12 | Run Monitoring 导航 / 标题 / 面包屑改名并保持路由、Saved View、深链兼容 | 10 | 路由测试 + 浏览器 |
| 13 | 通知矩阵、去重、digest 与 escalation | 1、4 | provider / worker 集成测试 |
| 14 | 历史迁移 CLI、confidence、兼容期与文档 | 1–13 | dry-run / apply / 全量验证 |

## 未决

无产品决策未决。实施依赖：目标 CD workflow 必须先按本 spec 发布 `release-manifest.json`；spec 批准前不写代码。
