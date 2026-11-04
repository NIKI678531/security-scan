# Spec 0001 — System / Data Sync 页

* Status: Draft（待 grill：见「未决」）
* PRD: §6.9、§7.2 备份、§8.5 触发器、§8.7、§11 新增端点、§13 G4–G7、§15.1
* ADR: 0010 · CONTEXT 新词: Local single-node mode、Workspace

## 问题

本地单机模式没有 Azure Monitor。Security Admin 看不到同步是否按时发生、队列是否积压、dead-letter 有什么、
数据库有没有备份、审计链是否完整。唯一的办法是看 Worker 日志或直接查库，后者违反铁律 5。

## 范围

做：System 页（仅 Security Admin）、支撑它的 admin 端点、`backup` CLI 与每日调度、Overview 页头的最后同步时间。
不做：Application / Workflow 注册向导（另开 spec）、PAT 凭据（另开 spec，是本页「GitHub 连接」模块的前置）。

## 方案

### 数据

| 变更 | 说明 |
|---|---|
| `sync_state` | 已有。补键：`reconcile.last_success_at`、`reconcile.consecutive_failures`、`consistency.last_run_at`、`consistency.last_result`、`backup.last_success_at`、`backup.last_path` |
| `jobs` | 已有。只读查询 + 单条重试（重置 `attempts`、`next_run_at`、状态 pending，写审计） |
| 备份文件 | `backend/backups/sscc-YYYYMMDD.db`，`VACUUM INTO`；保留 30 份；目录加入 `.gitignore` |

### API（全部 Security Admin，其他角色 404）

| 方法 / 路径 | 响应 | 审计 |
|---|---|---|
| `GET /api/admin/sync-status` | 凭据类型与是否配置、rate limit 剩余与重置时间、最近 API 错误；reconcile 最近 / 下次 / 回看窗口 / 连续失败；consistency 最近时间与结果；数据库路径、大小、WAL 大小、Alembic 版本；Artifact 目录大小与文件数；最近备份时间 | 否 |
| `POST /api/admin/sync` `{ "lookback_hours": 48 \| 168 }` | 入队 reconcile 任务，返回 job id；已有 pending 同类任务时返回现有 id | `admin.sync_requested` |
| `GET /api/admin/jobs?status=` | 各状态计数、最久等待时长、dead-letter 列表（类型、键、错误、次数、最后时间） | 否 |
| `POST /api/admin/jobs/{id}/retry` | 仅 dead；返回更新后的 job | `admin.job_retried` |
| `POST /api/admin/backup` | 同步执行 `VACUUM INTO`，返回路径与大小；超过 30 秒改为入队 | `admin.backup_requested` |
| `GET /api/admin/audit-chain` | 已有 | 已有 |
| `GET/POST/DELETE /api/admin/holidays` | 已有 | 已有 |

错误：GitHub 未配置时 `sync-status.github.configured=false`，`POST /sync` 返回 409 与原因，不返回 5xx。

### 页面 `/system`

侧栏新增导航项 System，仅 Security Admin 可见；非管理员直达 URL 得到 Not found。
页面头只有标题 `System`。无副标题。工作区分两列（`grid-main-side` 不适用，用等宽两列，≤ 1280px 单列）。

| 模块 | 内容 | 操作 | 六态 |
|---|---|---|---|
| GitHub | 凭据类型、已配置、rate limit 剩余 / 重置、最近错误 | Test connection | 未配置显示 `Not configured`，不显示 0 remaining |
| Sync | 最近 reconcile、下次、回看窗口、连续失败、最近 consistency 与结果 | Sync now · Backfill 7 days | 从未同步显示 `Never`；失败态用 `--bad` |
| Jobs | pending / running / done / dead 计数，最久等待；dead-letter 表（类型、错误、次数、最后时间） | 单条 Retry | 无 dead 显示 `EmptyState`「No dead-letter jobs」 |
| Storage | 数据库路径、大小、WAL、Alembic 版本、Artifact 目录大小与文件数、最近备份 | Backup now | 无备份显示 `Never` + `--warn` |
| Integrity | 审计链校验结果、首个断点、不一致 Run 列表 | Verify now | 通过显示 `Intact` |
| Holidays | 香港公众假期 + 公司假期 | Add · Delete | — |

Overview 页头右侧徽标：`Last sync 14:32 HKT · Healthy / Delayed / Failing`，点击进 `/system`。
健康判定：距上次成功 ≤ 2 × 周期 = Healthy；≤ 24h = Delayed；否则或连续失败 ≥ 3 = Failing。

### 调度 / CLI

| 项 | 说明 |
|---|---|
| `python -m sscc.worker backup` | 执行一次备份，打印路径 |
| Scheduler | 每日 03:00 HKT 备份（consistency check 之后），结果写 `sync_state` |
| 保留 | 删除第 31 份起的最旧备份 |

## 验收标准

1. 非 Security Admin 访问 `/system` 与所有 `/api/admin/*` 得到 404。
2. 未配置 GitHub 时页面显示 `Not configured`，`Sync now` 不可点且解释原因（`title`）；配置后点击入队并在 Jobs 模块看到任务。
3. 人为让 reconcile 失败 3 次，Overview 徽标变 Failing，System 页连续失败计数为 3。
4. 一条 dead job 点 Retry 后状态为 pending，审计事件 `admin.job_retried` 存在。
5. `Backup now` 生成文件；用该文件还原后 `verify-audit-chain` 与 `consistency-check` 通过（PRD §15.1 第 8 条）。
6. 页面无副标题、无解释性文字；1280px 视口工作区 ≥ 80%；无内联样式新增。
7. 所有数字位置在数据未就绪时显示 `—` 或 `Never`，没有 0。

## 测试策略

* 后端：每个端点的 RBAC 负向测试；`sync` 幂等；`retry` 仅 dead；`backup` 后文件可打开且 `PRAGMA integrity_check` 为 ok；备份保留数。
* 前端：`SystemPage` 渲染测试覆盖「未配置」「Failing」「无 dead-letter」三态；Overview 徽标三种健康态。
* 浏览器：1280 / 1440 两个宽度截图核对工作区比例与无副标题。

## 工单

| # | 工单 | 阻塞于 | 验证方式 |
|---|---|---|---|
| 1 | 最小闭环：`GET /api/admin/sync-status` 只返回数据库路径与 Alembic 版本 → `/system` 页显示这两项，侧栏入口按角色显示 | — | 浏览器 + RBAC 测试 |
| 2 | `sync_state` 键 + reconcile / consistency 写入 + Sync 模块 + `POST /sync` | 1 | 测试 + 浏览器 |
| 3 | Jobs 端点 + 模块 + Retry | 1 | 测试 |
| 4 | `backup` CLI + 调度 + 端点 + Storage 模块 | 1 | 还原演练 |
| 5 | Integrity 模块（复用 audit-chain）+ Holidays 模块（复用 holidays） | 1 | 浏览器 |
| 6 | GitHub 模块 + Test connection | PAT spec | 测试 |
| 7 | Overview 最后同步徽标 | 2 | 前端测试 |

## 未决

| 问题 | 建议 | 谁定 |
|---|---|---|
| `Backup now` 同步还是入队 | 同步，超 30 秒改入队 | 技术 |
| 备份目录位置（同盘 / 异盘） | 可配置 `SSCC_BACKUP_DIR`，默认同盘，文档提示异盘 | Security/IT |
| 公司假期编辑是否需要双人 | 否，写审计即可 | Security/IT |
| Test connection 是否消耗 rate limit | 调用 `/rate_limit`，不计入配额 | 技术 |
