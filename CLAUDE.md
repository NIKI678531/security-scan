# SSCC — Security Scan Control Center

内部安全整改工作台。它**不扫描**：从 GitHub Actions 拉取安全 workflow 的原始 SARIF / JSON，并接受人工上传
GitHub 上没有的检测结果（ADR-0032），变成有责任人（Application Owners）、有期限、有证据、可审计的 Finding。
目标功能边界（PRD 1.15，ADR-0030 / 0031 / 0032 / 0033 / 0034 / 0035，spec 0014–0016 待批准；代码仍是四页、四角色，实施前以现有代码为准）：
三个页面 Overview / Findings / Reports（报告，没有审计页签）+ 管理后台（只对平台管理员与管理员），外加详情页（Run 详情 `/findings/runs/:id`、Application Detail `/applications/:id`）。
Overview 不放整改看板、Run health 或 CI / CD / UAT Pipeline 状态；Findings 的问题列表按应用分组、组内「待整改 | 已完成」两列，
含按应用下载的整改包（一个应用一个、含全部待整改问题，卡片不勾选）与按应用的「批量调整 Priority / SLA」（没有逐条批量更新，没有工作字段），
另有 Scan Runs 与「上传扫描结果」；问题详情与运行详情不放整改包。

本文件只放每次开工都必须生效的内容；细节全部在 `docs/`，用链接。保持 200 行以内。

## 常用命令

```bash
# backend（Python 3.12 + uv）
cd backend && uv sync --extra dev && cp .env.example .env      # SSCC_AUTH_MODE=password（ADR 0029）
uv run alembic upgrade head && uv run sscc-seed --demo
uv run sscc-auth set-password <名字.姓氏> --grant-admin       # 首个平台管理员；其他人在管理后台（原权限门户）开通
uv run sscc-api                                             # API 127.0.0.1:8001，dev 下 /api/docs
uv run python -m sscc.worker run                              # 常驻 Worker（可选）
uv run ruff check sscc tests migrations && uv run mypy sscc && uv run pytest

# frontend（React 18 + TS strict + Vite）
cd frontend && npm install && npm run dev                     # http://localhost:5173
npm run typecheck && npm run lint && npm run test && npm run build
```

提交前两组命令必须全绿。CI 另跑 Semgrep / Trivy / pip-audit / npm audit / Gitleaks / 镜像扫描。

## 仓库结构

| 路径 | 内容 |
|---|---|
| `backend/sscc/` | FastAPI API、Worker、Parser、Finding 引擎、`system/`（本地模式运维）同一 Python 包 |
| `backend/migrations/` | Alembic；`backend/registry/` Application Registry JSON |
| `frontend/src/` | `pages/` 页面 · `components/` 复用组件 · `api/` client/hooks/types · `lib/` 工具 · `styles/` 样式 |
| `docs/PRD.md` | 需求真相源（效力最高） |
| `docs/plan/implementation-plan.md` | 原始实施计划（PRD 未覆盖时生效） |
| `docs/adr/` | 架构决策记录，只增不改 |
| `docs/specs/` | 每个需求一份实施 spec，含验收标准 |
| `docs/design/design-system.md` | 设计系统真相源；`frontend/src/styles/tokens.css` 是唯一 token 来源 |
| `docs/architecture.md` | 现状 ↔ 目标架构落差与迁移顺序 |
| `CONTEXT.md` | 领域词汇表，遇到术语先查这里 |
| `security-scan/` | Codex Security skill（被接入应用使用，不是 SSCC 自身代码） |

## 铁律

1. SSCC 不扫描、不写 GitHub。代码中不得出现任何 GitHub 写接口；不需要 Contents 权限。
2. HTML / Markdown 报告不是数据源（ADR-0006）。统计只认 SARIF / JSON 原件与人工确认入库的手动记录；PDF 只能先解析为
   待确认草稿、经人逐条确认后入库，草稿不进任何统计；AI 抽取未获批前不得启用（ADR-0032）。
3. **DQ 异常不得显示为 0。** `dq_status` 不是 `passed` / `passed_with_warnings` 的 Run，在任何页面、
   图表、KPI、导出里都显示状态文案，不显示数字。前端数字展示统一走 `count-or-status` 规则
   （`docs/design/design-system.md` §状态）。
4. Observation 事实字段不可改写；`audit_events`、`status_history`、`priority_changes`、
   `exception_decisions`、`observation_corrections` 只追加（ADR-0003 / 0005）。
5. 禁止直接 SQL 改业务表。合法写入路径只有 Worker / API / CLI 三条。
6. 所有写操作带 `row_version` 乐观锁、request ID 与审计事件。
7. 授权只在服务端做，越权一律 404。扫描器文本只按纯文本渲染（ESLint 已禁 `dangerouslySetInnerHTML`）。
8. 时间：库存 UTC，显示 HKT，工作日按香港日历 + 公司假期。
9. 新代码一律 TypeScript / 带类型注解的 Python。禁止 `any`、`unknown`、无理由的 `# type: ignore`
   和 `eslint-disable`。
10. 设计：颜色、字号、间距、圆角、阴影只能用 `tokens.css` 变量；新代码禁止内联 `style={{}}`
    （布局临时值也不行，加类）；severity 色只表达严重度。页面不加副标题、不加解释性小字，
    工作区宽度 ≥ 80%（ADR-0011）。
11. Secret 只存脱敏值和带密钥 hash；日志不含 token；`.env`、`*.db`、`.sscc-blobs/` 永不提交。
12. 权限按「功能 × 应用」判定：三个角色（平台管理员 / 管理员 / 应用负责人）的功能可在管理后台按角色或按人（个人调整）调整，数据范围按角色分配；
    页面由查看类功能推导，不按角色写死；`manage_access` 锁定在平台管理员，`maintain_application` / `maintain_owners` 不能授予应用负责人
    （应用负责人没有管理后台），其余功能都可下放；管理员的数据范围二选一：全部应用 / 指定应用（ADR-0031 / 0033 / 0034 / 0035、spec 0015）。
    不得把 Run health 或三条 Pipeline 状态加回 Overview，也不得把 Findings 收敛成纯 Run Monitoring（ADR-0022 D2–D3）。

## 工作流（每个新需求）

1. **grill**：先读 `docs/PRD.md` 对应小节和 `CONTEXT.md`，追问未决项，答案写进 ADR / CONTEXT.md。
2. **spec**：`docs/specs/NNNN-<name>.md`（模板见 `docs/specs/README.md`），验收标准可执行。
3. **tickets**：竖切全栈的工单，第一张是最小闭环，标注阻塞关系。
4. **implement**：spec 批准前不写代码；测试先行；每张工单收尾跑两组命令；页面类用浏览器核对。
5. **review**：双轴——「符合铁律与编码规范」「忠实实现 spec」分开报告。

## 干活前先读

- 改页面 → `docs/PRD.md` §6 对应小节 + ADR-0022 / 0030 / 0033 / 0034 + spec 0010 / 0014 + `docs/design/design-system.md`
- 改 API / 表 → `docs/PRD.md` §7–§11、`docs/field-dictionary.md`、`docs/rbac-matrix.md`
- 改 Parser / DQ / Fingerprint / 手动上传 → `docs/input-contract.md`、`docs/fingerprint-generation-rules.md`、ADR-0008 / 0021 / 0032 / 0034、spec 0009 / 0016、`docs/runbooks/parser-release-rollback.md`
- 改 SLA / 状态机 / 提醒 / Priority → `docs/sla-policy.md`、ADR-0020 / 0021 / 0031 D11、ADR-0034 D3 / D5、spec 0009、`backend/sscc/findings/projection.py` `sla.py`
- 改 Owner / 角色 / 功能权限 / 数据范围 → ADR-0014 / 0031 / 0033 / 0034、spec 0015、`docs/rbac-matrix.md`
- 本地模式 / 部署 → ADR-0010、`docs/architecture.md`；数据库本地为 SQLite（`backend/.env.example`），线上 SQL 只改 `SSCC_DATABASE_URL`，迁移必须同时适用 SQLite 与 MSSQL
- 不认识的术语 → `CONTEXT.md`

## 保鲜

- 每次人工纠错 → 在本文件追加一条铁律或在对应 doc 补一句。
- 引入新术语 → `CONTEXT.md`。推翻旧决策 → 新 ADR 标注「取代 ADR-000x」，旧的不删。
- 改 PRD 口径 → 先 PRD + ADR，后代码。commit message 引用 spec / ADR 编号。
