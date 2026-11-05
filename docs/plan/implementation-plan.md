# Security Scan Control Center（SSCC）详细实施计划

> 版本：1.0  
> 状态：设计共识已确认，待实施  
> 编制日期：2026-11-03（Asia/Hong_Kong）  
> 首期范围：`csop-ai/datafabric2`
>
> **注意（2026-11-04）**：本计划中的 Assignee 角色、`assigned` 状态、逐条分派与 System / Scan Runs 页面已被
> [ADR 0013](../adr/0013-management-information-architecture.md)、[ADR 0014](../adr/0014-application-ownership-replaces-assignment.md)
> 取代（见 [spec 0002](../specs/0002-management-portfolio.md)）；与 PRD 冲突时以 PRD 为准。

## 1. 项目目标

SSCC 是供 IT、安全团队和各 Application Owner 使用的内部安全整改工作台，统一完成三个连续过程：

1. **Scan**：从 GitHub Actions 获取代码、依赖、Secret、DAST 和 AI Review 扫描运行及原始结果。
2. **Identify**：规范化不同扫描器的输出，生成可去重、可追溯的 Finding。
3. **Track**：完成分派、整改、SLA、例外审批、复测、关闭、重开和审计。

系统的核心目标不是再执行一次扫描，而是确保：

- 扫描是否按计划完成可以被证明；
- 识别结果不会因汇总或解析错误而丢失；
- 每个 Finding 都有明确责任人、状态、期限和证据；
- 管理层能够查看跨 Application 的风险、进度和逾期情况；
- 审计人员能够还原每次扫描及每次状态变化。

## 2. 已确认的产品决策

| 主题 | 已确认决策 |
|---|---|
| 产品名称 | Security Scan Control Center（SSCC），不使用副标题 |
| 首期接入 | `datafabric2` 的三条 GitHub Actions workflow |
| 扩展方式 | 数据模型从第一天支持多个 Application，首期验证后逐个接入 |
| 追踪粒度 | Finding 为主对象；每次扫描结果为 Observation |
| 数据来源 | GitHub API、Workflow Run、Artifact、SARIF、JSON、commit、branch 和 PR |
| HTML 定位 | 仅作为人工查看材料，不作为采集或统计数据源 |
| 产品形态 | 公司 SSO 保护的内部 Web Application |
| 前端 | React |
| 后端 | FastAPI |
| 数据库 | Azure SQL Database |
| 部署 | Azure Container Apps + Blob Storage + Key Vault |
| 身份 | Microsoft Entra ID SSO 与 Group 映射 |
| GitHub 访问 | 组织安装的只读 GitHub App |
| 界面语言 | 英文界面，保留中文说明能力 |
| 视觉风格 | 浅色、高信息密度企业工作台 |
| 首次上线 | Security/IT 与 `datafabric2` Owner 进行两周 UAT |

## 3. 范围

### 3.1 MVP 范围内

- 接入以下三条 workflow：
  - `CD Security Scan Release Pipeline`
  - `CI Security Build Pipeline`
  - `Daily UAT Security Scan and pentest pipeline`
- 导入成功、失败及安全门禁失败但已产生 Artifact 的 Workflow Run。
- 解析并规范化 SARIF 和 JSON；保存原始 Artifact。
- 支持 SAST、依赖、Secret、DAST 和 AI Review Finding。
- 跨运行去重，并将重复发现记录为 Observation。
- 支持 Finding 生命周期、Assignee、SLA、证据、复测和关闭。
- 支持 False Positive、Risk Accepted、Duplicate 和 Invalidated。
- 提供五个顶栏入口及详情钻取。
- 提供 Teams/邮件通知、CSV/PDF 导出及完整审计。
- 支持 Application Registry，为未来 Application 接入提供配置入口。

### 3.2 MVP 范围外

- 不执行安全扫描。
- 不修改源代码或配置。
- 不重跑 GitHub Workflow。
- 不创建或修改 GitHub Issue、PR 或 Check。
- 不自动修复漏洞。
- 不使用单一综合安全分数。
- 不支持复杂手机端编辑。
- 不支持多个 GitHub Organization。
- 不以 HTML 报告内容作为统计来源。

## 4. 总体架构

```mermaid
flowchart LR
    GHA[GitHub Actions] -->|Webhook| WH[Webhook Receiver]
    GHA -->|Runs & Artifacts API| RC[Reconciliation Worker]
    WH --> IQ[Ingestion Queue]
    RC --> IQ
    IQ --> DL[Artifact Downloader]
    DL --> BS[(Private Blob Storage)]
    DL --> PS[Versioned Parsers]
    PS --> DQ[Schema & Data Quality Validation]
    DQ --> NM[Normalizer & Fingerprint Engine]
    NM --> DB[(Azure SQL Database)]
    DB --> API[FastAPI]
    API --> UI[React Web App]
    EID[Microsoft Entra ID] --> UI
    EID --> API
    API --> NT[Teams / Email Notifications]
    KV[Key Vault] --> WH
    KV --> RC
    KV --> API
    AI[Application Insights / Azure Monitor] --- WH
    AI --- RC
    AI --- API
```

### 4.1 Azure 资源建议

| 资源 | 用途 |
|---|---|
| Azure Container Apps - Web | React 静态资源或 Web 前端容器 |
| Azure Container Apps - API | FastAPI、授权、业务逻辑及导出 |
| Azure Container Apps - Worker | Webhook、轮询、下载、解析和重放 |
| Azure Service Bus 或 Storage Queue | 解耦 Webhook、下载和解析任务 |
| Azure SQL Database | 结构化业务数据、状态和审计记录 |
| Azure Blob Storage | 原始 Artifact、导出文件和不可变证据 |
| Azure Key Vault | GitHub App 私钥、连接信息及通知凭据 |
| Microsoft Entra ID | SSO、Group 和用户身份 |
| Application Insights / Azure Monitor | 日志、指标、追踪和告警 |

### 4.2 环境

建立 Dev、UAT、Production 三套逻辑隔离环境：

- 使用不同数据库、Storage、Key Vault 和 Entra 配置；
- UAT 只接测试或明确授权的真实数据；
- 测试数据不得进入 Production；
- 部署配置通过环境变量和托管身份注入，禁止写入代码库。

## 5. GitHub 数据采集设计

### 5.1 输入对象

每次采集至少读取：

- Organization、Repository、Workflow ID 和 Workflow 名称；
- Workflow Run ID、Run number、event、status、conclusion；
- branch、commit SHA、关联 PR、actor；
- created、started、updated、completed 时间；
- Artifact ID、名称、大小、创建和过期时间；
- SARIF、JSON 及相关 Markdown 原始文件；
- Artifact 下载和解析结果。

### 5.2 同步方式

1. GitHub App Webhook 接收 workflow 完成事件。
2. Webhook 只校验签名、记录事件并写入队列，避免同步阻塞。
3. Worker 查询 Run 与 Artifact，等待 Artifact 可用后下载。
4. 每 15 分钟 reconciliation 最近运行，补回漏失 Webhook。
5. 每日执行一次完整一致性检查。
6. 所有操作必须幂等，可重复执行和安全重放。

### 5.3 唯一约束

建议至少建立以下唯一键：

- GitHub installation + repository ID；
- repository ID + workflow ID；
- repository ID + workflow run ID；
- workflow run ID + artifact ID；
- artifact ID + parser version + source record key；
- finding fingerprint version + fingerprint；
- scan run ID + finding ID + source record key。

### 5.4 GitHub App 最小权限

第一版只读：

- Metadata: Read；
- Actions: Read；
- Checks: Read；
- Pull requests: Read；
- Contents: Read，仅在解析位置或显示受控代码上下文确有需要时开启。

禁止写权限，禁止重跑 workflow、创建 Issue 或修改代码。

### 5.5 首期必须核实的输入事实

实施开始后，使用 GitHub App 在私有仓库中确认：

- 三条 workflow 的准确 ID、文件名和触发条件；
- Artifact 名称、文件结构、生成时点和保留期；
- SARIF/JSON schema 与工具版本；
- 失败 Run 是否仍上传 Artifact；
- branch、environment 和 Application 的映射规则；
-历史 Run 可以回溯到的最早日期。

这些是输入契约核实项，不改变本计划已确认的产品范围。

## 6. 解析与数据质量

### 6.1 解析器策略

每类输入使用独立、带版本的 Parser Adapter：

- Semgrep SARIF；
- Trivy SARIF/JSON；
- Gitleaks SARIF/JSON；
- ZAP JSON；
- AI Review JSON；
- 后续扫描器以插件方式增加。

解析器输出统一的 Canonical Observation DTO，同时保留原始字段快照。

### 6.2 强制数据质量检查

- Artifact 是否存在、可下载并可解压；
- 文件是否完整且能通过 schema 校验；
- 原始 result 数量与解析数量是否一致；
- severity 是否存在于 result、rule default 或工具特定字段；
- 文件位置、endpoint 或 package 信息是否可解析；
- 每条 Observation 是否能关联 Application、Repository 和 Scan Run；
- 相同 Run 重放后数量是否保持一致；
- 汇总数量是否与原始记录重新计算的结果一致。

已经观察到的具体风险必须进入自动化测试：**Semgrep SARIF 包含 13 条结果而 HTML 显示 0 条。** SSCC 必须从 SARIF rule defaults 等正确位置读取严重度；无法确认时标记 Data Quality Failed，绝不能显示为零风险。

### 6.3 异常状态

| 状态 | 含义 | 系统行为 |
|---|---|---|
| Missing Artifact | Run 未找到预期 Artifact | 重试并通知 Platform/IT |
| Unsupported Schema | 文件存在但 schema 不受支持 | 保存原件，停止写入 Finding |
| Partial Import | 仅部分记录解析成功 | 隔离本次导入，不更新正式统计 |
| Data Quality Failed | 数量、严重度或映射校验失败 | 不展示为零问题，进入错误队列 |
| Stale | 超出配置的预期扫描频率 | 在 Overview 和 Application 中告警 |

Parser 修复后可以按 Artifact ID 和 parser version 幂等重放。

## 7. 规范化 Finding 与指纹

### 7.1 核心原则

- Finding 表示一个持续存在并需要管理的问题。
- Observation 表示某次 Scan Run 对该问题的一次观测。
- Observation 不可改写，只能追加更正记录。
- Finding 保存当前业务状态和最新聚合值。
- 原始扫描器 ID 和证据永远保留。

### 7.2 建议指纹组成

| 类型 | 建议指纹字段 |
|---|---|
| SAST | repository、rule/CWE、normalized file、symbol、semantic context |
| Secret | repository、secret type、normalized file、masked secret fingerprint |
| Dependency | repository、package ecosystem、package、advisory/CVE、manifest |
| DAST | application、environment、normalized endpoint、method、parameter、rule/CWE |
| AI Review | repository、category/CWE、affected component、location、normalized semantic signature |

禁止将明文 Secret 放入指纹或数据库。

### 7.3 版本与人工处理

- 每个指纹保存 `fingerprint_version`。
- 升级算法不得直接改写历史 Finding ID。
- 系统产生疑似 Duplicate 建议，由 Security/IT 确认合并。
- 合并保留主 Finding 与被合并 Finding 的完整历史。
- 拆分产生新 Finding，并记录来源和操作者。

### 7.4 Branch 与 Environment 规则

- 默认分支 Finding 进入正式整改 Backlog。
- PR/feature branch 结果作为预发布 Observation，不直接污染正式指标。
- 合并默认分支后再关联或生成正式 Finding。
- DAST Finding 绑定 environment，不合并 UAT 与 Production。
- 不同环境的共同 Root Cause 可以关联，但必须分别关闭。

## 8. 核心数据模型

### 8.1 主要实体

| 实体 | 关键字段 |
|---|---|
| Application | stable ID、name、status、business owner、technical owner、SLA tier |
| Repository | GitHub repository ID、org、name、default branch、Application ID |
| Environment | name、type、Application ID、active flag |
| Workflow | GitHub workflow ID、name、expected cadence、required flag |
| ScanRun | run ID、workflow、commit、branch、PR、status、conclusion、timestamps |
| Artifact | artifact ID、name、hash、blob URI、schema、parser version、retention |
| Finding | stable ID、fingerprint、type、current severity、business priority、status |
| Observation | Finding、ScanRun、raw severity、location、evidence、source record key |
| Assignment | Finding、assignee、assigned by、start/end time |
| Evidence | type、URI、hash、visibility、submitted by、timestamp |
| StatusHistory | from/to status、actor、reason、timestamp |
| ExceptionApproval | type、requester、approvers、reason、expiry、decision |
| Notification | event type、recipient、channel、delivery status、dedupe key |
| UserRole | Entra object ID、global role、Application scope |
| AuditEvent | actor、action、target、before/after digest、request ID、timestamp |

### 8.2 索引建议

- Finding：Application + status + business priority；
- Finding：assignee + status + due date；
- Finding：fingerprint + fingerprint version；
- Observation：Finding + observed time；
- ScanRun：repository + workflow + completed time；
- ScanRun：data quality status + completed time；
- StatusHistory：Finding + timestamp；
- AuditEvent：Application + timestamp、actor + timestamp；
- Notification：dedupe key + delivery status。

### 8.3 删除原则

- 不允许硬删除 Finding、Observation、审批、状态和审计记录。
- 错误记录标记为 Invalidated，并填写原因。
- Application 退役后保留历史但停止采集。
- 数据保留期到达后使用审批过的归档/销毁作业，并记录审计事件。

## 9. Finding 生命周期

### 9.1 主状态流

```mermaid
stateDiagram-v2
    [*] --> New
    New --> Triage
    Triage --> Assigned
    Assigned --> InRemediation
    InRemediation --> ReadyForRetest
    ReadyForRetest --> Closed
    Closed --> Reopened
    Reopened --> Triage
    Triage --> FalsePositive
    Triage --> RiskAccepted
    Triage --> Duplicate
    RiskAccepted --> Triage: Expired
```

### 9.2 自动与人工动作

系统可自动：

- 创建 New；
- 更新 First Seen、Last Seen 和 Observation；
- 标记 Reopened；
- 计算到期、临近 SLA 和逾期；
- 使已到期 Risk Accepted 返回 Triage。

系统不可自动：

- 将 Finding 设为 False Positive；
- 批准 Risk Accepted；
- 关闭 Finding；
- 降低 Business Priority；
- 删除审计历史。

### 9.3 关闭条件

关闭前必须存在：

- 修复 PR、commit、部署或配置证据；
- 对应扫描器复测，或 Security/IT 的人工验证记录；
- Ready for Retest 的提交人和时间；
- Security/IT 关闭人、关闭理由和时间。

相同指纹再次出现时自动 Reopen，并保留之前的关闭历史。

### 9.4 例外

- False Positive：Security/IT 审批和理由必填。
- Risk Accepted：Application Owner 与 Security/IT 共同审批，到期日必填。
- Duplicate：必须关联主 Finding。
- Invalidated：仅用于数据错误，并要求管理员理由。
- Risk Accepted 到期后自动回到 Triage，并重新计算通知。

## 10. 严重度、优先级与 SLA

### 10.1 双轨字段

- `Scanner Severity`：原始 Observation 的不可变值。
- `Business Priority`：Triage 后用于业务整改排序的值。

任何 Business Priority 调整必须记录原值、新值、理由、操作人和时间。

### 10.2 时限

| Priority | 确认时限 | 修复时限 |
|---|---:|---:|
| Critical | 1 个香港工作日 | 7 日 |
| High | 3 个香港工作日 | 30 日 |
| Medium | 7 个香港工作日 | 60 日 |
| Low | 14 个香港工作日 | 90 日 |
| Info | 按 Backlog 管理 | 不设置强制修复时限 |

- 界面统一显示 Asia/Hong_Kong 时间，同时保存原始 UTC。
- 工作日计算使用香港日历，并允许管理员维护公司假期。
- 严重度升高触发重新通知；严重度降低不自动延长原 SLA。
- AI Finding 的确认时限从发现开始，修复时限从 Security/IT 确认开始。

## 11. 权限模型

### 11.1 角色

| 能力 | Security Admin | Application Owner | Assignee | Management/Auditor |
|---|:---:|:---:|:---:|:---:|
| 跨 Application 查看 | 是 | 否 | 否 | 按授权只读 |
| Triage / Business Priority | 是 | 申请/建议 | 否 | 否 |
| 分派 | 是 | 本 Application | 接受/转交申请 | 否 |
| 更新整改状态 | 是 | 是 | 是 | 否 |
| 提交证据 | 是 | 是 | 是 | 否 |
| 请求复测 | 是 | 是 | 是 | 否 |
| 关闭 | 是 | 否 | 否 | 否 |
| False Positive 审批 | 是 | 否 | 否 | 否 |
| Risk Accepted 审批 | 是 | 共同审批 | 否 | 否 |
| 策略及 Application 配置 | 是 | 维护本 Application 信息 | 否 | 否 |
| 导出 | 是 | 本 Application | 本人范围 | 按授权 |

### 11.2 授权要求

- Entra ID Group 映射全局角色。
- Application Registry 映射 Application 范围。
- 所有 API 必须服务端授权；禁止只靠前端隐藏。
- 导出、证据下载和敏感代码展开均记录审计。
- Owner 和 Assignee 默认不能查看其他 Application。

## 12. 前端信息架构

顶栏固定五个入口：

1. `Overview`
2. `Scan Runs`
3. `Findings`
4. `Applications`
5. `Reports & Audit`

Application Detail 和 Finding Detail 通过列表钻取进入，并提供面包屑导航。

### 12.1 Overview

- 扫描覆盖状态；
- Open Critical/High；
- 逾期 Finding；
- SLA 达标率；
- 新增、关闭和重开趋势；
- 严重度与状态分布；
- Application 风险及整改进度排名；
- 最近失败、Missing Artifact 和 Data Quality Failed；
- 图表点击后跳转到带筛选条件的 Findings 或 Scan Runs。

### 12.2 Scan Runs

列包括：Application、Repository、Workflow、branch、commit、environment、开始/完成时间、conclusion、Artifact 状态、导入数量、数据质量状态和错误原因。

- 可跳转 GitHub 原始 Run；
- 可查看 Artifact 清单和 parser version；
- 授权管理员可发起幂等重放；
- 不在 SSCC 展示完整 GitHub Job 日志。

### 12.3 Findings

默认打开当前用户负责且未关闭的问题。建议列：

- Business Priority / Scanner Severity；
- Application；
- Finding title 与 type；
- scanner/source；
- status；
- assignee；
- first seen / last seen；
- due date / overdue days；
- latest PR 或 commit。

支持关键词、多条件筛选、URL 可分享筛选、排序、分页和保存个人视图。

### 12.4 Applications

每行显示：Owner、扫描新鲜度、Open Critical/High、总 Backlog、逾期数、SLA 达标率、30 日新增/关闭量和最近部署。

Application Detail 包含：

- 风险趋势；
- 必需 Workflow 覆盖；
- Findings 状态与严重度；
- Owner、Assignee 与升级联系人；
- Repository、Environment 和通知配置；
- 近期活动和审计记录。

### 12.5 Reports & Audit

- 管理月报；
- SLA 与逾期报告；
- Risk Acceptance 清单；
- Finding 状态变化；
- 关闭证据报告；
- Audit Event 查询；
- CSV/PDF 导出。

导出带生成者、时间、筛选条件、数据覆盖范围和 `Internal Confidential` 水印。敏感代码默认排除。

### 12.6 Finding Detail

- 原始标题、描述、类别和 scanner；
- 文件、组件、package 或 endpoint 位置；
- 影响、建议和受控证据；
- 所有 Observation；
- 状态时间线；
- Owner、Assignee、SLA 和逾期情况；
- 关联 PR、commit 和部署；
- 整改说明、复测结果和审批记录；
- 合并、拆分、重开和例外历史。

### 12.7 交互限制

- 允许批量分派、设置 Business Priority 和请求复测。
- 禁止批量关闭、批量 False Positive 和批量 Risk Accepted。
- 普通分派可行内编辑。
- 复测、例外、Invalidated 和 Closed 必须使用表单并明确确认。
- 桌面端优先，平板支持查看与简单操作，手机只查看关键告警。

## 13. FastAPI 模块与 API 草案

### 13.1 后端模块

- `identity`：Entra token 验证和用户上下文；
- `authorization`：全局及 Application scope 权限；
- `applications`：Application Registry；
- `github`：GitHub App、Webhook 和 API client；
- `ingestion`：队列、下载、parser 和重放；
- `findings`：去重、状态、SLA 和证据；
- `approvals`：False Positive 和 Risk Accepted；
- `notifications`：Teams、邮件和去重；
- `reports`：CSV/PDF 和管理报表；
- `audit`：追加式审计；
- `health`：依赖、同步新鲜度和数据质量。

### 13.2 API 分组

| 方法/路径 | 用途 |
|---|---|
| `GET /api/overview` | Portfolio KPI 和趋势 |
| `GET /api/scan-runs` | 查询 Scan Run |
| `GET /api/scan-runs/{id}` | Run、Artifact 和数据质量详情 |
| `POST /api/scan-runs/{id}/replay` | 管理员幂等重放 |
| `GET /api/findings` | Finding 工作队列 |
| `GET /api/findings/{id}` | Finding 完整详情 |
| `POST /api/findings/{id}/assign` | 分派 |
| `POST /api/findings/{id}/transition` | 受控状态流转 |
| `POST /api/findings/{id}/evidence` | 提交证据 |
| `POST /api/findings/{id}/retest` | 请求复测 |
| `POST /api/findings/{id}/exceptions` | 例外申请 |
| `POST /api/exceptions/{id}/decision` | 审批例外 |
| `GET /api/applications` | Application 列表 |
| `GET /api/applications/{id}` | Application 详情 |
| `GET /api/reports/*` | 报告及导出 |
| `GET /api/audit-events` | 审计查询 |
| `POST /api/webhooks/github` | GitHub Webhook |
| `GET /health/live` | 进程存活 |
| `GET /health/ready` | 依赖就绪 |

所有写操作支持 request ID、审计事件和乐观并发控制。

## 14. 通知与升级

### 14.1 触发事件

- 新 Critical/High；
- Business Priority 升高；
- 临近 SLA；
- 已逾期；
- Ready for Retest；
- Finding Reopened；
- Risk Accepted 即将到期或已经到期；
- Workflow Stale、Missing Artifact 或 Data Quality Failed；
- GitHub 同步连续失败。

### 14.2 渠道

- Teams：即时操作提醒；
- Email：正式逾期、审批和升级；
- 看板：所有通知的权威状态和历史。

### 14.3 去重与降噪

- 事件 + Finding/Run + recipient + notification window 构成 dedupe key；
- 状态无变化时不重复发送；
- 支持每日摘要，但 Critical 可即时发送；
- 记录发送、失败、重试和最终放弃状态。

## 15. 安全与合规控制

- 所有流量使用 TLS。
- Azure 资源优先使用 Managed Identity。
- Key Vault 保存 GitHub App 私钥及第三方凭据。
- 数据库、Blob 和 Queue 禁止公共访问。
- Blob 下载使用短期授权，默认禁止匿名链接。
- 日志不得记录 token、Secret 或完整敏感代码。
- Secret Finding 只能保存脱敏值和不可逆 fingerprint。
- 导出遵循 RBAC，并记录审计。
- API 实施输入验证、速率限制、CSRF/安全 Header 和严格 CORS。
- Webhook 必须验证 GitHub 签名和 delivery ID。
- 审计记录采用追加式写入，并监控异常删除或篡改。
- 上线前对 SSCC 自身执行 SAST、依赖、Secret、DAST 和权限测试。

## 16. 数据保留、备份和恢复

| 数据 | 保留建议 |
|---|---|
| Finding、状态、审批、审计 | 7 年 |
| 原始 Artifact | 至少 1 年，之后可转低成本存储 |
| 应用运行日志 | 依公司政策，建议 90–180 日 |
| 导出文件 | 短期保存，建议 7–30 日后自动删除 |

MVP 目标：

- 可用性：99.5%；
- RPO：24 小时；
- RTO：8 小时；
- Azure SQL 启用时间点恢复；
- Blob 启用版本控制或软删除；
- 定期执行恢复演练并记录结果。

## 17. 可观测性

### 17.1 业务指标

- Run 获取延迟；
- Artifact 下载延迟；
- Run 到 Finding 可见的端到端延迟；
- 各 parser 成功率和失败率；
- 原始/解析记录数量差；
- Duplicate 与手工 merge/split 比率；
- 通知成功率；
- Open、Overdue、MTTR 和 SLA 达标率。

### 17.2 技术指标

- API p50/p95/p99 延迟和错误率；
- Worker queue depth 和重试次数；
- SQL 连接、阻塞和慢查询；
- Blob、GitHub API 和 Entra 依赖错误；
- Container restart、CPU 和 memory；
- Webhook 签名失败和异常访问。

### 17.3 告警

- Webhook 或 reconciliation 连续失败；
- 队列积压超过阈值；
- 必需 Workflow 超时未见新 Run；
- parser 错误率或数量差异常；
- GitHub API rate limit 接近耗尽；
- DB/Storage/Key Vault 不可用；
- 未授权访问或异常批量导出。

## 18. 分阶段实施

以下阶段时长是阶段窗口而非简单相加工期；部分前后端、基础设施和测试工作可以并行。若由 2 名全栈工程师、0.5 名 QA，配合兼职 Security SME 与 Platform Engineer 实施，建议以约 12–16 个日历周作为初步范围；单人实施通常需要约 20–28 个日历周，并应在 Phase 0 后按真实 Artifact 和企业审批周期重新估算。

### Phase 0：输入契约与项目启动（3–5 个工作日）

任务：

- 获取 GitHub App 安装和只读权限；
- 核实三条 workflow、触发条件、Artifact、schema 和保留期；
- 收集至少一组成功、失败和门禁失败样本；
- 确认 Application/Repository/Environment 映射；
- 建立 ADR、威胁模型、字段字典和验收样本集；
- 确认 Azure Subscription、Resource Group、网络和 Entra Group。

退出条件：三个 workflow 的输入契约已记录，样本可重复解析。

### Phase 1：工程基础与 Azure 基础设施（5–7 个工作日）

任务：

- 建立 React、FastAPI 和 Worker 工程；
- 建立 lint、type check、unit test、build 和安全检查；
- 编写 Bicep/Terraform 基础设施；
- 建立 Dev 环境的 Container Apps、Azure SQL、Blob、Queue 和 Key Vault；
- 配置 Entra 应用注册、Managed Identity 和日志；
- 建立数据库迁移机制。

退出条件：Dev 环境可以登录，API、DB、Queue 和 Blob 健康检查通过。

### Phase 2：身份、RBAC 与 Application Registry（5–7 个工作日）

任务：

- 实现 Entra token 验证；
- 实现四类角色及 Application scope；
- 实现 Application、Repository、Environment 和 Workflow 配置；
- 建立审计事件基础设施；
- 编写跨 Application 越权自动化测试。

退出条件：授权矩阵通过，`datafabric2` 注册完成。

### Phase 3：GitHub 采集与原始数据保存（7–10 个工作日）

任务：

- 实现 GitHub App 鉴权和 API client；
- 实现 Webhook 签名验证和 delivery 去重；
- 实现 Run/Artifact 查询、下载、hash 和 Blob 保存；
- 实现 15 分钟 reconciliation 和每日一致性检查；
- 实现重试、dead-letter 和管理员重放；
- 回溯当前可获取的历史 Run。

退出条件：三条 workflow 的 Run 和 Artifact 可稳定、幂等地进入系统。

### Phase 4：Parser、数据质量与 Finding Engine（8–12 个工作日）

任务：

- 实现 SARIF 通用 parser 及工具 adapter；
- 实现 ZAP 与 AI Review JSON parser；
- 实现 schema/数量/severity 校验；
- 实现 Canonical Observation；
- 实现 versioned fingerprint 和 Finding/Observation 聚合；
- 实现 branch/environment 规则；
- 使用 Semgrep 13 条但 HTML 为 0 的样本建立回归测试。

退出条件：样本原始数量与数据库 Observation 完全一致，重复导入不产生重复记录。

### Phase 5：Finding 工作流与 SLA（7–10 个工作日）

任务：

- 实现状态机和 transition guard；
- 实现分派、证据、复测、关闭和重开；
- 实现 False Positive、Risk Accepted、Duplicate 和 Invalidated；
- 实现香港工作日历和 SLA 计算；
- 实现状态、审批和证据审计。

退出条件：端到端整改场景和权限限制全部通过自动化测试。

### Phase 6：五个页面及详情钻取（10–15 个工作日）

任务：

- 建立顶栏、全局筛选、错误及空状态；
- 实现 Overview；
- 实现 Scan Runs；
- 实现 Findings 工作队列；
- 实现 Applications 和 Application Detail；
- 实现 Reports & Audit；
- 实现 Finding Detail；
- 实现分页、排序、保存视图和 URL 筛选；
- 实现可访问的 severity/status 视觉系统。

退出条件：五个顶栏页面和详情流可完成 UAT 主任务。

### Phase 7：通知、报告和导出（5–8 个工作日）

任务：

- Teams 和 Email provider；
- 事件去重、摘要、重试和升级；
- CSV/PDF 导出；
- 水印、权限过滤和导出审计；
- 管理月报、逾期和 Risk Acceptance 报告。

退出条件：通知及导出与权限、审计一致。

### Phase 8：安全加固与 UAT 准备（5–7 个工作日）

任务：

- 威胁模型复核；
- SAST、依赖、Secret 和 DAST；
- 性能、恢复、授权和数据泄露测试；
- 编写运行手册、用户手册和 UAT 脚本；
- 建立 Production 基础设施和发布审批。

退出条件：没有未处理 Critical/High，UAT 环境和脚本就绪。

### Phase 9：两周 UAT 与上线（10 个工作日 + 发布窗口）

任务：

- Security/IT 与 `datafabric2` Owner 执行 UAT；
- 每日比对 GitHub 原始结果和 SSCC；
- 调整 fingerprint、字段映射和交互；
- 完成缺陷修复和回归；
- Production backfill、发布和监控；
- 完成运营交接和上线复盘。

退出条件：第 20 节验收标准全部通过并签署。

## 19. 测试策略

### 19.1 单元测试

- 每个 parser 与 schema 版本；
- severity fallback；
- fingerprint 稳定性；
- branch/environment 规则；
- SLA 与香港假期；
- transition guard 和审批条件；
- notification dedupe；
- RBAC policy。

### 19.2 Contract 与集成测试

- GitHub Webhook payload；
- GitHub Runs/Artifacts API；
- Artifact 下载、hash、Blob 和 replay；
- Entra token 与 Group；
- Azure SQL migration；
- Teams 和 Email sandbox。

### 19.3 端到端测试

至少覆盖：

1. 新 Run 产生新 Finding；
2. 次日同一问题只增加 Observation；
3. 修复后请求复测并关闭；
4. 关闭问题再次出现并重开；
5. Risk Accepted 到期回到 Triage；
6. Artifact 缺失不显示零问题；
7. schema 不支持时隔离并重放；
8. Owner 无法读取其他 Application；
9. 敏感证据不会进入未授权导出；
10. 重复 Webhook 不重复入库。

### 19.4 性能目标

- 常用列表和 Overview API p95 小于 2 秒；
- 普通筛选结果首次渲染小于 3 秒；
- Run 完成至 Finding 可见目标小于 15 分钟；
- 支持至少 100 个 Application、500 个 Repository、每日 1,000 个 Run、累计 100 万 Observation；
- 大型 Artifact 通过流式下载和后台解析处理。

### 19.5 安全测试

- IDOR 和跨 Application 越权；
- 导出及证据下载绕过；
- Webhook 伪造和重放；
- 恶意 SARIF/JSON、压缩炸弹和路径穿越；
- Stored XSS、CSV injection 和 Markdown/HTML 注入；
- Secret 泄露、日志脱敏和权限提升；
- GitHub App 权限核查。

## 20. MVP 验收标准

必须全部满足：

- 三条 `datafabric2` workflow 的 Run 和 Artifact 可稳定导入；
- 成功、失败和门禁失败 Run 均按规则进入系统；
- SARIF/JSON 原始数量与 Observation 数量一致；
- severity 能从正确字段或 rule default 解析；
- 数据异常不会显示成零漏洞；
- 重复 Run、Artifact 或 Webhook 不重复入库；
- 重复 Finding 正确形成多次 Observation；
- 五个顶栏页面和详情钻取可用；
- SLA、RBAC、审批、证据、复测、关闭和重开可用；
- Teams/Email 通知与 CSV/PDF 导出可用；
- 未授权用户无法读取或导出其他 Application 数据；
- 审计可还原所有状态、审批和导出活动；
- 备份恢复演练成功；
- SSCC 自身没有未接受的 Critical/High 安全问题；
- 两周 UAT 完成并获得 Security/IT 与 `datafabric2` Owner 签署。

## 21. 运营模型

| 责任方 | 主要职责 |
|---|---|
| Security/IT | 风险政策、Triage、关闭、例外审批、SLA 和审计 |
| Platform/IT | Azure 运行、GitHub 集成、监控、备份、恢复和事故处理 |
| Application Owner | Application 映射、整改计划、责任人和证据准确性 |
| Assignee | 修复、状态更新、PR/commit、证据和复测申请 |
| Management/Auditor | 只读监督、报告和合规检查 |

应建立以下运行手册：

- GitHub 同步失败；
- Missing Artifact；
- Unsupported Schema；
- Data Quality Failed；
- GitHub rate limit；
- 数据库或 Storage 故障；
- Parser 发布与回滚；
- Finding merge/split；
- 权限申请与离职回收；
- 数据泄露或异常导出；
- 备份恢复。

## 22. 后续 Application 接入流程

每个新 Application 按模板完成：

1. 创建稳定 Application ID；
2. 指定业务负责人、技术负责人和升级联系人；
3. 映射 Repository、默认分支和 Environment；
4. 选择必需 Workflow 和预期频率；
5. 配置 SLA tier、通知和 Entra Group；
6. 采集历史样本并验证 parser；
7. 执行 dry run，不写入正式 KPI；
8. Owner 确认 Finding 映射和去重；
9. 开启正式追踪并记录接入日期。

## 23. 主要风险与缓解

| 风险 | 影响 | 缓解措施 |
|---|---|---|
| 私有 workflow schema 变化 | 导入失败或漏报 | 版本化 parser、contract test、原始 Artifact、Data Quality Failed |
| HTML 汇总错误 | 错误显示零风险 | 只解析原始 SARIF/JSON，强制数量和 severity 校验 |
| AI Finding 不稳定 | 跨日重复或错误合并 | 版本化语义指纹、人工 merge/split、保留 Observation |
| GitHub Webhook 丢失 | 扫描未进入看板 | 15 分钟 reconciliation + 每日完整检查 |
| Artifact 过期 | 无法回溯和复测 | 首次采集即保存私有 Blob，记录 hash 和来源 |
| 权限配置错误 | 跨 Application 数据泄露 | 服务端 RBAC、负面授权测试、导出审计 |
| 通知过多 | 用户忽略风险 | 事件去重、摘要、只对变化发送、分级升级 |
| 状态被人为美化 | 风险提前关闭 | 独立复测、Security/IT 关闭、追加式审计 |
| 指纹算法升级 | 历史 Finding 断裂 | fingerprint version 和显式映射，不改写旧 ID |
| 规模增长 | 查询和趋势变慢 | 分页、索引、预聚合、异步报告和容量测试 |

## 24. 建议交付物清单

- 产品需求与本实施计划；
- 系统上下文、容器和数据流图；
- 威胁模型；
- GitHub 输入契约与样本目录；
- API OpenAPI 文档；
- Azure 基础设施代码；
- 数据库 schema 与迁移；
- Parser contract 与测试样本；
- React Web Application；
- FastAPI 与 Worker；
- RBAC 矩阵和权限测试；
- UAT 脚本及验收记录；
- 运维、事故和恢复手册；
- Application onboarding 模板；
- 上线及回滚计划。

## 25. 第一周行动清单

1. 确定 Product Owner、Security SME、Platform Owner 和 `datafabric2` Owner。
2. 创建只读 GitHub App 并安装到 `datafabric2`。
3. 导出三条 workflow 的 YAML、近 30–90 日 Run 元数据和可用 Artifact 样本。
4. 建立成功、失败、门禁失败和异常 schema 的黄金测试样本集。
5. 确认 Azure Subscription、网络、DNS、Entra Group 和资源命名标准。
6. 建立前端、API、Worker、infra 和文档目录。
7. 确认 Azure SQL 数据模型及 migration 工具。
8. 完成 GitHub 输入契约、初版威胁模型和 ADR。
9. 建立 CI：lint、test、type check、build、SAST、dependency 和 secret scan。
10. 召开 Phase 0 退出评审，确认是否进入正式开发。

## 26. 计划完成定义

本计划进入实施前，应由以下角色共同确认：

- Security/IT Product Owner；
- Platform/IT Owner；
- `datafabric2` Application Owner；
- 技术负责人；
- UAT 负责人。

任何涉及范围、权限、关闭标准、数据保留或 GitHub 写权限的变更，必须形成新的决策记录并重新评估验收标准。
