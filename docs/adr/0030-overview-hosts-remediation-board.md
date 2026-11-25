# ADR 0030 — 总览承载整改看板，删除 Applications 页

* Status: Accepted（2026-11-24，需求方四轮 grill 后确认；实施见 [Spec 0014](../specs/0014-overview-remediation-board.md)，待批准）
  Superseded in part by [ADR 0033](0033-board-in-findings-and-per-person-permissions.md)（2026-11-24）：D2「总览插入整改看板」、D3 中看板的位置、D4 中「所应用范围作用于看板」、D6「点击行滚动到看板分节」、D8 面包屑「总览 › 应用」、D9「整改包入口只在总览整改看板与 Application Detail」——看板改为安全问题列表的「待整改 | 已完成」两列，整改包在安全问题分组头与卡片
* Related: [ADR 0022](0022-v2-page-boundaries-and-access.md)、[ADR 0023](0023-application-remediation-actions.md)、
  [ADR 0024](0024-v2-ui-redesign-zh-default-and-owner-first.md)、[ADR 0028](0028-sidebar-csop-brand-and-kpi-band-split.md)、
  [ADR 0031](0031-three-roles-configurable-permissions-and-scope.md)、[ADR 0032](0032-manual-scan-upload-and-pdf-parsing.md)
* Supersedes：
  * ADR 0022 D1「保留 Overview、Findings、Applications、Reports & Audit 四个业务页面」中的 Applications、D4「Applications 是 Application Owner 的唯一业务入口」；
  * ADR 0023 D1「整改包生成与下载只在 Applications 和 Application Detail 提供」（改为总览整改看板与 Application Detail）、
    D3「IT Head 和 Security Admin 不获得整改包下载能力」（改由 ADR 0031 的功能权限决定）；
  * ADR 0024 D7「整改看板在 Applications」、D10 中 Applications 指标带、D14 中「Applications 的 Application 字段可多选，其余三页为单选」；
  * PRD §6.5 Applications 页的页面范围。
* 原型：已同步（[docs/design/prototype/index.html](../design/prototype/index.html)，2026-11-24 先补齐 ADR 0028 / 0029，再按本 ADR 修改）。

## Context

需求方（Amy Li 在需求文档的批注）希望在总览按应用筛选，直接看到每个应用的漏洞情况；同时问总览与 Applications 有何区别。
两页的问题统计、应用列表、集中问题与热点高度重叠，Owner 却只能进 Applications、管理者只能进总览，同一件事被拆在两页。
ADR 0031 把角色改为「按功能与数据范围授权」后，按角色划页的理由也不存在了。

## Decision

1. **删除 Applications 导航页。** `/applications` 重定向到 `/`，原查询中的 `application_id` 带入总览的 Application 筛选。
2. **总览自上而下：** 页头 → 页面筛选 → 指标带 → 「应用风险趋势 | 应用列表」→ **整改看板（整行）** →
   「AI 风险总结 | 热点问题 | 运行异常」。
3. **整改看板原样搬入。** 仍按所应用的 Application 分节：已接入按风险从高到低，未接入置底且没有 lane；所应用 ≤ 3 个时全部展开，否则只展开第一节；
   节头为名称、负责人、待整改 / 已逾期 / 已完成计数与本节「下载整改包」，展开后为 AI 一句话与 To do / Done 两个默认折叠的 lane；
   卡片上的「整改包」「更新工作说明」「预计完成时间」「打开详情」不变；不得拖拽或手工改 To do / Done。整改完成反馈（后续有效扫描确认）同样在这里显示。
4. **Application 筛选改为多选。** 总览的 Application 字段采用原 Applications 的多选：勾选草稿，点「应用」生效，取消 / Esc / 点击外部丢弃。
   所应用的范围作用于整页——指标带、应用风险趋势、应用列表、整改看板、AI 风险总结、热点问题、运行异常。默认为数据范围内的全部 Application：
   数据范围为全部应用的人首期看到 3 个应用，只负责 2 个应用的人看到 2 个分节。其余字段（时间、负责人、严重程度、Finding State）保持单选。
   钻取到安全问题页时，只选了一个 Application 则带入该 Application，否则为全部。
5. **指标带不变。** 仍为严重、高危、中危、低危、待整改、已逾期、本期完成、整改率、人均整改耗时 9 格，不增加「即将到期」；点击照旧进入安全问题页。
6. **应用列表增加两列。** 「整改率」「人均整改耗时」（口径同 PRD §6.1，范围为单个 Application）。点击行滚动到看板中该 Application 的分节并展开；
   应用列表不显示 CI / CD / UAT 状态，ADR 0022 D2 不变。
7. **删除的模块：** Applications 的应用表（其信息由应用列表与安全问题 › 扫描运行承担）、集中整改机会（由总览「热点问题」与安全问题页「集中问题」承担）、
   Applications 自己的 10 格指标带。
8. **Application Detail 保留为详情页。** 路由 `/applications/:id` 不变，不在导航中；从看板节头的应用名进入，面包屑「总览 › {应用}」。
   内容为单个始终展开的看板分节、4 个指标、应用信息与历史运行；原「集中整改机会」卡删除。「负责人」「配置应用」入口留在本页，按 ADR 0031 的
   `maintain_owners` / `maintain_application` 显示。
9. **整改包入口**只在总览整改看板与 Application Detail；安全问题、问题详情与运行详情仍不提供整改包入口。生成与下载仍以一个 Application 为授权边界、
   生成时复核数据范围并写审计（ADR 0023 D2 不变）；谁能下载由 ADR 0031 的 `download_remediation_package` 决定。

## Consequences

* 导航只剩总览、安全问题、报告与审计三页；侧栏不再出现 Applications。ADR 0022 D2「Overview 不显示 Run health 或 Pipeline 状态」继续有效。
* `GET /api/overview` 与 `GET /api/overview/risk-series` 接受可重复的 `application_id`；看板分节头与列表由总览接口返回，
  `GET /api/applications/remediation-dashboard` 退役。`remediation-board`、`remediation-lanes`、`remediation-package` 等 Application-scoped 接口保留。
* 前端 `pages/applications/Board.tsx` 等组件迁到总览使用；`ApplicationsPage` 删除，`ApplicationDetailPage` 保留。
* 总览高度增加一个看板区；看板分节在 > 3 个应用时默认只展开第一节，避免把下方的 AI 风险总结推出首屏太远。
* 设计系统、Spec 0010 / 0011、PRD §5 / §6、rbac-matrix、CONTEXT.md 同步修改；Spec 0011 的 Applications 页面描述成为历史记录。
