# ADR 0018 — 扫描来源与覆盖可比性不进入漏洞身份

* Status: Proposed（2026-11-10；待 Security/IT 与 `datafabric2` Owner 确认）
* Related: [ADR 0003](0003-finding-vs-observation-and-immutability.md)、[ADR 0004](0004-fingerprint-versioning.md)、[ADR 0008](0008-job-aware-artifact-contract.md)、[ADR 0017](0017-event-driven-remediation-tracking.md)
* Detailed standard: [CI / CD 扫描分层、指纹与状态判定标准](../scan-classification-and-fingerprint.md)
* Proposed partial supersession: ADR 0003 的“只由默认分支决定正式性”、ADR 0017 的“同 Scanner 即可构成可比复测”
* Superseded parts: ADR 0020 取代 Coverage-aware Done；[ADR 0021](0021-source-independent-occurrence-fingerprint-and-series-state.md) 取代 scanner namespace Fingerprint v2

## Context

`datafabric2` 的 CI 对 PR 与 `main` 执行 Basic Scan；CD 当前又 dispatch CI，并复制其静态 Artifact，
再对 UAT 发布候选执行 ZAP / Claude Deep Scan。SSCC 已把 copy Artifact 标为只存档，避免结果重复计数，
但流水线仍可能对同一 SHA 重跑 Basic Scan。现有复测模型也没有 Scan Profile / Coverage，无法区分同一
scanner 的 Basic 与 Deep 覆盖；仅凭“后续扫描未出现”可能错误完成一个后续扫描根本没有覆盖的问题。

## Decision

1. **Finding identity 与 scan provenance 分离。** Fingerprint 表示稳定问题身份；CI / CD、Tier、Stage、
   Run、commit 与 Profile 存在 Observation / Coverage Manifest，不进入 Fingerprint。
2. **CD 复用 Basic source evidence。** 对 exact `source_sha + compatible scan profile`，CD 引用既有 CI
   Run / Artifact，不再次解析 copy，也不静默 dispatch 同一 Basic Scan。证据缺失或过期时允许显式
   fallback，但必须记录原因与新 provenance。
3. **发布证据是引用的 Basic 集合与 Deep Observation 的并集。** CD-only Deep Finding 是合法的新正式
   Finding；它没有 CI Observation 不表示数据缺失。
4. **复测通过必须 Coverage 可比。** 除 DQ、时间、repository 与 environment 外，必须匹配明确的
   `scan_profile_id/version`、scanner namespace 与 target scope，或由 Registry 声明后续 Profile 是超集。
   Unknown / incomparable coverage 的缺失不改变 Remediation State。
5. **Fingerprint `v2` 引入 scanner namespace。** SAST、Secret、DAST 与 AI Review 不跨 scanner 自动
   合并；Dependency 在 package + advisory 等标准身份完整时可以跨 scanner 合并。`v1` 不原地重写，
   按 ADR 0004 建立经审核的 `v1 → v2` mapping。
6. **Result scope 由 Stage 与可审计 provenance 决定。** PR candidate 是 Preliminary；main integration、
   有 exact Source SHA / Release Manifest 的 release candidate 与 post-release source scan 可以是 Official。
   branch 名本身不是充分条件。

## Consequences

* workflow、Artifact contract、Registry、Observation 和复测自动机都需要新增 provenance / coverage 字段；
  这是一次版本化迁移，不能只改流程图。
* CD 页面仍能完整展示 Basic + Deep 结果，但 Basic 来自引用，不产生重复 Observation。
* Profile 未登记或无法证明兼容时系统宁可不自动 Done；这会增加人工复核，但避免假阴性关闭。
* Artifact 仅保留 7 天时，较晚 release 必须延长保留期或走带原因的 fallback Basic Scan。

