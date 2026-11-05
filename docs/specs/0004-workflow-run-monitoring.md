# Spec 0004 — Findings Workflow Run 监测与 Applications 折叠看板

* Status: Approved（2026-11-05；产品负责人在实现请求中批准）
* PRD: §6.2、§6.5、§11 · ADR: [0016](../adr/0016-workflow-run-monitoring.md)
* CONTEXT 新词: Run monitoring group、Workflow run history

## 问题

Findings 展开区把 Finding 表、最新 Run health 与跨 workflow 混排的 Run 历史串在一起，无法快速按 workflow
判断当前健康和逐次运行情况；Applications 看板默认全部展开，也不利于先比较各 Application 的整改阶段数量。

## 范围

做：Findings 改为按 Application、workflow、run 的监测页；run 筛选与可分享展开状态；Applications 卡片折叠、
三 lane 大号计数与 lane 内 Load more；风险钻取迁往 Applications。

不做：修改 Finding 状态机、删除 Finding 写 API、改变 Overview Run health、展示 optional/inactive workflow、数据库迁移。

## 方案

### API

| 方法 / 路径 | 请求 | 响应 |
|---|---|---|
| `GET /api/scan-runs/groups` | `q`、`application_id`、`conclusion`、`import_state`、`dq_status`、时间、分页 | `Page<RunApplicationGroupOut>`；只统计 active required workflow；显式 Application 零命中也返回 |
| `GET /api/scan-runs` | 扩展 CSV `conclusion` 与分类 `import_state`；保留现有筛选 | 每条 workflow 下独立分页的 `Page<ScanRunOut>` |
| `GET /api/applications/{id}/remediation-lanes/{lane}` | Board Finding 筛选、页码，每页最多 20 | 风险顺序稳定的 `Page<FindingOut>` |

`conclusion` 支持 `success/failure/timed_out/cancelled/skipped/in_progress`；`import_state` 支持
`imported/pending/failed/skipped`，其中 pending = queued/waiting_artifacts，failed = error/quarantined。
自定义 `date_from/date_to` 覆盖 `within_days`，日期按 HKT，自定义起止倒置返回 422。

### 页面

* Findings 默认最近 30 天；工具栏为 Application、搜索、Result、From/To、Imported、Data quality。
* Application 未展开布局不变，`Matching` 改为命中 Run 数；零命中 Application 隐藏，显式选择的除外。
* Findings 与 Applications 的 Application 名称使用相同的主标题层级；宽屏放大摘要状态图标、数字及 `Matching runs`，
  ≤ 680px 使用紧凑层级。
* `expand` 控制 Application，`expand_workflow` 控制 workflow。Workflow health 始终是未过滤的最新默认分支 Run；
  展开历史才应用当前筛选，并包含所有分支。历史列为 Run、Branch · commit、Completed、Conclusion、Imported、Data quality。
* Saved View 使用 `page=scan_runs`；展开和分页不保存；旧 `page=findings` View 显示为不兼容。
* Applications 默认收起；卡头的 To do / In progress / Done 圆形数字使用筛选后的 lane total；展开后保留三 lane。
  超过首 20 条用按钮逐页加载，禁止无限滚动。
* Finding 风险链接进入 Applications 看板；workflow/run 链接进入 Findings 监测页。Run 详情路由不变。

## 验收标准

1. Findings 裸 URL 规范化为 `within_days=30`，全部筛选和两层展开状态可分享、可前进后退。
2. Application 展开显示全部 active required workflows；workflow 默认收起，health 不随历史筛选改变。
3. Workflow 展开只请求本 workflow 的筛选后 Run，所有分支按完成时间倒序独立分页；六态完整。
4. Run group 的 matched、授权、required-only、零命中和 HKT 时间边界正确；DQ 异常仍显示状态而非 0。
5. Findings 不再出现 Finding 表、Finding 筛选或批量操作；旧 Finding Saved View 不可应用。
6. Applications 默认收起；三个圆形计数与筛选后的 lane totals 一致，展开状态写 URL。
7. Lane Load more 保持风险排序、无重复，筛选改变时重置；Owner 编辑不回归。
8. Overview Run health 行为不变；风险与 workflow 链接分别进入正确页面。
9. 1440、1280、719、390 宽度无页面级横向溢出，控件可键盘操作并有文本标签。
10. 两页 Application 名称视觉层级一致；> 680px 的摘要状态图标与数字清晰可读，移动端不挤压卡片。

## 测试策略

* 后端：scan-run query/group、授权、分类映射、时间边界、lane 分页与排序。
* 前端：Findings URL/分组/懒加载/Saved Views，Applications 折叠/计数/Load more/Owner 回归，链接路由。
* 浏览器：四个目标宽度核对圆形计数、嵌套表格和局部滚动。

## 工单

| # | 工单 | 阻塞于 | 验证方式 |
|---|---|---|---|
| 1 | Scan Run 可复用查询、分组 API 与测试 | — | 后端测试 |
| 2 | Remediation lane 分页 API 与测试 | — | 后端测试 |
| 3 | Findings workflow/run 页面与链接迁移 | 1 | 前端测试 + 浏览器 |
| 4 | Applications 折叠、圆形计数与 Load more | 2 | 前端测试 + 浏览器 |
| 5 | 文档与全量验证 | 1–4 | 两组完整命令 |

