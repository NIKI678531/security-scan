# SSCC 架构：现状 ↔ 目标

> 2026-11-04 基于 `main`（`1c6a36b`）生成。目标架构来自 [ADR-0001](adr/0001-architecture-and-stack.md) 与
> [实施计划](plan/implementation-plan.md) §4；当前运行形态来自 [ADR-0010](adr/0010-local-single-node-mode.md)。
> 架构大改（Azure 上线、前端样式迁移完成）后重新生成本文件。
> 2026-11-04 按 [spec 0002](specs/0002-management-portfolio.md) / ADR 0013 / 0014 更新：四个导航页、Application Owners、System 页删除。
> 2026-11-17 目标页面与权限按 [spec 0010](specs/0010-v2-functional-scope-and-page-access.md) / ADR 0022 更新：
> 四角色、角色专属导航、Overview 无 Run health / Pipeline 状态，Findings 同时包含 Finding 管理和 Scan Runs。
> 2026-11-20 v2 实施后重写「现状」列：Spec 0008 / 0009 / 0010 / 0011 / 0012 已落地（见各 spec「实施记录」）。

## 1. 逐层映射

| 层 | 目标（ADR-0001） | 现状代码 | 缺口 | 迁移顺序 |
|---|---|---|---|---|
| 前端 | React + TS + Vite，单源经 nginx 代理 `/api` | `frontend/src/`：登录页、四个业务页 + Finding / Run / Application 详情、权限门户；`i18n/`（zh-CN 默认、en）；样式类沿用原型 `docs/design/prototype/index.html` | 类型未从 OpenAPI 生成 | ① 契约类型生成 |
| API | FastAPI，服务端授权，审计 | `sscc/api/*.py`：`auth` `identity` `overview` `findings` `scan_runs` `applications` `reports` `gateway` `system` | — | — |
| 身份 | Entra JWT + Auth Gateway + 四角色页面包 + Application Scope | `identity/`：`entra` `dev` `accounts`（企业账号解析）`passwords` `credentials`（管理员开通的 argon2id 密码，ADR 0029）`sessions`（HttpOnly Cookie 会话、锁定）`dependencies`（角色 × 页面组合 × Scope，`X-SSCC-Role` 服务端校验）；`authorization/policy.py` | Entra 未在真实租户验证；过渡期 `password` 模式无 MFA（已接受风险，ADR 0029 D13）；`none` / `dev` 只在 dev / test | Azure 时 |
| 采集 | Webhook + 15 分钟轮询 → 队列 → 下载 → 解析 | `github/client.py`（App 令牌）、`github/webhook.py`、`worker.py` 调度、`ingestion/pipeline.py` | PAT 凭据缺（PRD G1）；reconcile 回看固定 48h（G9）；本地无 Webhook | ① PAT ② 回看窗口「自上次成功，上限 7 天」 |
| 队列 | `jobs` 表 + Storage Queue 唤醒 | `ingestion/queue.py`：claim / retry / dead-letter；Run Detail「重放」走同一队列（幂等键） | dead-letter 无产品内列表（PRD G15） | 需要时另开受控 CLI |
| 存储 | 私有 Blob，内容寻址 | `blobstore.py`：`LocalBlobStore` / `AzureBlobStore` 同一 Protocol；整改包 ZIP 也存 Blob | Artifact 目录无增量备份 | 备份 CLI 扩展 |
| 解析 / DQ | 版本化 Parser，fail-closed | `ingestion/parsers/`（SARIF、Trivy、Gitleaks、ZAP、Claude、Codex）、`quality.py`、`contract.py`；`_identity_gate`：`identity_ambiguous` 隔离整次 Run | ZAP / Claude 真实样本尚未入 fixtures | 下次 PRD 发布后补样本 |
| Finding 引擎 | 三元组 Fingerprint + Scan Series 投影（ADR 0020 / 0021） | `ingestion/fingerprint.py`（`["v1", rule, finding, location]`）、`findings/projection.py`（Series × Snapshot × Binding，乱序 Run 触发 `replay_history`，差异写 `projection_corrected`）、`sla.py`（工作日 SLA）、`sweeps.py`；Worker `verify-projection` | — | 稳定 |
| Ownership | Application Owners 1–2 人，唯一责任与授权来源（ADR 0014） | `ownership/service.py`；Owner 配置只由 Dashboard Admin（`PUT /api/applications/{id}/owners`） | — | — |
| 组合统计 | Overview 指标 / 趋势 / Application List / 热点 / 异常；Applications 看板 | `analytics/`：`dataset`（按页面筛选装载事实）、`metrics`（KPI 与上期）、`runs`（运行异常、Pipeline 状态）、`insights` + `narrative`（服务端中英文模板，带引用）；`knowledge/`（中文说明知识库） | — | — |
| 数据库 | Azure SQL + 只追加触发器 | SQLAlchemy 2 + Alembic，head 为单一基线 `20261120_0001_v2_baseline`（revision `v2_0001`，取代 0001–0005，生产前切换，不迁移旧数据；旧库升级会明确失败）；只追加 / Observation 不可改触发器同时覆盖 MSSQL 与 SQLite；本地默认 `sqlite:///./sscc-v2.db`，线上改 `SSCC_DATABASE_URL` | 忙等待超时未配置（G11）；URL 相对路径（G8）；compose 卷与本地库不一致（G10） | 一张「SQLite 加固」工单；线上 SQL 配置时跑同一基线 |
| 通知 | Teams + Graph，去重 | `notifications/service.py` `dispatch.py`；`log` / `live`；发送结果写审计 | 未对真实 Teams / Graph 验证 | Azure 时 |
| 报表 | 周期对比 CSV / PDF，审计 | `reports/export.py`（CSV 防公式注入、reportlab PDF 中文字体）、`reports/audit_view.py`（Owner 只看自己 Application 与本人操作，ADR 0027） | — | 稳定 |
| 运维可观测 | App Insights + Azure Monitor | `telemetry.py`；`/api/system/health`（Dashboard Admin）、备份、Worker 日志与 CLI | dead-letter / 备份无产品内可视化 | PAT spec |
| 基础设施 | Bicep + Container Apps | `infra/`（编译通过，未部署） | 未部署 | 取决于 PRD D4 |

## 2. 关键接缝

| 接缝 | 位置 | 规则 |
|---|---|---|
| 前端 ↔ API | `frontend/src/api/client.ts` `hooks.ts` `types.ts` | 页面只通过 hooks 取数；`types.ts` 应由 OpenAPI 生成，手写只是过渡；写请求带 `X-SSCC-Request: 1`（CSRF） |
| API ↔ 领域 | `sscc/api/*` 只做鉴权、校验、调用 service；业务规则在 `findings/` `ingestion/` `analytics/` `applications/` `reports/` | 页面级读模型集中在 `analytics/dataset.py` |
| 存储后端 | `BlobStore` Protocol、`queue.py` `_signal`、`config.is_sqlite` | 方言与后端差异只允许出现在这三处和 migrations |
| GitHub 凭据 | `GitHubClient._Token` | PAT 支持在此加，不改调用方 |
| 调度 | `worker.py Scheduler.schedule` | 新定时任务在此注册，CLI 子命令同步加 |
| 文案 | `frontend/src/i18n/zh-CN.ts` / `en.ts`（键缺失编译失败）；服务端叙述在 `analytics/narrative.py` | 新枚举先进 CONTEXT.md |

## 3. 测试矩阵

| 层 | 现有 | 缺 |
|---|---|---|
| Parser / DQ / 指纹 | `test_parsers` `test_archive` `test_input_contract` `test_fingerprint` | ZAP / Claude 真实样本 |
| 投影 / 生命周期 | `test_projection`（首现、清除、再现、乱序纠正）、`test_live_ingestion` | 本地模式：停机 3 天补齐、备份还原 |
| 指标 / 叙述 / 知识库 | `test_metrics` `test_knowledge` | — |
| API / RBAC / 登录 | `test_access`（四角色、页面组合、越权 404、乐观锁）、`test_auth`（测试账号、锁定、会话、CSRF）、`test_pages`（各页契约）、`test_system` `test_registry` | — |
| 前端 | `src/test/`：`i18n` `format` `filters` `components`（count-or-status、Findings 无整改包）`routes`（登录门、角色导航） | 其余页面渲染测试 |
| 迁移 | 基线迁移在测试库上建表 | Azure SQL 方言 |
| 契约 | 无 | OpenAPI → 类型生成后，用生成类型做编译期契约 |
| 浏览器 | 无 | 页面类工单用浏览器核对；e2e 框架暂不引入 |

## 4. 迁移顺序

1. 工程规范落盘：CLAUDE.md、CONTEXT.md、design.md、ADR-0010/0011/0012、specs 机制。
2. SQLite 加固工单：绝对路径、busy timeout、compose 卷对齐（G8 / G10 / G11）。只追加触发器已随 v2 基线迁移完成（G5）。
3. PAT 凭据 + reconcile 回看窗口（G1 / G9），打通真实采集；Demo 库改名隔离（D2）。
4. ~~System 页（spec 0001）~~ 已按 ADR 0013 删除页面与 `/api/admin/*`；Worker 备份、一致性检查、审计链校验与 `/api/system/health` 保留。
4a. ~~管理者视角改版（spec 0002）~~ 已由 v2 取代。
4b. ~~v2（spec 0008–0012）~~：两状态生命周期、三元组 Fingerprint、四角色页面、中英文界面、登录页与权限门户。
5. OpenAPI 类型生成，替换手写 `types.ts`。
6. 线上 SQL：配置 `SSCC_DATABASE_URL` 后 `alembic upgrade head`，再 `sscc-seed --registry` 导入注册表。
7. Azure 部署（取决于 D4）：Entra、GitHub App、Container Apps，按 `infra/README.md` 与 `release-and-rollback.md`。
