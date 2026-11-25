# ADR 0023 — 整改操作归属 Applications

* Status: Accepted (2026-11-18); superseded in part (2026-11-24) by [ADR 0030](0030-overview-hosts-remediation-board.md) — D1 package entry moves
  to the Overview remediation board and Application Detail — and [ADR 0031](0031-three-roles-configurable-permissions-and-scope.md) — D3 package
  download is the `download_remediation_package` permission. D2, D4 and D5 remain accepted
  Superseded in part by [ADR 0035](0035-drop-work-fields-and-audit-view-importance-sort-package-per-application.md)（2026-11-25）：D2「可包含单个 Finding 或该 Application 内选中的一组 Finding」与 Consequences 中的 `finding_ids` 选择集、Finding Detail 的工作字段（整改包改为一个应用一个、含全部待整改问题）
* Related: [PRD 1.7](../PRD.md)、[Spec 0010](../specs/0010-v2-functional-scope-and-page-access.md)、
  [ADR 0022](0022-v2-page-boundaries-and-access.md)、[ADR 0021](0021-source-independent-occurrence-fingerprint-and-series-state.md)
* Supersedes: ADR 0022 及 Spec 0010 中把整改包入口放在 Findings / Finding Detail 的页面边界

## Context

整改包用于帮助 Application Owner 开始修复，整改完成也由 Owner 在 Application 工作面跟进。把整改包入口和整改完成反馈放在
Findings，会把 Owner 的整改流程拆到无权访问的页面，并使 Findings 同时承担安全问题管理、Run 证据核对和 Owner 整改执行三类职责。

## Decision

1. 整改包生成与下载只在 Applications 和 Application Detail 提供。Findings、Finding Detail 和 Run Detail 不提供整改包入口。
2. 整改包请求以一个 Application 为授权边界，可包含单个 Finding 或该 Application 内选中的一组 Finding。生成时重新校验
   Application Scope，并记录下载人、生成时间、筛选范围和文件校验值。
3. 按当前页面权限，Dashboard Admin 可对任意 Application 生成整改包，Application Owner 只可对自己负责的 Application 生成。
   IT Head 和 Security Admin 不获得 Applications 页面或整改包下载能力。
4. “整改完成判定”在 Applications 的看板和 Application Detail 中反馈，但仍是全局、扫描驱动的 Finding State 投影：后续有效
   扫描仍出现时保持 To do，所有 active Series Binding 都以更新且有效的 absent 快照确认消失后才进入 Done。数据缺失、扫描失败、
   解析异常、DQ 异常或尚未更新的 Series 都不能作为完成依据。
5. Owner 完成代码修改后不在 SSCC 重复上传材料，也不能人工设置 To do / Done。系统继续保持 GitHub 只读，不创建 PR、不 Push、
   不执行扫描，也不把整改包自动发送给外部 AI。

## Consequences

* Applications / Application Detail 成为整改包与整改完成反馈的唯一产品入口；Finding Detail 仍提供证据、修复建议和允许的工作字段。
* 整改包 API 使用 Application-scoped 路径和 `finding_ids` 选择集；生成服务可以复用，但授权不能依赖前端入口。
* Findings 保留 Finding 管理、Scan Runs、Replay 和安全门禁审批，不再承担整改包生成或下载。
* RBAC、页面设计、验收测试和 UAT 必须验证 IT Head / Security Admin 无整改包入口，Owner 越权 Application 返回 404。
