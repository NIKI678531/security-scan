# ADR 0016 — Findings 作为按 Workflow 分组的 Run 监测页

* Status: Accepted (2026-11-05)
* Related: [spec 0004](../specs/0004-workflow-run-monitoring.md)、[ADR 0013](0013-management-information-architecture.md)、[ADR 0015](0015-remediation-progress-board.md)
* 部分取代：ADR 0013 Decision 3 的 Findings 展开结构；ADR 0015 Decision 6 的“更多项目钻取 Findings、看板不加载更多”

## Context

Findings 同时承载 Finding 明细、最新 Run health 和跨 workflow 混排的历史 Runs。管理者核对采集健康时必须在两张表之间
按名称拼接，同一 workflow 的连续运行也被其他 workflow 打断。Applications 的 Finding 看板已经成为风险整改的主要入口，
但默认展开所有 lane，Application 数量增加后不利于比较总体阶段数量。

## Decision

1. `/findings` 保留名称与路由，但职责收敛为 Run 监测：Application 分组、required workflow health、每 workflow 的 Run 历史。
2. Workflow health 始终代表最新默认分支 Run；Run 历史筛选不改写 health，历史包含所有分支。
3. Finding 浏览迁往 Applications 分 App 看板。风险钻取链接进入 Applications；workflow 与 run 链接进入 Findings。
4. Applications 卡片默认收起，卡头显示筛选后的 To do / In progress / Done 总数；展开状态写 URL。
5. Lane 首屏仍最多 20 条，但允许显式 Load more 分页，保持风险排序；不使用无限滚动。
6. Saved View 以 `scan_runs` 类型保存 Run 查询；旧 Finding View 保留但不可在新 Findings 页面应用。

## Consequences

* 管理者可先比较 Application，再沿 workflow 查看连续 Runs；当前 health 不会因筛选旧失败而失真。
* Finding 的列表式批量 UI 从 Findings 消失；单项操作仍在 Finding Detail，Finding 写 API 保留兼容。
* Applications 承担完整 Finding 发现入口，因此风险链接和超过 20 条的访问都必须在该页闭环。
* 无 schema migration；新增接口均为只读。

