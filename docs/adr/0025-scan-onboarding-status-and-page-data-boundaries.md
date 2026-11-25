# ADR 0025 — 扫描接入二态与页面数据边界

* Status: Accepted（2026-11-19）；D1 对仅手动来源的应用由 [ADR 0032](0032-manual-scan-upload-and-pdf-parsing.md) D10 部分取代（2026-11-24：
  首次确认入库由系统置为「已接入（手动）」并写审计）；其余不变
* Related: [ADR 0022](0022-v2-page-boundaries-and-access.md)、[ADR 0024](0024-v2-ui-redesign-zh-default-and-owner-first.md)、[Spec 0011](../specs/0011-v2-ui-redesign-and-i18n.md)

## Context

Application 生命周期、`tracking_mode` 和最近 Run 健康度不能分别充当扫描接入状态，否则页面会把 dry-run、临时扫描失败或长期未运行误解为接入变化，并可能把没有正式数据的 Application 显示为 0。

## Decision

1. 页面只使用“未接入”和“已接入”两个扫描接入状态。仅 Dashboard Admin 在 Owners、Repository、三条必需 Workflow、Artifact 契约、Parser、dry-run 和 Owner 复核全部通过后，通过受审计的原子操作把 Application 置为已接入；操作同时写入 `status=active`、`tracking_mode=official` 和 `onboarded_at`。
2. 扫描失败、长时间未运行、Artifact 或解析异常、DQ 异常均形成运行异常，不把已接入自动改为未接入。Dashboard Admin 只能通过显式撤销操作将其退回未接入，必须提交原因并保留历史；退役 Application 不出现在当前接入状态清单。
3. 接入状态不改变角色或 Application Scope。Auth Gateway、Findings 和 Applications 返回当前角色 Scope 内的完整 Application 清单；未接入行显示“未接入”和 `—`，不返回 Finding、Run、整改指标或快照数据。
4. Overview 的 Application List 同样保留 Scope 内的完整清单。未接入 Application 不进入 KPI、整改率分子分母、图表、风险时间序列或任何快照响应；风险序列接口完全省略该 Application，但覆盖盲区提示仍列出它。
5. 后端统一返回 `onboarding_status` 和 `onboarded_at`，前端不得根据 Run、`status`、`tracking_mode` 或时间自行推导。写入使用专用的 `POST /api/applications/{id}/onboarding/complete` 与 `POST /api/applications/{id}/onboarding/reopen`，均使用 `row_version`、原因和追加式审计。

## Consequences

未接入 Application 可以提前配置 Owner 与 Scope，但正式业务页面不会泄漏或统计 dry-run 数据。页面必须区分“没有接入数据”和“已接入且数量为 0”；前者显示状态与 `—`，后者才能显示数字 0。Overview、Findings 和 Applications 的聚合、导出和自动刷新必须使用同一服务端接入状态。
