# ADR 0022 — v2 页面边界与页面级访问

* Status: Partially superseded by [ADR 0023](0023-application-remediation-actions.md) (2026-11-18); other decisions remain accepted
* Superseded in part by [ADR 0030](0030-overview-hosts-remediation-board.md) (2026-11-24: D1 Applications page, D4 Applications as the Owner's
  only entry) and [ADR 0031](0031-three-roles-configurable-permissions-and-scope.md) (2026-11-24: D1 four roles and page bundles, D4 / D5 role–page
  boundaries). D2 (no Run health / Pipeline status on Overview), D3 (Findings includes Scan Runs) and D6 remain accepted
* Related: [PRD 1.6](../PRD.md)、[Spec 0010](../specs/0010-v2-functional-scope-and-page-access.md)、
  [ADR 0014](0014-application-ownership-replaces-assignment.md)、[ADR 0021](0021-source-independent-occurrence-fingerprint-and-series-state.md)
* Supersedes: ADR 0013 Decision 1–3 的统一导航、Overview Run health 与 Findings 展开结构；
  ADR 0016 Decision 1、3、6 的“Findings 仅作为 Run Monitoring”页面边界

## Context

最新确认的 v2 功能需求定义了 Dashboard Admin、IT Head、Security Admin、Application Owner 四类角色，要求按页面打包权限，
并把角色管理放到四个业务页面之外的 Auth Gateway。旧方案把 Run health 表和三条 Pipeline 状态放在 Overview，又把 Findings
收敛成纯 Run Monitoring，导致管理首页承载了用户不关心的运行细节，也移除了需求明确要求的 Finding 列表、批量更新和整改包。

## Decision

1. 保留 Overview、Findings、Applications、Reports & Audit 四个业务页面，但导航按当前角色显示。Auth Gateway 是独立入口，
   仅 Dashboard Admin 可管理角色、页面访问组合和 Application Scope。
2. Overview 只承载全局筛选、核心指标、整改率、整改耗时、趋势、Application List、热点、AI 风险总结和运行异常提示。
   Overview 不显示 Run health 表，不显示 CI / CD / UAT 三条 Pipeline 的最近状态或结果。
3. Findings 恢复为 Security/IT 的问题管理页，并在同页包含 Scan Runs 总览、Run 四阶段处理状态、Run Detail、Replay Run 和安全门禁审批。
4. Applications 是 Application Owner 的唯一业务入口，也是 Dashboard Admin 的 Application 配置入口。Owner 只见自己负责的
   Application；最近扫描和 CI / CD / UAT 摘要可在这里显示，但不复制到 Overview。
5. Reports & Audit 只对 Dashboard Admin、IT Head、Security Admin开放。Application Owner 通过 Applications 下载自己 Scope 内的整改包，
   不进入 Reports & Audit。
6. 首期 Application 是 Datafabric2、Intelligence Hub、Gold Bar management system。
7. 旧 spec 中未被 PRD 1.6 或 Spec 0010 重申的页面模块和交互不进入 v2 功能范围。两态生命周期与 Fingerprint 仍以 ADR 0021 / Spec 0009 为准。

## Consequences

* Overview 与运行监测解耦，管理者只看到需要调查的异常，不需要浏览每条 Pipeline 的健康表。
* Findings 同时承担问题管理与 Run 证据核对；旧 `/findings`、`/findings/:id`、`/findings/runs/:id` 路由可以保留。
* 相同用户切换角色时，导航和 Application Scope 必须一起切换；前端隐藏不能替代服务端授权。
* 现有 `/api/run-health` 可在兼容期保留，但不得再由 Overview 使用，也不得作为 v2 新页面模块的依据。
