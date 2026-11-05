# ADR 0013 — 管理者信息架构：四个导航页，Scan Runs 并入 Findings，删除 System 页

* Status: Accepted (2026-11-04)
* Related: [spec 0002](../specs/0002-management-portfolio.md)、[ADR 0014](0014-application-ownership-replaces-assignment.md)、
  [ADR 0011](0011-design-system.md)、[spec 0001](../specs/0001-system-page.md)
* 部分取代：[ADR 0010](0010-local-single-node-mode.md) Consequences 第 2 条中「System 页是本地模式的可观测性替代品」；
  [spec 0001](../specs/0001-system-page.md) 的页面与手动管理端点部分（Worker 侧的备份、一致性检查、审计链校验保留）

## Context

SSCC 的六个导航页（Overview / Scan Runs / Findings / Applications / Reports & Audit / System）按「个人整改队列 +
运维控制台」组织：Findings 默认打开 My open，Overview 是 8 个 KPI 加 5 张图，Scan Runs 与 Findings 分开，System 页
提供手动同步、dead-letter 重试、备份、假期维护。

实际使用者是管理者：要看的是「每个 Application 谁负责、风险多少、过去 30 天推进了多少、扫描是否健康」，
而不是自己的待办或队列运维。扫描健康与 Finding 分在两个页面，管理者要来回切换才能回答「这个应用的数字可信吗」。
System 页的手动操作在本地单机模式下几乎不用（Worker 自动 reconcile、备份、校验），却增加了一组高权限写接口。

## Decision

1. 导航只保留 **Overview、Findings、Applications、Reports & Audit** 四项，对所有角色相同。
2. **Overview** 只保留三个模块：四个 KPI（Open critical、Open high、Overdue、Due soon）、`Application remediation`
   风险矩阵、`Run health` 表。页头保留不可点击的 Last refreshed + 同步健康徽标。
3. **Scan Runs 并入 Findings**：Findings 默认 `open_only=true`，按 Application 分组；分组展开后依次是该应用的
   Findings 表、Run health、`View all runs` 历史。Scan Run 详情改为 `/findings/runs/:id`；`/scan-runs` 重定向
   `/findings`，`/scan-runs/:id` 重定向新地址。API `/api/scan-runs` 路径不变。
4. **删除 System 页**及其手动管理端点（sync-status、sync、jobs、retry、backup、audit-chain、holidays）。
   保留 `GET /api/system/health` 供 Overview 徽标；Worker 的自动 reconcile、一致性检查、备份、审计链校验及对应
   CLI 全部保留。运维排障走 Worker 日志与 CLI（`docs/runbooks/`）。
5. 公司假期数据与内置香港日历保留，不再提供产品内维护入口；需要时通过受控 CLI / Registry 变更（另开 spec）。
6. 风险以「每个 Application 一行」呈现，所有比率同时返回分子与分母，组合汇总时累加分子分母，禁止平均百分比。

## Consequences

* 管理者在一个页面内即可判断某应用的风险与数据可信度；Findings 页的 URL 仍是筛选真相源，并增加 `expand` 参数。
* 本地模式失去产品内的队列 / 备份可视化。dead-letter 只能通过 CLI 与日志发现；这是有意的取舍——
  删除一组高权限写接口，降低攻击面，Overview 徽标仍能暴露「同步延迟 / 失败」。
* 旧书签 `/scan-runs*` 继续可用（前端重定向）；`/system` 落到 Not found。
* 依赖 System 页的 spec 0001 验收标准作废（备份、审计链校验的 CLI 与调度部分仍然有效）。
