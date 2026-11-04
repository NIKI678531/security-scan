# CONTEXT.md — SSCC 领域词汇表

唯一词汇表。`docs/PRD.md` §4、`docs/field-dictionary.md`、`frontend/src/lib/vocab.ts` 中的术语以本文件为准；
英文为代码和界面用词，中文为文档用词。新增术语先写这里，再写代码。

## 对象

| 术语 | 含义 | 代码位置 |
|---|---|---|
| Application | 被管理的业务系统，稳定 ID（如 `datafabric2`）。`tracking_mode` 为 `official` 或 `dry_run`；dry-run 不计入正式 KPI | `applications` |
| Repository / Environment / Workflow | Application 下登记的 GitHub 仓库、环境（UAT / Production）、必需扫描 workflow（带预期频率和 Artifact 契约） | `repositories` · `environments` · `workflows` |
| Registry | Application 及其仓库、环境、workflow 的 JSON 登记文档，由 `sscc-seed --registry` 导入 | `backend/registry/*.json` · `sscc/registry.py` |
| Scan Run | 一次 GitHub Workflow Run（含 attempt） | `scan_runs` |
| Artifact | Run 上传的 zip。首次下载按 SHA-256 内容寻址落盘，之后不可改 | `artifacts` · blobstore |
| Artifact Parse | 一个 Parser 版本对 Artifact 中一个文件的一次解析 | `artifact_parses` |
| Observation | 某次 Run 对某个问题的一次观测。事实字段不可改写，只有 `finding_id` 随 Merge / Split 变化 | `observations` |
| Observation Correction | 对 Observation 归属的追加式修正记录 | `observation_corrections` |
| Finding | 跨 Run 按指纹去重后的「一个持续存在、需要管理的问题」，携带状态、优先级、责任人、SLA。编号显示为 `F-000123` | `findings` |
| Fingerprint | Finding 的身份。带 `fingerprint_version`；升级算法不改旧 ID（ADR-0004） | `sscc/ingestion/fingerprint.py` |
| Evidence | 整改证据：PR、commit、部署、配置、扫描复测、人工验证、备注 | `evidence` |
| Exception | 四类例外：False Positive、Risk Accepted、Duplicate、Invalidated，需审批 | `exception_requests` · `exception_decisions` |
| Saved View | 用户保存的 Findings 筛选条件 | `saved_views` |
| Job | Worker 的一个持久化任务（如 `INGEST_RUN`），带去重键、重试次数、dead-letter | `jobs`（ADR-0002） |

## 严重度与状态

| 术语 | 含义 |
|---|---|
| Scanner Severity | 扫描器原始严重度，不可改 |
| Business Priority | Triage 后的业务优先级：Critical / High / Medium / Low / Info，改动写 `priority_changes` |
| Finding Status | `new → triage → assigned → in_remediation → ready_for_retest → closed`；`closed → reopened → triage`；例外态 `false_positive` / `risk_accepted` / `duplicate` / `invalidated` |
| Open | 状态属于 new / triage / assigned / in_remediation / ready_for_retest / reopened |
| Reopen | 已关闭 Finding 的同一指纹再次出现时由系统自动执行，保留历史 |
| Closure blockers | 关闭前仍缺的条件：修复证据、复测或人工验证记录、Ready for Retest 提交记录 |
| Four-eyes | Risk Accepted 需 Application Owner + Security/IT 双人审批，有效期 ≤ 365 天 |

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
| SLA 两条时钟 | 确认时限（acknowledge）与修复时限（remediate）；AI Review 的修复时钟从 Security/IT 确认开始 |
| SLA State | `on_track` · `due_soon` · `overdue` · `paused` · `met` · `missed` · `none` |
| HK business day | 香港公众假期 + 公司假期之外的工作日，存 `holidays` |
| Audit event / Hash chain | 每个写操作一条追加式审计记录，`prev_hash → hash` 链接（ADR-0005） |
| Row version | 乐观锁版本号，冲突返回 409 |
| Request ID | 每个请求的追踪 ID，写入审计 |

## 角色

| 术语 | 含义 |
|---|---|
| Security Admin | Security/IT：Triage、定 Priority、关闭、审批例外、配置、重放、审计 |
| Application Owner | 应用负责人：看本应用、分派、共同审批 Risk Acceptance |
| Assignee | 工程师：整改、提交证据、申请复测 |
| Management / Auditor | 只读报表、趋势、审计 |
| Scope | 用户可见的 Application 集合；越权一律 404 |
| Persona switcher | dev 模式顶栏的身份切换器，仅本地 |

## 运行形态

| 术语 | 含义 |
|---|---|
| Local single-node mode（本地单机模式） | SQLite + 本地文件 Blob + 数据库队列 + 轮询 + 免登录（`SSCC_AUTH_MODE=none`）。ADR-0010 |
| Azure target mode | Azure SQL + Blob + Storage Queue + Entra + GitHub App + Container Apps。ADR-0001 |
| Workspace（工作区） | 页面中除侧栏、顶栏之外的主内容区；设计要求 ≥ 视口 80%（ADR-0011） |
| Token | `tokens.css` 中的 CSS 变量，唯一的颜色 / 字号 / 间距来源 |
