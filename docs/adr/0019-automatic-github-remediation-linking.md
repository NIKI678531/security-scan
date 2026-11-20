# ADR 0019 — 用可比较扫描差异自动关联修复 PR

* Status: Proposed（2026-11-10；待 Security/IT 与 Application Owner 批准）
* Supersedes in part: ADR 0017 中“第一期由 Owner / Admin 手工粘贴 Work Item 链接”的常规路径
* Related: ADR 0017、ADR 0018、Spec 0007

## Context

人工粘贴 PR URL、在 PR 标题 / 正文 / branch / commit 中填写 Finding 编号，都把关联准确性依赖于人工
操作，不符合全自动要求。仅根据 changed files、提交时间或文本相似度猜测又不能可靠证明某个 PR 使问题
消失。

## Decision

SSCC 使用只读 **GitHub Remediation Connector** 读取 GitHub Actions Run 自带的 PR number、base SHA 与
head SHA，并比较同一 Scan Profile 下 base 与 PR head 的完整 Fingerprint 集合。仅当正式 Finding X 在
base 结果中存在、在 PR head 结果中不存在，两个 source scan 的 DQ 与 Coverage 均合格，且 base SHA
确实是该 PR 的 merge base 时，系统才产生 **Deterministic Remediation Correlation**，自动把该 PR 关联为
X 的候选 Remediation Work Item，并推进 In progress。开发人员不填写 Finding 编号，也不在 PR / commit
中声明修复意图。

自动关联只证明“这个 PR 的代码差异使 X 在可比较扫描中消失”，不证明正式版本已经修好。PR 合并 / 部署
后仍必须经过正式 Qualifying Retest 才能 Done。X 在 head 中仍出现、base / head 覆盖不可比较、Artifact
缺失、Fingerprint 漂移或一个 Run 无法唯一归属 PR 时全部 fail closed，不关联、不改变状态。

GitHub 权限保持只读：`Metadata: Read + Actions: Read + Pull requests: Read`。SSCC 不创建、修改、评论、
审批或关闭 PR。SAST / Secret / Dependency 可使用 PR 扫描差异自动关联；没有 PR 阶段可比较证据的 DAST
或 AI Finding 不得靠猜测绑定 PR，只能等待确定性部署 / 复测证据，或进入 Security/IT correlation review。

## Considered Options

* 在 PR title / body / branch / commit 写 `F-000123`：拒绝，仍是人工标记，不是全自动。
* 只看 changed files、代码位置或 AI 相似度：拒绝，只能产生建议，不能自动改变状态。
* 由 SSCC 自动创建 GitHub Issue / PR：拒绝，违反 GitHub 只读边界。

## Consequences

PR workflow 必须保存 exact base SHA 与 head SHA，并让相同 Profile 对两者都有 source Artifact；已有 base
证据可复用，缺失时由 CI 编排补齐，SSCC 本身不触发扫描。Fingerprint 稳定性、Coverage Manifest 和
Artifact provenance 成为自动关联的前置条件。手工关联退出正常流程，只保留 Security Admin 对历史数据或
无法自动判定来源的追加式纠错。
