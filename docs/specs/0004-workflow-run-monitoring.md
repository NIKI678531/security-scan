# Spec 0004 — Findings Workflow Run 监测与 Applications 折叠看板

* Status: Partially superseded（2026-11-17；Run 查询 / 分组可复用；“Findings 仅作 Run Monitoring”、Overview Run health 与旧 Applications 页面方案由 [Spec 0010](0010-v2-functional-scope-and-page-access.md) 取代）
* PRD: §6.2、§6.5、§11 · ADR: [0016](../adr/0016-workflow-run-monitoring.md)
* CONTEXT 新词: Run monitoring group、Workflow run history

## 问题

Findings 需要在保留 Finding 列表和操作的同时，提供按 Application 与 Workflow 查看 CI / CD / UAT 最近 Run、
处理阶段、结果数量、失败原因和历史记录的 Scan Runs 模块。

## 范围

做：为 Findings 内的 Scan Runs 模块提供按 Application、workflow、run 的查询、分组、筛选与 Run 历史。页面其余范围以 Spec 0010 为准。

不做：修改 Finding 状态机、删除 Finding 管理、向 Overview 添加 Run health、展示 optional/inactive workflow、数据库迁移。

## 方案

### API

| 方法 / 路径 | 请求 | 响应 |
|---|---|---|
| `GET /api/scan-runs/groups` | `q`、`application_id`、`conclusion`、`import_state`、`dq_status`、时间、分页 | `Page<RunApplicationGroupOut>`；只统计 active required workflow；显式 Application 零命中也返回 |
| `GET /api/scan-runs` | 扩展 CSV `conclusion` 与分类 `import_state`；保留现有筛选 | 每条 workflow 下独立分页的 `Page<ScanRunOut>` |

`conclusion` 支持 `success/failure/timed_out/cancelled/skipped/in_progress`；`import_state` 支持
`imported/pending/failed/skipped`，其中 pending = queued/waiting_artifacts，failed = error/quarantined。
自定义 `date_from/date_to` 覆盖 `within_days`，日期按 HKT，自定义起止倒置返回 422。

### 页面

* Scan Runs 是 Findings 内的独立区块，不替换 Finding 列表、Finding 筛选或批量更新。整改包按 ADR 0023 只在 Applications 提供。
* 默认最近 30 天；筛选为 Application、Workflow、Result、From / To、Imported、Data quality。
* 总览按 Application 展示 CI / CD / UAT 最近 Run 的时间、状态、结果数量和失败原因；零命中 Application 隐藏，显式选择的除外。
* 展开 Workflow 后显示筛选范围内所有分支 Run，按完成时间倒序独立分页；列为 Run、Branch · commit、Completed、Conclusion、Imported、Data quality。
* Run 处理阶段用接收报告、格式解析、规则处理、结果写入；失败显示错误与影响范围。
* workflow / run 链接进入 Findings 内 Scan Runs 或 `/findings/runs/:id`。Overview 不消费该模块的数据。

## 验收标准

1. Findings 保留 Finding 列表、筛选和批量更新，不显示整改包入口；Scan Runs 区块可独立展开。
2. 总览按 Application 正确显示 CI / CD / UAT 最近时间、状态、结果数量与失败原因。
3. Workflow 历史应用当前筛选，所有分支按完成时间倒序独立分页。
4. 四阶段状态、错误阶段、受影响范围、授权、零命中与 HKT 时间边界正确；DQ 异常显示状态而非 0。
5. Overview 不请求或渲染本模块数据；workflow / run 链接进入正确的 Findings / Run Detail 路由。
6. 1440、1280、719、390 宽度无页面级横向溢出，控件可键盘操作并有文本标签。

## 测试策略

* 后端：scan-run query/group、授权、分类映射、四阶段状态与时间边界。
* 前端：Findings 中 Finding 区与 Scan Runs 区共存、Run 筛选 / 分组 / 分页、链接路由。
* 浏览器：四个目标宽度核对 Finding 列表、Run 总览、嵌套历史和局部滚动。

## 工单

| # | 工单 | 阻塞于 | 验证方式 |
|---|---|---|---|
| 1 | Scan Run 可复用查询、分组 API 与测试 | — | 后端测试 |
| 2 | Findings 内 Scan Runs 总览、四阶段与历史 | 1 | 前端测试 + 浏览器 |
| 3 | Run detail / Replay 链接与权限 | 1、2 | API + 前端测试 |
| 4 | 文档与全量验证 | 1–3 | 两组完整命令 |

