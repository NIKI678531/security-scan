# Spec 0007 — 基于扫描差异自动关联 GitHub PR

* Status: Superseded before approval（2026-11-10；由 [Spec 0008](0008-scan-presence-two-state-lifecycle.md) 取代）
* PRD: §6.4、§7.7、§9.1、§10.1、§15.5
* ADR: [0019](../adr/0019-automatic-github-remediation-linking.md)
* Supersedes: Spec 0005 中“首期手工 Link work item”的正常路径
* CONTEXT 新词: GitHub Remediation Connector、Comparable PR Scan Pair、Deterministic Remediation Correlation、Ambiguous Remediation Correlation

> 本方案不再实施。产品不判断哪个 PR / commit 修改了某个问题，也不以修复归因推进状态；有效扫描中出现即
> To do、不再出现即 Done。下文仅保留为被否决方案的历史设计记录。

## 问题

Owner 手工粘贴 PR URL，或要求开发人员在 PR / commit 文本中填写 Finding ID，都不是真正自动关联。
系统需要只依据 GitHub 与扫描器已经产生的机器证据，确定哪个 PR 使某个 Fingerprint 从“存在”变成
“不存在”。

## 范围

做：

* 读取 GitHub Actions Run 自带的 PR number、base SHA、head SHA 与 canonical PR URL。
* 为同一 PR 建立 exact merge-base 与 head 的 Comparable PR Scan Pair。
* 比较相同 Scan Profile / Coverage 下的完整 Fingerprint 集合，生成确定性候选修复关联。
* 自动创建 GitHub Remediation Work Item、追加状态事件并推进 In progress。
* 跟踪 PR draft / open / synchronize / merged / closed-unmerged，以及 head / merge SHA。
* 对 Coverage 不可比、Fingerprint 漂移、一对多 PR 或 CD-only Finding fail closed，不自动关联。
* 允许 Security Admin 对历史或歧义数据作追加式 correction，但不作为正常入口。

不做：

* 不要求 title、body、branch、commit 或 PR template 包含 `F-000123`。
* 不根据 changed files、行号、提交时间邻近、作者或 AI 相似度自动改变状态。
* 不创建、修改、评论、审批、合并或关闭 GitHub PR / Issue。
* 不把“PR 扫描中 X 消失”直接当成正式修复完成；Done 规则不变。

## 底层判定模型

对 PR `P`：

```text
B = P 的 exact merge-base SHA
H = P 的 exact head SHA
FB = 同一 Profile 对 B 的完整 Fingerprint 集合
FH = 同一 Profile 对 H 的完整 Fingerprint 集合

candidate_fixed(P) = FB - FH
candidate_introduced(P) = FH - FB
```

Finding X 自动关联 PR P 必须全部满足：

1. GitHub Run 明确归属唯一 PR P，并提供 Repository、PR number、B、H；
2. B 与 H 都有 source Artifact，不是 copy / reference；
3. 两个 Run DQ 都为 `passed` 或 `passed_with_warnings`；
4. Application、Repository、scanner namespace 相同；
5. Scan Profile / ruleset / target scope 相同，或 Registry 明确声明可比较；
6. B 确实是 P 的 merge base，H 等于当次 PR head，不能用“最近成功 Run”代替；
7. X 的 `(fingerprint_version, fingerprint)` 在 `FB` 中存在、在 `FH` 中不存在；
8. 没有疑似由位置 / 写法变化导致的新 Fingerprint 需要 Security/IT 复核；
9. `(repository, pr_number, finding_id, head_sha, profile_version)` 尚未处理，重试幂等。

满足后，系统可以确定：在同一检查条件下，只有 `B → H` 这组 PR 差异使 X 消失。它不依赖人填写编号。

## 方案

### 证据与状态事件

同一数据库事务执行：

```text
insert remediation_correlation(
  kind=deterministic_scan_delta,
  finding_id=X,
  repository_id,
  pr_number,
  base_sha=B,
  head_sha=H,
  base_manifest_id,
  head_manifest_id,
  automation_version
)
upsert remediation_work_item(source=github_scan_delta)
append finding_state_event(trigger=work_item_linked, actor=system)
set_once(work_started_at, pr.created_at)
set remediation_state=in_progress
append audit event finding.work_item_auto_linked
```

如果关联发生时 PR 已 merged，仍按 `work_item_linked → merge_baseline` 的顺序追加事件，不跳过审计历史。

### 数据

新增 `remediation_correlations` 或等价不可变表：

| 字段 | 规则 |
|---|---|
| `finding_id / repository_id / pr_number` | 被关联的 Finding 与 GitHub PR |
| `kind` | `deterministic_scan_delta / manual_correction` |
| `base_sha / head_sha` | 完整 SHA，不接受短 SHA |
| `base_run_id / head_run_id` | 两次源扫描 Run |
| `base_manifest_id / head_manifest_id` | 可比较 Coverage 证据 |
| `fingerprint_version / fingerprint` | X 的身份，不重新计算历史身份 |
| `decision / reason_code` | `linked / incomparable / ambiguous / fingerprint_drift / missing_evidence` |
| `automation_version / created_at` | 算法版本与 UTC 时间 |

`remediation_work_items` 的 GitHub 项保存 repository、PR number、canonical URL、external state、PR created /
updated / merged time、base ref、head SHA、merge commit SHA、author login 与 last synced。GitHub actor 只作审计，
不恢复 SSCC Assignee。

### GitHub 与 CI 契约

现有 `GitHubClient` 增加只读 Pull Requests API。GitHub App 必需权限：
`Metadata: Read + Actions: Read + Pull requests: Read`。

PR Basic workflow 必须提供：

* `repository_id / pr_number / base_sha / head_sha / workflow_run_id / attempt`；
* head 的 source Artifact 与 Coverage Manifest；
* exact base SHA 的同 Profile source Artifact 引用；已有证据可复用，缺失时由 CI workflow 明确执行 base
  scan 并记录 `execution_reason=pr_delta_baseline_missing`；
* scanner / ruleset / target scope 与 Artifact hash。

SSCC 只消费证据，不 dispatch workflow。Webhook 可降低 PR 状态同步延迟，Worker 轮询为兜底。

### Finding 类型边界

| Finding 类型 | 自动关联规则 |
|---|---|
| SAST / Secret / Dependency | base 有 X、PR head 无 X，且 Scan Pair 可比较 → 自动关联 |
| PR 阶段可运行的其他确定性 scanner | 满足同一集合差分规则后可启用 |
| DAST | PR 阶段通常没有同环境扫描，不能用静态 diff 猜；等待 Release Manifest + 同环境复测，再按部署 delta 建 correlation |
| AI Review | 没有稳定确定性 Fingerprint 时只产生 review candidate，不自动推进 In progress |

DAST 若要完全自动定位到单一 PR，必须额外满足：前一 vulnerable release 与后一 fixed release 的 commit
delta 只包含一个可归属 PR，或每个候选 commit 都有同环境确定性扫描证据。否则结果是 ambiguous，不允许
自动选择一个 PR。

### PR 状态驱动

| GitHub / 扫描事实 | SSCC 事件 / 状态 |
|---|---|
| Comparable Pair 证明 X 在 B 有、H 无 | `work_item_linked`；To do → In progress |
| PR 新 commit | 对新 H 重新比较；旧 correlation 保留，新决策追加 |
| 新 H 再次出现 X | `candidate_retest_failed`；保持 In progress，不删除旧证据 |
| PR 合并到登记默认分支 | `merge_baseline`；进入内部 Verifying，等待正式 Qualifying Retest |
| PR 关闭未合并，仍有其他有效 Work Item | 保持 In progress |
| PR 关闭未合并，且没有其他有效 Work Item | `work_item_abandoned`；回 To do |

### 页面

Finding Detail 展示 `Auto-linked from comparable scan delta`、PR、B / H、Profile、base/head Run 与关联理由。
正常路径没有 “Link work item” 操作。不可比较或歧义进入 Correlation Review，显示确定性的 reason code；
只有 Security Admin 可以追加 correction，并必须填写理由。

Run Monitoring 显示 PR delta evidence health：base/head evidence、Coverage relation、GitHub permission、last
sync、ambiguous / missing 数量。同步异常显示状态，不显示 0。

### 安全与误关联边界

* GitHub 全程只读；client 中不得新增写 endpoint。
* title、body、branch、commit message 不作为关联输入，也不解析 Finding ID。
* changed files、代码位置和 AI similarity 只能帮助人工 review，不能触发 In progress。
* 缺少任一 deterministic condition 都 fail closed；不得降级成时间或文本猜测。
* 自动事件与 correction 只追加，不能覆盖 Observation、Finding 或旧 correlation。

## 验收标准

- [ ] 开发人员不填写 Finding ID；同 Profile 的 base 结果有 X、PR head 结果无 X 时，系统自动关联正确 PR 并进入 In progress。
- [ ] PR title、body、branch、commit message 任意修改都不影响关联结果。
- [ ] X 在 base 和 head 都存在时不关联；X 在二者都不存在时不关联。
- [ ] base/head SHA 不精确、Coverage 不可比、DQ 异常、copy/reference、Artifact 缺失时不关联，并返回 reason code。
- [ ] PR head 更新后按新 H 追加判断；重试、webhook、轮询不会重复 Work Item 或起始事件。
- [ ] 一个 PR 使多个 X 消失时分别关联；多个 PR 无法唯一归因时标 ambiguous，不自动选择。
- [ ] merged PR 只产生 merge baseline，不直接 Done；正式复测规则不变。
- [ ] closed-unmerged 且无其他有效任务时回 To do。
- [ ] DAST / AI 没有确定性 PR 级证据时不靠静态 diff 或 AI 猜测推进 In progress。
- [ ] GitHub App 没有写权限；集成测试断言没有写 API 调用。

## 测试策略

* 单元：Fingerprint set diff、exact SHA、profile relation、drift、ambiguity 与幂等键。
* 后端集成：GitHub PR / Run fixture、base Artifact 复用、缺失 evidence、rate limit、事务原子性。
* 生命周期 E2E：To do → scan-delta auto-link → In progress → merged / verifying → Qualifying Retest → Done。
* 浏览器：自动关联证据、Correlation Review、Run health 和 reason code。

## 工单

| # | 工单 | 阻塞于 | 验证方式 |
|---:|---|---|---|
| 1 | 最小闭环：Comparable PR Scan Pair + Fingerprint set diff 领域服务 | ADR 0019、Spec 0006 Coverage contract | 参数化单测 |
| 2 | GitHubClient 只读 PR API + Run / PR / SHA 归属 | 1 | client contract tests |
| 3 | CI base/head Artifact contract 与缺失 base fallback | 1、2 | workflow fixtures |
| 4 | correlation / Work Item / state event 同事务与幂等 | 1–3 | lifecycle E2E |
| 5 | PR synchronize / merged / closed-unmerged 状态驱动 | 4 | integration tests |
| 6 | Finding evidence UI + Correlation Review + health | 4、5 | 前端 + 浏览器 |
| 7 | 历史 dry-run、权限审计、UAT 与回滚 runbook | 1–6 | UAT |

## 未决

| 问题 | 建议 | 决策人 |
|---|---|---|
| PR base 证据缺失时谁补扫 | CI workflow 补扫 exact base SHA；SSCC 只记录与消费，不 dispatch | Platform / Repo Owner |
| DAST 一次 release 含多个 PR | 默认 ambiguous；除非交付流程提供单 PR release 或逐 commit 同环境证据 | Security/IT + Platform |
| AI Finding 自动关联 | 首期不启用；先要求确定性 fingerprint / profile contract | Security/IT |
