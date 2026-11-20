# Spec 0009 — Source-independent fingerprint and scan-series state

* Status: Approved（2026-11-13）
* PRD: §3、§5.4、§7.7、§10.1、§14、§16.5
* ADR: [0021](../adr/0021-source-independent-occurrence-fingerprint-and-series-state.md)
* CONTEXT: Asset Scope、Canonical Identity Triple、Scan Series、Series Binding、Projection Correction
* Supersedes: Spec 0006 的 Fingerprint v2 方案；Spec 0008 的单 Run absence 状态算法

## 问题

现有 v1 把 scanner-specific 字段和类型字段混入身份，并对 DAST 直接使用 endpoint；现有两态算法又允许一次
成功 Run 的缺失将同范围 Finding 置为 Done。它不能清晰回答“一个具体位置的漏洞是谁”，也不能在多个
Pipeline 错峰、复制 Artifact、重放或乱序导入时同时避免漏算、重复和误关。

## 范围

做：

* 以单一 `Rule + Finding + Location` 规范三元组生成一个位置级 Fingerprint；Source 不参与。
* 不建立父级漏洞标识；不同规范化 Location 是不同 Finding。
* 将资产边界、Pipeline / Run provenance、扫描范围和状态判定从 Fingerprint 中分离。
* 用 Scan Series 最新有效快照的聚合 presence 决定 To do / Done，并支持乱序投影纠错。
* 在首个真实生产导入前直接替换当前 v1，重建合成数据与状态历史。

不做：

* 不用 Source、scanner 名称、Workflow、Pipeline、Run、commit、时间或 Severity 区分漏洞身份。
* 不用模糊文本、AI 相似度或“看起来相同”自动合并。
* 不把多个 Location 汇总为一张父卡；Rule 聚类只用于展示和 Fix opportunity。
* 不让 copy / reference Artifact、DQ 异常、Skipped 或 Not Applicable 产生快照或“未出现”结论。

## 方案

### 1. 单一 Fingerprint

```text
identity = ["v1", canonical_rule, canonical_finding, canonical_location]
fingerprint = sha256(utf8(compact_json(identity))).hexdigest()
finding_unique_key = (asset_scope_key, fingerprint)
```

`compact_json` 使用固定顺序的 JSON 数组、UTF-8、无额外空格。`Source` 只保存在 Observation provenance；
`asset_scope_key` 不进入 Hash，但参与数据库唯一约束：

| Finding type | asset_scope_key |
|---|---|
| SAST / Secret / Dependency / AI Review | 稳定 GitHub Repository ID |
| DAST | Application ID + Environment ID |

不同 Location 必须是不同 Fingerprint。完全相同的三元组跨 Pipeline / scanner 出现时，在同一 asset scope 内
归入同一 Finding；原始 Observation 仍逐条保存。

### 2. 三元组生成

| Type | canonical_rule | canonical_finding | canonical_location |
|---|---|---|---|
| SAST | 有效 CWE；否则稳定 Rule ID | 有效的漏洞内容摘要；否则规范化 snippet SHA-256 | repo-relative file path + logical symbol |
| Secret | Secret class / stable rule | `HMAC-SHA256(secret, key)`；绝不使用明文 | repo-relative file path + logical symbol（如有） |
| Dependency | canonical CVE / GHSA / advisory ID | ecosystem + canonical package name | repo-relative manifest / lockfile path |
| DAST | 有效 CWE；否则稳定 alert rule ID | 规范化 alert / vulnerability title signature | normalized endpoint + HTTP method + parameter |
| AI Review | 有效 CWE；否则 canonical category | 上游稳定内容 ID；否则 root-cause / title semantic SHA-256 | repo-relative file path + component / symbol |

标准化要求：

* 通用文本执行 Unicode NFKC、去首尾空白、合并连续空白；用于语义签名时统一小写，但原文另存。
* Rule ID 统一前缀与大小写（例如 `CWE-89`、`CVE-2026-102266`、`GHSA-...`）；`requires login` 等公共
  placeholder 不是稳定特征。
* Git 文件路径转 repo-relative POSIX 格式，去 Runner 前缀和 `./`，保留 Git 路径大小写；拒绝 `..` 越界。
* 行号、列号不进入 Location；代码上下移动但文件、symbol 和 Finding 内容不变时 Fingerprint 不变。
* URL scheme / host 小写，去默认端口，解码 unreserved 字符，合并重复 `/`；除根路径外去末尾 `/`。
  数字 ID、UUID、长 token 和构建产物 hash 段模板化；query 只保留排序后的参数名，不保留值。
* DAST method 和 parameter 是 Location 的一部分；两者任一不同即不同 Fingerprint。
* Dependency 的 Installed / Fixed Version、Severity、链接与说明不进入 Finding。
* Secret key 轮换会改变 Finding 特征；生产后必须走受控迁移，不能静默替换。

### 3. 身份审查与 DQ

每条规范化结果保存 `canonical_rule / canonical_finding / canonical_location` 和 normalization trace，便于审计，
但 API 默认不返回 Secret HMAC 等敏感材料。

| 审查结果 | 条件 | 处理 |
|---|---|---|
| `strong` | 三项均来自标准 ID、稳定内容摘要和稳定位置 | 可进入正式集合 |
| `fallback_review` | 使用允许的 snippet / semantic-title fallback，但三项完整且无冲突 | 可进入正式集合；Run 为 `passed_with_warnings`，进入 UAT 稳定性统计 |
| `identity_ambiguous` | 任一项缺失 / placeholder / 不稳定，或同一 Run 中两个非等价原始位置规范化后无法区分 | Run DQ 异常并隔离；不创建 Finding、不触发 Done |

SHA-256 相同但 canonical material 不同视为完整性事故；立即隔离 Run。相同 material 的重复记录仍各自保存
Observation，但只链接一个 Finding，不增加 Finding 数。近似三元组仅创建 `duplicate_suggestion`。

### 4. Scan Series 与快照

`scan_series_key` 描述“哪一组扫描会持续给出可比较的 presence 快照”，最少包含 asset scope、Registry workflow / job、
声明的 scanner coverage、target scope 和适用 Environment。它是 provenance，不进入 Fingerprint。

有效快照必须同时满足：Run completed、source Artifact 完整解析、DQ passed / passed_with_warnings、范围已知，且不是
copy / reference / Not Applicable / Skipped。重放同一 source snapshot 只更新解析投影，不产生第二个业务快照。

Fingerprint 首次在 Series 中出现时创建 `Series Binding`。Binding 记录该 Series 最新有效快照中的
`present / absent`、最后出现时间、最后缺失时间和 watermark。未曾发现该 Fingerprint 的 Series 不参与其 Done。
Series 只有 Registry 明确 `retired_at` 或 `replaced_by` 后才退出聚合；Stale / Missing / 长期无 Run 只显示数据问题，
不能解除阻塞。

### 5. 状态投影

对 Finding `F` 的全部 active bindings：

```text
if any latest valid binding snapshot contains F:
    state = to_do
elif every active binding has a valid absent snapshot completed after that binding's last presence:
    state = done
else:
    keep previous state and show waiting / DQ blocker
```

```mermaid
flowchart TD
    A[Run / replay imported] --> B{Source snapshot complete,<br/>DQ valid, scope known?}
    B -- No --> C[Quarantine or record blocker<br/>Do not change Finding state]
    B -- Yes --> D[Normalize Rule + Finding + Location<br/>Compute one fingerprint per location]
    D --> E{Identity complete<br/>and unambiguous?}
    E -- No --> C
    E -- Yes --> F[Insert immutable Observations<br/>idempotently]
    F --> G[Place snapshot in its Scan Series<br/>by completed_at + run identity]
    G --> H{Late / out-of-order facts<br/>change the projection?}
    H -- Yes --> I[Append projection_corrected<br/>supersede old projection and rebuild cycles]
    H -- No --> J[Evaluate active Series Bindings]
    I --> J
    J --> K{Any latest valid binding<br/>still contains fingerprint?}
    K -- Yes --> L[To do<br/>start or continue response cycle]
    K -- No --> M{Every active bound Series has<br/>a newer valid absent snapshot?}
    M -- No --> N[Keep previous state<br/>show waiting / DQ blocker]
    M -- Yes --> O[Done<br/>end cycle at all-clear time]
    O --> P{Fingerprint appears again<br/>in any active Series?}
    P -- Yes --> L
    P -- No --> O
```

`all-clear time` 是最后一个必要 active Binding 首次满足“在本 Series 的最后一次出现之后有效缺失”的快照完成时间。
Response time 从本轮聚合状态第一次变为 present 的事件时间到 all-clear time。单个 Series 提前 absent 不结束时钟。

### 6. 乱序与 Projection Correction

每个 Series 使用 `(completed_at, github_run_id, run_attempt)` 作为稳定顺序；导入时间不参与业务顺序。旧 Run 晚到时：

1. Observation 正常追加并保持不可变；
2. 若它早于该 Series watermark 且不影响投影，只补历史来源；
3. 若它新增 Series Binding、改变历史 presence 区间或 Response cycle，追加 `projection_corrected`；
4. 原状态事件和 cycle 不删除，标记 `superseded_by_event_id`，生成新 projection revision；
5. 当前状态、Reporting window 和 SLA 从最新 revision 读取。

### 7. 数据模型

目标新增 / 调整：

* `findings`: unique `(asset_scope_key, fingerprint)`；保留 `state / response_started_at / done_at` 当前投影。
* `observations`: 增加三项 canonical material、`identity_quality`、normalization trace；Source / scanner 仅作 provenance。
* `scan_series`: series key、asset scope、coverage、Registry 状态、`retired_at / replaced_by`。
* `scan_snapshots`: `series_id / run_id / completed_at / source_artifact_lineage / accepted_at`，Run 重放幂等。
* `finding_scan_bindings`: Finding × Series 的 latest presence、last present / absent、watermark。
* `finding_response_cycles`: 增加 `projection_revision / superseded_by_event_id`。
* `status_history`: 支持 `projection_corrected`，记录触发 Run、旧 / 新投影和 automation revision。

### 8. 直接替换当前 v1

当前 `sscc-dev.db` 是合成数据，本次不维护旧算法与新算法并存，也不建立 v1→v2 mapping：

1. 停止 API / Worker 写入并备份 DB 与 Artifact；
2. 部署新 parser / normalization / fingerprint 与 Series 投影代码；
3. 通过受控 CLI 清空并重建合成 Finding 投影，或从原始 Artifact 重新导入干净数据库；禁止直接 SQL；
4. 按事件时间重建 Finding、Binding、状态事件与 Response cycle；
5. 对账 raw records = Observations、三元组 = Fingerprints、页面 Finding 数、DQ 和审计链；
6. 整体切换，禁止同一数据库存在两种 v1 material。

首次真实生产导入完成后，此一次性覆盖窗口关闭；后续算法修改另行决策。

## 验收标准

- [ ] Fingerprint material 严格只有 `v1 + canonical Rule + canonical Finding + canonical Location`，不含 Source / Pipeline / Run / time。
- [ ] 相同资产范围、相同三元组跨 Pipeline / scanner 只产生一个 Finding，但保留全部 Observation。
- [ ] 不同规范化 Location 产生不同 Fingerprint 和不同 Finding；DAST 三个不同位置显示三个 Finding。
- [ ] `/datafabric` 与 `/datafabric/`、动态 ID、query value、构建 hash 的约定标准化结果符合 golden fixtures。
- [ ] 文件内只移动行号不改变 Fingerprint；文件或 symbol 改变会改变 Fingerprint。
- [ ] 缺少稳定 Rule / Finding / Location 或身份歧义时整个 Run 被隔离，不能创建或关闭 Finding。
- [ ] 单个 Series absent 而另一个 active Binding present 时保持 To do；所有 active bindings 更新且 absent 后才 Done。
- [ ] 从未发现该 Fingerprint 的 Series 不阻塞；Stale / Missing Series 不能自动退出；明确 retired / replaced 后按规则退出。
- [ ] copy / reference Artifact 不产生 Observation、Binding 或快照；独立 source scan 重复发现只增加 Observation。
- [ ] 乱序导入按事件时间投影；旧 Run 不按导入顺序覆盖新 Run，必要时追加 projection correction。
- [ ] To do → Done → Reappeared 的 cycle 起止采用聚合 present / all-clear 时间，重放不制造重复事件。
- [ ] 直接替换后数据库不存在旧新两种 v1 material，原始数、Observation、Finding、状态和审计链全部对账。

## 测试策略

* Parser / identity：各类型 golden triple、Source 变化不变性、Location 差异性、URL / path normalization、placeholder、
  Secret HMAC 和同 Run 身份歧义。
* 状态属性测试：多 Series 交错、单边 absent、全部 absent、Series retired、reappeared、乱序、重放和并发。
* Migration：合成库 dry-run / apply / repeat，切换前后对账、失败回滚、审计链验证。
* API / 页面：三个 DAST 位置显示三个 Finding；Finding Detail 展示 provenance 与 Series blocker；DQ 不显示为 0。

## 工单

| # | 工单 | 阻塞于 | 验证方式 |
|---:|---|---|---|
| 1 | 三元组 normalizer、golden fixtures 与 identity DQ | — | Parser / property tests |
| 2 | Scan Series、Snapshot、Binding 表与事件时间投影 | 1 | Migration + backend tests |
| 3 | 多 Series 两态自动机、cycle 与 projection correction | 2 | State-machine property tests |
| 4 | 一次性 v1 重建 CLI、对账与回滚 | 1–3 | Dry-run / apply / repeat UAT |
| 5 | Finding Detail provenance、waiting / DQ blocker 与审计展示 | 3 | API / frontend / browser |
| 6 | Runbook、UAT 样本和生产切换守卫 | 4、5 | Full UAT |

## 未决

无产品口径未决。实现不得重新加入 Source 作为 Fingerprint 材料，也不得引入父级 Finding 身份。
