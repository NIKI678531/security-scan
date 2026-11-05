# CONTEXT.md — SSCC 领域词汇表

唯一词汇表。`docs/PRD.md` §4、`docs/field-dictionary.md`、`frontend/src/lib/vocab.ts` 中的术语以本文件为准；
英文为代码和界面用词，中文为文档用词。新增术语先写这里，再写代码。

## 对象

| 术语 | 含义 | 代码位置 |
|---|---|---|
| Application | 被管理的业务系统，稳定 ID（如 `datafabric2`）。`tracking_mode` 为 `official` 或 `dry_run`；dry-run 不计入正式 KPI | `applications` |
| Application Owners | 每个 Application 1–2 位责任人，是责任与权限的唯一来源；只有 Security Admin 可修改，整组替换并写审计 `application.owners_changed`（ADR 0014） | `application_owners` · `sscc/ownership/` |
| Owner group（Owner 组合） | 按 Owner oid 有序组合形成的统计单位。双 Owner 的 Application 作为一个组合行，不拆给两人重复计数；无 Owner 的应用归入空组合 | `GET /api/applications/owner-workloads` |
| Owner migration required | 迁移或 Registry 加载时无法完整确定 Owners 的应用标记，仅管理员处理；成功指定 Owners 后清零。非退役且 active / official 的此类应用会阻止 Schema 清理迁移 `0004` | `applications.owner_migration_required` |
| Portfolio item | 每个 Application 的统一统计行：Owners、30 d progress、Open critical / high / medium、Backlog、Overdue、SLA met、Closed 30 d、Scans。Overview、Run 监测分组、Applications 共用 | `ApplicationPortfolioItem` · `sscc/overview/portfolio.py` |
| Remediation board | Applications 页按 Application 分隔的 Finding 看板；每个 App 大卡片内有 To do / In progress / Done 三个 lane | `GET /api/applications/remediation-board` |
| Remediation lane | Finding Status 的只读展示分组：New/Triage/Reopened → To do；In remediation/Ready for retest → In progress；关闭与例外态 → Done；首屏 20 条，可显式 Load more | spec 0003 / 0004 |
| Run monitoring group | Findings 页的 Application → required workflow → Runs 三级只读监测结构；Application 与 workflow 展开状态均写 URL | `GET /api/scan-runs/groups` · spec 0004 |
| Workflow run history | 某条 required workflow 在所选时间与状态筛选下的所有分支 Runs；与未过滤的最新默认分支 Run health 分开 | `GET /api/scan-runs?workflow_id=` |
| Repository / Environment / Workflow | Application 下登记的 GitHub 仓库、环境（UAT / Production）、必需扫描 workflow（带预期频率和 Artifact 契约） | `repositories` · `environments` · `workflows` |
| Registry | Application 及其仓库、环境、workflow 的 JSON 登记文档，由 `sscc-seed --registry` 导入 | `backend/registry/*.json` · `sscc/registry.py` |
| Scan Run | 一次 GitHub Workflow Run（含 attempt） | `scan_runs` |
| Artifact | Run 上传的 zip。首次下载按 SHA-256 内容寻址落盘，之后不可改 | `artifacts` · blobstore |
| Artifact Parse | 一个 Parser 版本对 Artifact 中一个文件的一次解析 | `artifact_parses` |
| Observation | 某次 Run 对某个问题的一次观测。事实字段不可改写，只有 `finding_id` 随 Merge / Split 变化 | `observations` |
| Observation Correction | 对 Observation 归属的追加式修正记录 | `observation_corrections` |
| Finding | 跨 Run 按指纹去重后的「一个持续存在、需要管理的问题」，携带状态、优先级、SLA；责任人为所属 Application 的 Owners。编号显示为 `F-000123` | `findings` |
| Fingerprint | Finding 的身份。带 `fingerprint_version`；升级算法不改旧 ID（ADR-0004） | `sscc/ingestion/fingerprint.py` |
| Evidence | 整改证据：PR、commit、部署、配置、扫描复测、人工验证、备注 | `evidence` |
| Exception | 四类例外：False Positive、Risk Accepted、Duplicate、Invalidated，需审批 | `exception_requests` · `exception_decisions` |
| Saved View | 用户保存的页面筛选；新 Run 监测 View 使用 `page=scan_runs`，旧 `page=findings` View 不兼容但保留 | `saved_views` |
| Assignment | 已退役的逐条分派历史。只读保留，不再写入、不再授权（ADR 0014） | `assignments` |
| Job | Worker 的一个持久化任务（如 `INGEST_RUN`），带去重键、重试次数、dead-letter | `jobs`（ADR-0002） |

## 严重度与状态

| 术语 | 含义 |
|---|---|
| Scanner Severity | 扫描器原始严重度，不可改 |
| Business Priority | Triage 后的业务优先级：Critical / High / Medium / Low / Info，改动写 `priority_changes`。组合统计中未 Triage 的 Finding 用 Scanner Severity 暂代 |
| Finding Status | `new → triage → in_remediation → ready_for_retest → closed`；`closed → reopened → triage`；例外态 `false_positive` / `risk_accepted` / `duplicate` / `invalidated` |
| Assigned (legacy) | 已退役的 `assigned` 状态。迁移时转为 `in_remediation`；`status_history` 中的历史记录不改写，Timeline 显示此文案；历史回放时视为 Open |
| Start remediation | Triage → In remediation 的动作，Application Owner 或 Security Admin 执行 |
| Open | 状态属于 new / triage / in_remediation / ready_for_retest / reopened |
| Reopen | 已关闭 Finding 的同一指纹再次出现时由系统自动执行，保留历史 |
| Closure blockers | 关闭前仍缺的条件：修复证据、复测或人工验证记录、Ready for Retest 提交记录 |
| Four-eyes | Risk Accepted 需该 Application 的一位 Owner + Security/IT 双人审批，有效期 ≤ 365 天 |

## 统计口径

| 术语 | 含义 |
|---|---|
| 30 d progress | `t0 = now − 30 d`。`total` = t0 时仍 Open 的 Finding（按 `status_history` 回放）＋ `first_seen_at ∈ (t0, now]` 的 Finding；`completed` = 其中当前为 `closed` 的数量；重开未关、例外状态不计完成；`total = 0` 时 `rate = null`，显示 `—` |
| SLA met | 90 天窗口内关闭且有修复到期日的 Finding 中按期关闭的 `met / total` |
| Scans | 必需 workflow 中 `fresh` 的数量 / 必需总数（`healthy_required / required_total`）、30 天内 Run 数（`runs_30d`）、最差 Freshness |
| 分子分母累加 | 任何组合汇总（Owner 组合、Overview KPI）累加分子与分母后再算比率，禁止平均百分比 |
| Run health | 每条必需 workflow 一行：最新默认分支 Run 的 Run progress、Result、Conclusion、DQ Status。Overview 可展开最近 30 天最多 5 条异常 Run；Findings 另以 Workflow run history 展开筛选后的全部 Runs |
| Run progress | Run 的四步进度 Workflow / Artifact / Import / DQ，每步 `done` · `warn` · `active` · `failed` · `skipped` · `pending`，由现有状态字段映射，不伪造百分比 |
| Run result | 该 Run 有效 Observation 按 Scanner Severity 的计数；仅已导入且 DQ 正常时有值，DQ 异常显示 `⊘ Not counted` |

## 数据质量

| 术语 | 含义 |
|---|---|
| DQ Status | Run 级数据质量状态：`pending` · `passed` · `passed_with_warnings` · `missing_artifact` · `unsupported_schema` · `partial_import` · `failed` · `not_applicable` |
| DQ 异常 | `missing_artifact` / `unsupported_schema` / `partial_import` / `failed`。Run 被隔离，不计入统计，**页面显示状态而不是 0** |
| Not Applicable | 产出 Artifact 的 Job 全部被跳过（如 Daily workflow 当天无 PRD 发布）。算「按时触发」，不算 Missing，不算 0 |
| Missing Artifact | Run 完成超过 30 分钟仍无应有 Artifact |
| Partial Import | 原始记录数 ≠ 解析数 |
| Quarantine（隔离） | DQ 异常的 Run 不生成 Observation、不更新 Finding 和 KPI |
| Preliminary | 非默认分支（PR / feature）的观测，不进入正式指标 |
| Copy artifact | Registry 标记为 `copy` 的 Artifact：只存档不解析，避免同一扫描计数两次（ADR-0008） |
| Required when jobs | Artifact 仅在对应 Job 运行时才被要求（ADR-0008） |
| Marker | `*.marker.json`、`post-uat-pentest-report.json` 等伴随文件，只用于交叉核对计数 |
| In-source suppression | 源码内的 `nosemgrep` 等抑制标记。仍作为 Finding 追踪直到批准 False Positive（PRD D3 待确认） |
| Freshness | 必需 workflow 的新鲜度：`fresh` / `stale` / `missing` / `dq_failed` |

## 流程与时间

| 术语 | 含义 |
|---|---|
| Reconcile | 定时（15 分钟）按 workflow 列出最近 Run 并入队的同步过程 |
| Consistency check | 每日 02:00 HKT：回看 7 天 reconcile、重新计数 Observation、校验审计链 |
| Replay | 用当前 Parser 重新解析已落盘的 Artifact，幂等、审计；旧 parser 版本被取代而非重复 |
| Import local | 离线导入手工下载的 Run JSON + Artifact 目录，走同一条处理路径 |
| Ownership migration | 一次性、幂等的 CLI `worker migrate-ownership`（默认 dry-run，`--apply` 执行）：映射 Owners、退役 Assignment 与 `assigned`、撤销旧授权、修正 Saved View（ADR 0014） |
| SLA 两条时钟 | 确认时限（acknowledge）与修复时限（remediate）；AI Review 的修复时钟从 Security/IT 确认开始 |
| Fix clock start | 当前修复 SLA 周期起点；普通 Finding 首次发现，AI Review 确认，重开或 Risk Acceptance 到期时重置 | `findings.fix_clock_started_at` |
| SLA State | `on_track` · `due_soon` · `overdue` · `paused` · `met` · `missed` · `none` |
| HK business day | 香港公众假期 + 公司假期之外的工作日，存 `holidays` |
| Audit event / Hash chain | 每个写操作一条追加式审计记录，`prev_hash → hash` 链接（ADR-0005） |
| Row version | 乐观锁版本号，冲突返回 409 |
| Request ID | 每个请求的追踪 ID，写入审计 |

## 角色

| 术语 | 含义 |
|---|---|
| Security Admin | Security/IT：Triage、定 Priority、关闭、审批例外、指定 Application Owners、重放、审计 |
| Application Owner | 应用负责人（`application_owners` 中的 1–2 人）：看本应用、开始整改、提交证据、申请复测、申请例外、作为 Owner 共同审批 Risk Acceptance、维护应用信息 |
| Assignee | **已退役**（ADR 0014）。原「工程师：整改、提交证据、申请复测」；`assignee` 授权已撤销，不再授予任何能力 |
| Management / Auditor | 只读组合统计、报表、审计 |
| Scope | 用户可见的 Application 集合；越权一律 404 |
| Persona switcher | dev 模式顶栏的身份切换器，仅本地 |

## 运行形态

| 术语 | 含义 |
|---|---|
| Local single-node mode（本地单机模式） | SQLite + 本地文件 Blob + 数据库队列 + 轮询 + 免登录（`SSCC_AUTH_MODE=none`）。ADR-0010。可观测性：Overview 同步徽标、Run health、Worker 日志与 CLI（System 页已按 ADR 0013 删除） |
| Azure target mode | Azure SQL + Blob + Storage Queue + Entra + GitHub App + Container Apps。ADR-0001 |
| Workspace（工作区） | 页面中除侧栏、顶栏之外的主内容区；设计要求 ≥ 视口 80%（ADR-0011） |
| Token | `tokens.css` 中的 CSS 变量，唯一的颜色 / 字号 / 间距来源 |
