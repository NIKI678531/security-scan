# Spec 0006 — CI / CD 扫描来源、覆盖与 Fingerprint

* Status: Draft（Coverage-aware retest 由 Spec 0008 取代；Fingerprint 与多 Series 状态由 [Spec 0009](0009-source-independent-fingerprint-and-series-state.md) 取代）
* PRD: §4、§7.3、§7.5、§7.7、§10.1
* ADR: [0018](../adr/0018-scan-provenance-and-coverage-aware-retest.md)
* Standard: [CI / CD 扫描分层、指纹与状态判定标准](../scan-classification-and-fingerprint.md)
* Current v1 algorithm: [Fingerprint 生成规则](../fingerprint-generation-rules.md)
* CONTEXT 新词: Scan Tier、Scan Stage、Scan Profile、Coverage Manifest、Comparable Scan、Source Artifact
* Lifecycle note: 本文只保留 Scan Tier / Stage、source / copy provenance 与 Coverage Manifest 的历史设计参考；当前 Fingerprint 和状态算法以 Spec 0009 为准。

## 问题

CD 当前会再次 dispatch CI，导致同一发布候选可能重复执行 Basic Scan；虽然 SSCC 已不解析 CD 的静态
copy，系统仍没有机器可核验的 Source SHA / Scan Profile 关系，也无法证明一次“未再发现”覆盖了原 Finding。

## 范围

做：

* 为 Run / Artifact / Observation 建立 Basic / Deep、Stage、Result Scope、source/copy/reference provenance。
* 定义 Coverage Manifest、Scan Profile 与 profile compatibility。
* 将 Fingerprint 升级到 `v2`，明确 scanner namespace 与跨 scanner 规则。
* 让 CD 解析并引用 exact Source SHA 的既有 Basic source Artifact；缺失时显式 fallback。
* 复测自动机只接受 Comparable Scan；无法证明覆盖时不自动改变状态。
* 在 Run / Finding Detail 展示来源、Profile、Coverage 与“为何可比 / 不可比”。

不做：

* 不把 CI / CD 作为 Finding type，不把 Tier / Stage 写进 Fingerprint。
* 不自动 Merge 不同 scanner 的相似 Finding。
* 不让 SSCC dispatch、重跑或修改 GitHub workflow；CD 侧编排变更在 `datafabric2` 仓库实施。
* 不用 branch 名、最近成功 Run 或时间邻近猜测发布关联。

## 方案

### 数据

`scan_runs` 增加或由不可变关联表表达：

| 字段 | 规则 |
|---|---|
| `scan_tier` | `basic / deep` |
| `scan_stage` | `pr_candidate / main_integration / release_candidate / post_release` |
| `result_scope` | `preliminary / official`；由 Stage 与 provenance 计算 |
| `source_sha` | 被扫描源码的完整 SHA；不得只取 workflow checkout branch |
| `image_digest` | 镜像扫描 / DAST 适用时记录 immutable digest |
| `source_run_id` | reference / fallback 关系指向原 GitHub Run |
| `execution_reason` | `event / release_reuse / fallback_missing / fallback_expired / fallback_incompatible` |

新增 `scan_profiles`（Registry 可先作为真相源）与 `scan_coverage_manifests`：Profile ID / version、scanner
namespace / version、ruleset digest、target scope、environment、Source SHA、image digest、workflow run / attempt、
source Artifact SHA-256。Manifest 只追加；同一 Run + source Artifact + scanner 唯一。

Artifact role 统一为 `source / copy / reference`。`copy` 与 `reference` 永不进入 Parser；`reference` 还必须
能解析到 source Run / Artifact，断链时 DQ 告警而不是解析副本补数。

Observation 保存 Run provenance 与 Coverage Manifest 关联。Finding 不保存“CI / CD 类型”；通过
Observation 聚合可展示首次 / 最近 Stage。

Fingerprint `v2` 按标准 §5 计算。迁移先生成 `v1 → v2` 候选映射；一对多 / 多对一全部进入人工审核，
不能自动改 Finding ID、历史 Observation 或状态。

### API

Run Detail 增加只读字段：tier、stage、result scope、Source SHA、image digest、Profile、Coverage、artifact
role、source Run link、execution reason。

Finding Detail 的 Observation 增加相同 provenance；复测 Evidence 增加 `coverage_relation = equal / superset /
incomparable / unknown` 与确定性 reason code。任何自动状态变化必须把 manifest ID 与 reason 写入审计。

### 页面

* Run Detail：明确 `Basic · PR candidate · Preliminary` 或 `Deep · Release candidate · Official`，并显示
  source/copy/reference；copy 不显示为“0 findings”。
* Finding Detail：Observation 列表显示 Stage / Profile；自动复测展示“Comparable / Not comparable”原因。
* CD release 聚合视图若实现，只合并展示引用的 Basic Finding 与本次 Deep Finding，不复制 Observation。

### 调度 / CLI

* SSCC reconcile 继续只读；不新增 GitHub 写权限。
* 一致性检查验证 reference 没有被解析、source link 未断、Coverage Manifest 与 Artifact SHA 一致。
* 提供 dry-run migration CLI 输出 `v1 → v2` collision / split / unchanged 报告；apply 需 Security Admin 理由。
* `datafabric2` CD 变更：以 exact Source SHA 查询成功且 Profile compatible 的 CI source Artifact；命中则
  复用，未命中才启动显式 fallback Basic Scan。该仓库改动不由 SSCC 自动执行。

## 验收标准

- [ ] 同一 `source_sha + Basic Profile` 已有合格 CI Artifact 时，CD 不创建新的 CI Run。
- [ ] 正常事件路径中，每个 PR head SHA 对同一 Basic Profile 恰好一次（显式 re-run 以 attempt 表达）；PR 与 main CI 是不同 Stage，前者为 Preliminary、后者为 Official。
- [ ] CD 引用 Basic Artifact 后，CD Run 下的 Basic Observation 数为 0，但 release view 可追溯原 CI Run。
- [ ] CD Deep 可以创建 CI 中不存在的 DAST / AI Review Finding。
- [ ] 同一问题跨 Basic / Deep Stage 保持同一 Fingerprint；Tier / Stage / Run / SHA 不参与哈希。
- [ ] 不同 scanner namespace 的 SAST / DAST / AI 结果不会未经审核自动合并。
- [ ] Deep-only Finding 不会被同 scanner 的较窄 Basic Profile 缺失自动判 Done。
- [ ] copy、reference、Not Applicable、DQ 异常和 Unknown Coverage 永不计 Qualifying Retest。
- [ ] exact Profile 的确定性静态复测一次缺失可完成；DAST 同环境连续两次缺失才完成。
- [ ] `v1 → v2` dry-run 报告列出 unchanged / merge candidate / split candidate，apply 不改历史 ID。
- [ ] 当前 7 天 retention 下，Artifact 过期走 `fallback_expired`，不得借用其他 SHA 的成功 Run。

## 测试策略

* 后端：参数化 Fingerprint `v2`；Profile equal / superset / incomparable / unknown；PR/main/CD/Daily E2E；
  reference 断链与 copy 零解析；v1/v2 migration collision。
* workflow contract：以固定 YAML fixture 断言 PR 一次、main 一次、CD 命中 evidence 时零 dispatch；缺失时
  恰好一次 fallback 且 reason 可见。
* 浏览器：Run Detail provenance、Finding retest reason、copy 状态文案；DQ 异常不显示 0。

## 工单

| # | 工单 | 阻塞于 | 验证方式 |
|---|---|---|---|
| 1 | 最小闭环：Profile / Coverage 数据结构 + comparable 判定（默认 unknown 不通过） | ADR 0018 批准 | 后端单测 |
| 2 | source / copy / reference provenance 与 DQ | 1 | ingestion E2E |
| 3 | Fingerprint v2 + dry-run mapping report | 1 | collision fixtures |
| 4 | 复测自动机改用 Coverage relation | 1、2 | lifecycle E2E |
| 5 | Run / Finding Detail provenance 展示 | 2、4 | 前端 + 浏览器 |
| 6 | `datafabric2` CD 复用 exact CI evidence，显式 fallback | Profile contract 确认 | workflow fixture + UAT |
| 7 | 监控、审计、迁移与回滚 runbook | 3、4、6 | UAT + audit export |

## 未决

| 问题 | 建议 | 决策人 |
|---|---|---|
| Artifact retention 是否从 7 天延长 | 至少覆盖最长 release lead time；否则保留显式 fallback | Platform / IT |
| Profile superset 如何声明 | 首期只接受 exact match；后续 Registry 显式 compatibility，不自动推断 | Security/IT |
| PR-only Critical / High 是否进入独立开发门禁 KPI | 仍不进正式风险 KPI，但在 Run / PR gate 明确展示 | Security/IT + Owner |
| `v2` scanner namespace 的稳定命名 | 使用受控 Registry 值，不直接采用工具自由文本 | Security/IT |

