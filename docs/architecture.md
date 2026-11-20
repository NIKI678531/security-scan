# SSCC 架构：现状 ↔ 目标

> 2026-11-04 基于 `main`（`1c6a36b`）生成。目标架构来自 [ADR-0001](adr/0001-architecture-and-stack.md) 与
> [实施计划](plan/implementation-plan.md) §4；当前运行形态来自 [ADR-0010](adr/0010-local-single-node-mode.md)。
> 架构大改（Azure 上线、前端样式迁移完成）后重新生成本文件。
> 2026-11-04 按 [spec 0002](specs/0002-management-portfolio.md) / ADR 0013 / 0014 更新：四个导航页、Application Owners、System 页删除。
> 2026-11-17 目标页面与权限按 [spec 0010](specs/0010-v2-functional-scope-and-page-access.md) / ADR 0022 更新：
> 四角色、角色专属导航、Overview 无 Run health / Pipeline 状态，Findings 同时包含 Finding 管理和 Scan Runs。

## 1. 逐层映射

| 层 | 目标（ADR-0001） | 现状代码 | 缺口 | 迁移顺序 |
|---|---|---|---|---|
| 前端 | React + TS + Vite，单源经 nginx 代理 `/api` | `frontend/src/`：四个导航页 + 详情页；当前 Overview 仍有 Run health，Findings 仍偏纯 Run Monitoring | 缺 Spec 0010 的角色专属导航、Overview 收敛、Findings 列表、Applications 整改包 / 完成反馈与最新范围；类型未从 OpenAPI 生成 | ① Spec 0010 页面闭环 ② 契约类型生成 |
| API | FastAPI，服务端授权，审计 | `sscc/api/*.py`；现有 `/api/run-health`、`/api/findings/groups`、`/api/applications/owner-workloads`、`PUT owners` | Overview 契约需移除 `run_health`；缺 Application-scoped 整改包与四角色页面包；`AUTH_MODE=none` 未限制环境 | Spec 0010 工单 1–6 |
| 身份 | Entra JWT + Auth Gateway + 四角色页面包 + Application Scope | `identity/entra.py` `dev.py` `dependencies.py`；当前主要是 Security Admin / Owner / Auditor，Owner 由 `application_owners` 解析 | 缺 Dashboard Admin、IT Head、页面组合、视角切换与门户管理；`none` 只应在 dev / test | Spec 0010 工单 1、7 |
| 采集 | Webhook + 15 分钟轮询 → 队列 → 下载 → 解析 | `github/client.py`（App 令牌）、`github/webhook.py`、`worker.py` 调度、`ingestion/pipeline.py` | PAT 凭据缺（PRD G1）；reconcile 回看固定 48h（G9）；本地无 Webhook | ① PAT ② 回看窗口「自上次成功，上限 7 天」 |
| 队列 | `jobs` 表 + Storage Queue 唤醒 | `ingestion/queue.py`：claim / retry / dead-letter | dead-letter 无 UI、无产品内重试（System 页按 ADR 0013 删除，PRD G15） | 需要时另开受控 CLI |
| 存储 | 私有 Blob，内容寻址 | `blobstore.py`：`LocalBlobStore` / `AzureBlobStore` 同一 Protocol | Artifact 目录无增量备份 | 备份 CLI 扩展 |
| 解析 / DQ | 版本化 Parser，fail-closed | `ingestion/parsers/`（SARIF、Trivy、Gitleaks、ZAP、Claude、Codex）、`quality.py`、`contract.py` | ZAP / Claude 真实样本尚未入 fixtures | 下次 PRD 发布后补样本 |
| Finding 引擎 | 指纹 + Observation 不可改 + 状态机 | `ingestion/engine.py` `fingerprint.py`；`findings/states.py`（`new → triage → in_remediation → ready_for_retest → closed`，无 `assigned`）`lifecycle.py` `sla.py` `sweeps.py` | — | 稳定 |
| Ownership | Application Owners 1–2 人，唯一责任与授权来源（ADR 0014） | `sscc/ownership/service.py`、`sscc/ownership/migration.py` | Owner 配置权限需从 Security Admin 收敛到 Dashboard Admin；存量库仍按附录 B 迁移 | spec 0010 |
| 组合统计 | Overview 指标 / 趋势 / Application List / 热点 / 异常；Applications Owner 视图 | `sscc/overview/portfolio.py`、`run_health.py`、`metrics.py` | 旧 Run health 仅兼容，Overview 不再消费；缺 Spec 0010 指标和异常契约 | spec 0010 |
| 数据库 | Azure SQL + 只追加触发器 | SQLAlchemy 2 + Alembic（head `0004`：`0003` `application_owners`，`0004` 带守卫的旧字段清理）；`db.py` 用 `with_variant` 处理方言 | SQLite 无触发器（G5）；忙等待超时未配置（G11）；URL 相对路径（G8）；compose 卷与本地库不一致（G10） | 一张「SQLite 加固」工单 |
| 通知 | Teams + Graph，去重 | `notifications/service.py` `dispatch.py`；`log` / `live` | 未对真实 Teams / Graph 验证 | Azure 时 |
| 报表 | 7 份 CSV / PDF，水印，审计 | `reports/service.py` | — | 稳定 |
| 运维可观测 | App Insights + Azure Monitor | `telemetry.py`；本地健康检查、备份、Worker 日志与 CLI；System 页已删除 | Overview 只提示业务运行异常，不承担 Run health 控制台；dead-letter / 备份无产品内可视化 | Spec 0010 + PAT spec |
| 基础设施 | Bicep + Container Apps | `infra/`（编译通过，未部署） | 未部署 | 取决于 PRD D4 |

## 2. 关键接缝

| 接缝 | 位置 | 规则 |
|---|---|---|
| 前端 ↔ API | `frontend/src/api/client.ts` `hooks.ts` `types.ts` | 页面只通过 hooks 取数；`types.ts` 应由 OpenAPI 生成，手写只是过渡 |
| API ↔ 领域 | `sscc/api/*` 只做鉴权、校验、调用 service；业务规则在 `findings/` `ingestion/` `reports/` | router 不含 SQL |
| 存储后端 | `BlobStore` Protocol、`queue.py` `_signal`、`config.is_sqlite` | 方言与后端差异只允许出现在这三处和 migrations |
| GitHub 凭据 | `GitHubClient._Token` | PAT 支持在此加，不改调用方 |
| 调度 | `worker.py Scheduler.schedule` | 新定时任务（备份）在此注册，CLI 子命令同步加 |
| 枚举文案 | `frontend/src/lib/vocab.ts` ← `CONTEXT.md` | 新枚举先进 CONTEXT.md |

## 3. 测试矩阵

| 层 | 现有 | 缺 |
|---|---|---|
| Parser / DQ / 指纹 | `test_parsers` `test_archive_and_fingerprint` `test_input_contract` | ZAP / Claude 真实样本 |
| 端到端场景 | `test_e2e_scenarios`（21） | 本地模式：停机 3 天补齐、备份还原、只追加触发器（PRD §15.1） |
| API / RBAC / 并发 | `test_api` `test_audit_and_reports` `test_ownership` `test_portfolio` `test_system` | — |
| SLA / 日历 | `test_sla` | — |
| 前端组件 / 页面 | `components.test.tsx` `format.test.ts`；spec 0002：`overview` `findings` `applications` `routes` 测试 | 其余页面渲染测试 |
| 迁移 | spec 0002：`test_ownership_migration`（CLI）、`test_migrations`（Alembic 升降级与守卫） | Azure SQL 方言 |
| 契约 | 无 | OpenAPI → 类型生成后，用生成类型做编译期契约；或为每个 GET 写响应形状测试 |
| 浏览器 | 无 | 页面类工单用浏览器核对；e2e 框架暂不引入 |

## 4. 迁移顺序

1. 工程规范落盘（本 PR）：CLAUDE.md、CONTEXT.md、design.md、ADR-0010/0011/0012、specs 机制。
2. SQLite 加固工单：绝对路径、busy timeout、只追加触发器、compose 卷对齐（G5 / G8 / G10 / G11）。
3. PAT 凭据 + reconcile 回看窗口（G1 / G9），打通真实采集；Demo 库改名隔离（D2）。
4. ~~System 页（spec 0001）~~ 已完成后按 ADR 0013 删除页面与 `/api/admin/*`；Worker 备份、一致性检查、审计链校验与 `/api/system/health` 保留。
4a. ~~管理者视角改版（spec 0002）~~：Application Owners、组合统计、Findings 合并 Runs、四个导航页；存量库按 PRD 附录 B 执行 `0003` → `migrate-ownership` → `0004`。
5. OpenAPI 类型生成，替换手写 `types.ts`。
6. 页面存量样式迁移随各页工单完成；全部清零后 ESLint 内联样式规则升 error。
7. Azure 部署（取决于 D4）：Entra、GitHub App、Container Apps，按 `infra/README.md` 与 `release-and-rollback.md`。
