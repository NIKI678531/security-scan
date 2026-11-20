# Spec 0008 — 扫描出现 / 消失驱动的两态 Finding 生命周期

* Status: Approved（2026-11-10；产品口径已确认）
* PRD: §3、§5.4、§6.1、§6.4–§6.6、§7.7、§10.1、§10.3、§16.5
* ADR: [0020](../adr/0020-scan-presence-two-state-lifecycle.md)
* Supersedes: Spec 0005 的整改状态机、Work Item / Release Manifest 驱动状态与分段响应指标；Spec 0006 的 Coverage-aware retest；Spec 0007 全部
* CONTEXT: Finding State、Response cycle、Response time
* Fingerprint: [Fingerprint 生成规则](../fingerprint-generation-rules.md)
* Partially superseded by: [Spec 0009](0009-source-independent-fingerprint-and-series-state.md)（单一三元组 Fingerprint、Scan Series 聚合状态与乱序纠错）

## 问题

现有设计需要判断某个 PR / commit 是否在修复某个 Finding，再经过 In progress、Verifying 和 Qualifying Retest
才能 Done。产品不需要修复意图和修改归因，只需要忠实反映扫描事实，并用“出现到消失”衡量响应时间。

## 范围

做：

* Finding 当前状态只保留 `to_do`、`done`。
* 有效扫描出现 Fingerprint 时设为 `to_do`，后续有效扫描不再出现时设为 `done`，再次出现时重新 `to_do`。
* 对每轮出现 / 消失保存追加式 Response cycle，并计算唯一的 Response time。
* Applications 与 Application Detail 只显示 To do / Done；Overview 只显示统一的 Response time median / P90。
* 保留完整导入、DQ、Application / Repository / Environment / scanner 范围检查，防止把缺数据当作消失。

不做：

* 不判断哪个 PR、commit、branch、Work Item、合并或部署修复了问题。
* 不以 Source SHA、PR base/head、Scan Profile、Coverage Manifest、Release Manifest 或 changed files 推进状态。
* 不保留 In progress、Verifying、Review State、Completion blockers、No Work Item、Stalled 或 Correlation Review。
* 不为 DAST、AI Review 或其他 Finding 类型设置不同的 Done 规则。
* 不手工拖动或直接编辑状态；不写 GitHub。

## 方案

### 状态判定

一次 Run 可以参与状态判定，当且仅当：

1. Run 已完成，source Artifact 已完整解析并提交 Observation；
2. `dq_status ∈ {passed, passed_with_warnings}`；
3. Run 的声明范围能够定位到 Application、Repository、适用的 Environment 与 scanner；
4. Run 不是 Not Applicable / Skipped，Artifact 不是 copy / reference。

以下单 Run 集合差分是 2026-11-10 的原方案；Spec 0009 后由多 Scan Series Binding 聚合取代，不能再由任意一个
Run 的缺失直接 Done。对有效 Run `R`，原方案令 `scope(R)` 为上述最小扫描范围，`F(R)` 为完整导入的 Fingerprint 集合：

```text
for fingerprint in F(R):
    state = to_do

for tracked finding in scope(R) where fingerprint not in F(R):
    state = done
```

规则：

* 第一次出现：创建 Finding、`to_do` 状态事件和 Response cycle。
* 连续出现：保持 `to_do`，只追加 Observation，不重置计时。
* 第一次有效缺失：记录 `done`，以该 Run 的 `completed_at` 结束本轮计时。
* Done 后再次出现：记录 `to_do` / reappeared，使用本次 Observation 时间开始新一轮。
* 连续缺失：保持 `done`，不重复事件。
* DQ 异常或范围未知：不执行集合差分，不改变状态，也不结束计时。

状态事件以 `(finding_id, run_id, target_state, response_cycle_no)` 幂等。Run 重放只可补齐遗漏事实，不能制造
重复轮次。

### 数据

`findings` 当前投影：

| 字段 | 规则 |
|---|---|
| `state` | `to_do / done`；唯一当前生命周期状态 |
| `response_started_at` | 当前轮首次出现时间；Done 后再次出现时更新 |
| `done_at` | 当前轮首次有效缺失 Run 的 `completed_at`；To do 时为空 |
| `last_seen_at` | 最近一次出现该 Fingerprint 的 Observation 时间 |
| `last_evaluated_run_id` | 最近一次成功参与出现 / 消失判定的 Run |

新增或复用只追加 `finding_response_cycles`：`finding_id`、`cycle_no`、`started_at`、`done_at`、
`start_run_id`、`done_run_id`、`response_seconds`。旧 `status_history`、Work Item、Correlation、Review / Remediation
字段不改写；迁移后只作历史兼容，不再作为当前真相源。

例外、Priority、Evidence、Merge / Split 与 Observation Correction 保持独立表。例外不暂停 Response cycle，也不
改变 `state`。

### 指标与 SLA

* `Response time = done_at - response_started_at`；只统计已 Done 的 Response cycle，返回 median、P90、样本数。
* 未 Done 的 cycle 显示 `Age = now - response_started_at`，不以 0 进入 Response time。
* SLA 只保留从本轮出现开始到 Done 的一条时钟；按 Business Priority 计算到期日。
* New = 窗口内首次出现的 Finding；Done = 窗口内结束的 cycle；Reappeared = 窗口内 Done 后再次出现；
  To do at end = 窗口结束仍为 `to_do`。
* 两位共同 Owner 的 Application 仍只计一次；组合汇总先累加分子分母，Response time 汇总使用底层 cycle，
  不平均各 Application 的 P90。

### API 与页面

* Finding API 返回 `state`、当前 cycle 起止、Response time / Age、状态依据 Run；不返回可写状态操作。
* Applications / Application Detail 只有 To do 与 Done 两个 lane；按 Priority、SLA、Age 排序，支持独立分页。
* Finding Detail 头部只显示 To do / Done；Status basis 显示最近出现 Run或首次证明消失的 Run。PR、commit、部署、
  备注仍可作为 Evidence 展示，但明确标记为“不影响状态”。
* Overview / Application performance 只显示 Response time median / P90 / sample count，不显示 Time to acknowledge、
  Time to start remediation 或独立 MTTR。
* 筛选只使用 `state=to_do|done`；例外与 Priority 是独立筛选。

### 通知

* 新出现 / 再次出现、Due soon、Overdue、Done 产生通知并按 Finding、cycle、收件人、窗口去重。
* 不再产生 Work Item linked、retest failed、merge baseline、verifying 或 stalled 通知。
* DQ / 同步异常仍按数据质量事件通知，但不得触发 Done。

## 验收标准

- [ ] 新 Fingerprint 在首个有效 Run 中出现后状态为 To do，并开始一个 Response cycle。
- [ ] 同一范围的下一个有效 Run 仍出现该 Fingerprint时保持 To do，cycle 起点不变。
- [ ] 同一范围的下一个有效 Run 不再出现该 Fingerprint时自动 Done，`done_at` 取该 Run 的完成时间。
- [ ] Done 后再次出现自动回 To do 并开始新 cycle；旧 cycle 保持不可变。
- [ ] SAST、Secret、Dependency、DAST、AI Review 使用完全相同的出现 / 消失规则。
- [ ] PR、commit、Work Item、changed files、合并、部署、Profile 与 Coverage 的任何变化都不会单独改变状态。
- [ ] Missing Artifact、Partial Import、Unsupported Schema、Failed、Not Applicable、Skipped、未完成导入、copy / reference 不会使 Finding Done。
- [ ] 不同 Application、Repository、Environment 或 scanner 的空结果不会关闭不属于其范围的 Finding。
- [ ] Response time 精确等于本轮首次出现到首次有效缺失 Run 完成时间；To do 只显示 Age，不记 0。
- [ ] Applications 与 Application Detail 只出现 To do / Done 两个 lane；没有 In progress、Verifying、手工状态操作或拖拽。
- [ ] 例外审批不会把仍被扫描到的问题标成 Done，也不会暂停 Response cycle。
- [ ] 同一 Run 重放、Worker 重试和并发导入不产生重复状态事件或 cycle。
- [ ] 所有状态事件可追溯触发 Run、Fingerprint、旧状态、新状态和 automation version。
- [ ] DQ 异常在页面显示状态而不是 0，且 Response time 样本数不增加。

## 测试策略

* 后端：按 Finding 类型参数化 presence / absence / reappearance；范围隔离；DQ 全状态；重放、并发与幂等；
  cycle median / P90 / SLA。
* Parser / ingestion：空但完整的 source Artifact 与 Missing / Partial / copy / reference fixture 分开验证。
* 前端：两 lane、状态筛选、Status basis、Response time / Age、DQ blocked 六态。
* 浏览器：To do → Done → To do 完整链；在 PR / Work Item / Evidence 变化时确认状态不变。

## 工单

| # | 工单 | 阻塞于 | 验证方式 |
|---:|---|---|---|
| 1 | 最小闭环：有效 Run 的范围集合差分、两态事件与 Response cycle | — | 后端属性测试 + ingestion E2E |
| 2 | 旧状态字段兼容迁移与幂等回放 | 1 | dry-run / apply / repeat 测试 |
| 3 | Finding API、Status basis 与 Response time / Age | 1、2 | API / RBAC 测试 |
| 4 | Applications / Application Detail 两 lane 与筛选 | 3 | 前端测试 + 浏览器 |
| 5 | Overview / Owner 指标改用单一 Response time | 3 | 查询、分位数、窗口测试 |
| 6 | 通知、审计、Runbook 与旧功能退役 | 1–5 | 集成测试 + UAT |

## 未决

无产品口径未决。Fingerprint 与 Done 的最新目标规则以 Spec 0009 为准；不得重新引入修复归因或多阶段状态。

