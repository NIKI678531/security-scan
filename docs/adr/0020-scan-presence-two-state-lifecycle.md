# ADR 0020 — 以扫描中是否出现驱动两态 Finding 生命周期

* Status: Accepted（2026-11-10）
* Related: [ADR 0003](0003-finding-vs-observation-and-immutability.md)、[ADR 0004](0004-fingerprint-versioning.md)、[ADR 0008](0008-job-aware-artifact-contract.md)
* Supersedes: ADR 0017 中的多阶段 Remediation State、Work Item / 合并 / 部署驱动状态和分段响应时间；ADR 0018 中以 Profile / Coverage 可比性作为 Done 前置条件的部分；ADR 0019 全部
* Implementation: [Spec 0008](../specs/0008-scan-presence-two-state-lifecycle.md)
* Partially superseded by: [ADR 0021](0021-source-independent-occurrence-fingerprint-and-series-state.md)（Fingerprint 身份和多 Scan Series 的 Done 判定）

## Context

此前方案把 Finding 拆成 Review State 与 Remediation State，并用 Work Item、PR 归因、合并 / 部署基线、
Qualifying Retest 和不同 Finding 类型的特殊规则推进 `To do → In progress → Verifying → Done`。这要求系统
判断某次修改是否在处理这个问题，也让响应时间被拆成 acknowledge、start 和 remediate 多段。

产品确认不需要判断修改意图或修复归因。SSCC 的事实来源是扫描结果：问题在扫描中出现时仍需处理，后续
扫描不再出现时即视为已经解决。

## Decision

1. **Finding 只有两个当前状态：`to_do` 与 `done`。** 不再设置 `In progress`、`Verifying`、独立 Review State
   或以 Outcome 充当第三种状态。Triage、Priority、Evidence 与例外审批仍可保留为属性和审计事件，但不改变
   两态定义。
2. **状态只由有效扫描中的 Fingerprint 是否出现决定。** 当前有效扫描出现 Fingerprint，状态为 `to_do`；
   ADR 0021 后，不再允许单个 Run 的缺失直接 Done：所有仍 active、曾发现该 Fingerprint 的 Scan Series 都有
   更新且有效的缺失快照后才是 `done`；`done` 后再次出现则回到 `to_do` 并开始新一轮计时。
3. **不做修复归因。** PR、commit、branch、changed files、Work Item、合并、部署、Release Manifest、作者、文本
   或 AI 相似度均不参与状态判断。Evidence 可以作为上下文展示，但不能把 Finding 推进到任一状态。
4. **不设置特殊完成规则。** SAST、Secret、Dependency、DAST 与 AI Review 使用同一条“出现 / 消失”规则；不要求
   DAST 连续两次缺失，也不要求 AI 人工确认后才能 Done。
5. **只保留最小的数据有效性闸门。** 用于判断消失的 Run 必须已完整导入，且 `dq_status` 为 `passed` 或
   `passed_with_warnings`。Missing Artifact、Partial Import、Unsupported Schema、Failed、Not Applicable、Skipped、
   未完成导入、copy / reference Artifact 都不产生“未出现”结论，也不改变 Finding 状态。这是数据完整性要求，
   不是修复归因或 Coverage 比较。
6. **扫描范围只用于避免跨对象误关。** Scan Series 必须声明 Finding 所属的 Application、Repository、Environment
   （适用时）与 scanner / target 范围；Pipeline 和 scanner 来源不进入 Fingerprint，但参与 Series presence 聚合。
   不要求 Source SHA、PR base/head 或修复归因。
7. **响应时间只有一个口径。** 每轮 `response_started_at` 是问题本轮首次出现的时间，`done_at` 是第一条证明其
   消失的有效扫描完成时间，`response_time = done_at - response_started_at`。尚未消失时显示进行中的 Age；再次
   出现时开始新一轮，历史轮次只追加不改写。统计使用 median、P90 与样本数。
8. **例外不伪装成 Done。** False Positive、Risk Accepted、Duplicate、Invalidated 是治理决定；只要有效扫描仍
   出现该 Fingerprint，当前状态仍为 `to_do`。只有扫描中不再出现才是 `done`。
9. **所有状态变化可审计且幂等。** 每次 `to_do ↔ done` 变化记录触发 Run、Fingerprint、旧值、新值、事件时间和
   automation version；同一 Run 重放不得重复创建状态事件或响应周期。

## Consequences

* Owner 与管理页面只展示 `To do / Done` 两个 lane，不再显示 In progress、Verifying、No Work Item、Stalled、
  Completion blockers 或 Correlation Review。
* GitHub 接入只需读取 Actions Run 与 Artifact；不再为了状态管理读取 Pull Request，也不建立自动 Work Item 关联。
* Release Manifest、Scan Profile、Coverage Manifest 和 Fingerprint v2 仍可用于来源展示、去重与数据分析，但不再
  是状态变化的前置条件。
* 该规则有意接受“扫描未检出即完成”的产品口径；可靠性由完整导入和 DQ 闸门保障，不再由修改归因模型保障。

