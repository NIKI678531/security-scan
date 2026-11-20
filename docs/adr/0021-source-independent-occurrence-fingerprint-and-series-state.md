# ADR 0021 — Source-independent occurrence fingerprint and scan-series state

* Status: Accepted（2026-11-13）
* Related: [ADR 0003](0003-finding-vs-observation-and-immutability.md)、[ADR 0004](0004-fingerprint-versioning.md)、[ADR 0008](0008-job-aware-artifact-contract.md)、[ADR 0020](0020-scan-presence-two-state-lifecycle.md)
* Supersedes: ADR 0004 中当前 v1 的字段组成与本次切换的版本保留要求；ADR 0020 中“任一同范围成功 Run 未出现即可 Done”的单 Run 判定
* Implementation: [Spec 0009](../specs/0009-source-independent-fingerprint-and-series-state.md)

## Context

参考 CI 报告以 `Source / Rule / Finding / Location` 展示问题，但 Source、Pipeline、Run 和时间描述的是来源，
不是漏洞本身。DAST 报告还会把一个 Rule 下的多个 Location 汇总成一个 alert；如果沿用汇总行身份，会隐藏
不同位置的暴露，如果把任意一个 Pipeline 的空结果当作解决，又会在多个 Pipeline 错峰运行或乱序导入时
提前 Done。

## Decision

1. **一个 Fingerprint 只代表一个具体漏洞位置。** 不建立父级 Finding / 子级 Occurrence 双标识；不同 Location
   必须生成不同 Fingerprint 和不同 Finding。DAST 一个 alert 有三个规范化 Location 时，SSCC 生成三个 Finding。
2. **Fingerprint 不含 Source。** 其唯一身份材料是规范化后的 `Rule + Finding + Location`：
   `sha256(compact_json(["v1", canonical_rule, canonical_finding, canonical_location]))`。Scanner、Workflow、
   Pipeline、Run、Artifact、commit、时间、Severity 和修复文本只作 provenance 或展示。
3. **资产边界在 Fingerprint 之外。** 全局唯一键为 `(asset_scope_key, fingerprint)`；代码类资产按 Repository，
   DAST 按 Application + Environment。两个资产上相同的三元组不会合并。
4. **规范值而非报告全文进入 Hash。** Rule 优先使用 CVE / GHSA / CWE 等标准标识，再回退稳定 Rule ID；
   Finding 使用包名、Secret HMAC、有效语义摘要或稳定内容签名；Location 使用规范化文件 / manifest / endpoint。
   行列号、Installed / Fixed Version、随机 URL 值、构建 hash 和完整说明文本不进入身份。
5. **跨 Source 只做确定性合并。** 两条 Observation 只有在同一资产范围内三项规范值完全相同才自动归入
   同一 Finding；近似文本、AI 相似度或不同 Location 只能形成 `duplicate_suggestion`，不得自动合并。
6. **状态按 Scan Series 聚合，不按单个 Run 覆盖。** Pipeline / scanner coverage 形成 provenance-only
   `scan_series_key`。Fingerprint 在某 Series 首次出现后建立绑定；Finding 仅在所有仍 active、曾发现它的
   Series 都有一条晚于各自最后出现时间的完整有效快照且均未出现时才 Done。任一绑定 Series 的最新有效
   快照仍出现时保持 To do。Series 只能由 Registry 明确 retired / replaced 后解除阻塞，不能因长期无 Run
   自动忽略。
7. **事件时间优先。** 每个 Series 以 `completed_at + run identity` 维护 watermark；重试和重放幂等，旧 Run
   晚到不能按导入顺序覆盖较新快照。迟到事实改变历史投影时，Observation 和原状态事件保持不变，追加
   `projection_corrected`，标记旧投影 superseded，并按事件时间重建 Response cycle。
8. **本次直接替换当前 v1。** 当前库只有预生产合成数据，因此不保留旧 Fingerprint 映射：切换时停写、备份、
   以新规则重放原始 Artifact、重建 Finding / Series binding / Response cycle，并验证数量与审计后整体启用；
   禁止旧新算法并存。该例外只适用于首个真实生产导入前的一次性重建，不授权生产后静默修改算法。

## Consequences

* Finding 数表示具体漏洞位置数；报告中的一个 alert / rule 可能展开为多个 Finding，页面可按 Rule 聚类展示，
  但聚类不改变身份或计数。
* 多 Pipeline 重复看到同一三元组只增加 Observation 和 provenance，不增加 Finding；copy / reference Artifact
  仍不解析。
* 单个 Pipeline 的空结果不再足以 Done，状态可能等待其他已绑定 Series 的更新快照；页面必须显示阻塞 Series。
* 缺少稳定 Rule、Finding 或 Location，以及同一 Run 中无法区分的逻辑碰撞，均为 DQ 异常；不得猜测身份，
  也不得用该 Run 关闭旧 Finding。
