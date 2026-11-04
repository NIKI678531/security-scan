# ADR 0010 — 本地单机运行模式

* Status: Accepted (2026-11-04)
* Related: [ADR 0001](0001-architecture-and-stack.md)（Azure 目标形态，本 ADR 不取代它）、[PRD](../PRD.md) §2 / §8 / §13 / §14、
  `backend/sscc/config.py`
* 待决：PRD D4（过渡还是长期）、D5（Worker 所在机器）、D6（是否多人访问）

## Context

ADR 0001 定义的 Azure 形态（Azure SQL、Blob、Storage Queue、Entra、GitHub App、Container Apps）尚未部署：
GitHub App 未安装、Entra 组未配置、无 Azure 环境。与此同时 `datafabric2` 的 Artifact 只保留 7 天，
不尽快开始采集就会永久丢失结果。代码已经通过环境变量支持 SQLite / 本地文件 / 数据库队列 / 免登录，
但这一运行形态从未被记录为决策，只散落在 README 与 PRD 中。

## Decision

| 维度 | 本地单机模式 | 切换方式 |
|---|---|---|
| 数据库 | SQLite 单文件，WAL，绝对路径 | `SSCC_DATABASE_URL` |
| 原始 Artifact | 本地目录 `.sscc-blobs/`，内容寻址只写一次 | `SSCC_BLOB_BACKEND=local` |
| 队列 | `jobs` 表 | `SSCC_QUEUE_BACKEND=database` |
| 同步 | 仅轮询（15 分钟），Webhook 关闭 | 无公网入口 |
| GitHub 凭据 | Fine-grained PAT（Actions: Read、Metadata: Read，≤ 90 天）优先；GitHub App 保留 | `SSCC_GITHUB_TOKEN`（待实现，PRD G1） |
| 身份 | `SSCC_AUTH_MODE=none`，匿名 = Security Admin | 仅 `dev` / `test` 环境允许；UAT / Production 启动时拒绝（待实现，PRD G3） |
| 监听 | API 与前端只绑定 `127.0.0.1` | |
| 通知 | `log` 模式 | `SSCC_NOTIFICATION_MODE` |
| 进程 | API + 单个 Worker + Vite / nginx | 同一台常开机器 |

约束：

* 同一时间只运行一个 Worker；数据库与 Artifact 目录不得放在 OneDrive / 网络共享。
* SQLite 必须补齐与 Azure SQL 等价的只追加触发器（PRD G5）和每日 `VACUUM INTO` 备份（PRD G6）。
* Demo 合成库与真实库分文件（`sscc-demo.db` / `sscc-dev.db`），不得混用（PRD D2）。
* 业务代码不得出现 `if sqlite:` 分支；方言差异只允许出现在 migrations 与 `db.py`。
* 任何从本地模式回到 Azure 形态的改动不需要新 ADR；任何让本地模式成为长期生产形态的决定需要新 ADR 取代本文件。

## Consequences

* 采集可以立即开始，不被 Azure 与 Entra 的审批阻塞。
* 本机停机超过 7 天会丢失期间 Artifact；System 页（`docs/specs/0001-system-page.md`）是本地模式的可观测性替代品。
* 免登录意味着只能单人本机使用；多人访问必须切到 `entra`。
* 两套部署形态共用代码，测试矩阵必须同时覆盖 SQLite 与 Azure SQL 方言（CI 当前只跑 SQLite）。
