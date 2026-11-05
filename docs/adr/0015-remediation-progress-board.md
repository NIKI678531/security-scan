# ADR 0015 — Application 整改进度环与分 App Finding 看板

* Status: Accepted (2026-11-04)
* Related: [spec 0003](../specs/0003-remediation-progress-and-sla.md)、[ADR 0013](0013-management-information-architecture.md)、[ADR 0014](0014-application-ownership-replaces-assignment.md)
* 部分取代：ADR 0013 Decision 2 的 `Application remediation` 表格；spec 0002 的 Applications Owner workload 与 Portfolio 表格页面方案

## Context

Overview 的 Portfolio 表格能精确展示指标，但不够直观地表达每个 Application 的整改进度。Applications 页顶部 Owner workload 与下方表格重复，而且表格无法像 Jira 面板一样同时回答「这个 App 下哪些 Finding 还未开始、正在处理、已经完成、由谁负责、何时到期」。

逐条恢复 Assignee 会重新引入 ADR 0014 已消除的多责任来源，因此人员分配仍必须以 Application Owners 为唯一真相源；Finding 的真实生命周期也不能被一个独立的看板状态覆盖。

## Decision

1. Overview 的 `Application remediation` 改为每个 Application 一个 30 d progress 环形图卡片，仍展示风险计数并钻取 Findings。
2. Applications 删除 Owner workload 与 Portfolio 总表。每个 Application 是一个大卡片，标题旁显示 Owners；内部按 Finding 生命周期映射为 `To do / In progress / Done` 三个 lane。
3. lane 只用于展示：`new/triage/reopened` → To do，`in_remediation/ready_for_retest` → In progress，关闭与例外态 → Done。禁止拖拽或直接写 lane。
4. Finding 卡按 Priority、SLA 紧迫度和 Due date 排序；显示 Finding 编号、标题、Priority、具体状态、修复到期日与 SLA 标签。
5. Owner 标签使用 Person oid 稳定映射到 token 色槽；修改 Owners 继续走 ADR 0014 的 1–2 人、Security Admin、显式 Save、乐观锁与审计规则。
6. Board 使用专用只读 API，一次返回按 Application 分组的三个 lane，每 lane 最多 20 条并提供总数；更多项目钻取 Findings，不在页面无限加载。
7. Applications 顶部筛选写入 URL，并由服务端同时应用到 Application、lane 项目和计数。

## Consequences

* 管理者可以在一个 App 边界内同时看到责任人、进度、优先级和 Due date；不存在全局看板中不同 App 混杂的问题。
* lane 永远与 Finding 状态机一致，不增加新的业务状态或写接口。
* Owner workload API 暂时保留兼容，但 Applications 页面不再使用。
* Done lane 包含例外态，卡片上的具体 StatusChip 负责区分 Closed、Risk Accepted、False Positive、Duplicate 与 Invalidated。

