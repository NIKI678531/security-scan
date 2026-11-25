# Spec 0016 — 手动上传扫描结果（含 PDF / Word 解析）与新增、删除应用

* Status: Done（2026-11-25 实施工单 1–5、8，工单 6 只有原件存证与模板框架、首个厂商模板等 D9，工单 7 等 D8；见「实施记录」；UAT 待签署。修订：2026-11-24，同日第二轮按 ADR 0033 修订：应用负责人默认可上传；2026-11-25 第三轮按 [ADR 0034](../adr/0034-admin-owner-split-priority-by-application-and-simpler-upload.md) 修订：
  上传信息简化、手动检测序列 = 应用 + 测试类型、确认前列出将转为已完成的问题、SARIF / JSON 也进草稿、Word 报告、手动问题按位置定 Asset Scope、
  应用负责人默认可作废、新增 / 删除 / 恢复应用；2026-11-25 第四轮按 [ADR 0035](../adr/0035-drop-work-fields-and-audit-view-importance-sort-package-per-application.md) 修订：删除 `view_audit`，新增 / 删除应用只对管理员与平台管理员；
  工单 6 的首个厂商模板阻塞于 PRD §14.2 D9，工单 7 阻塞于 D8）
* PRD: §1、§6.2、§6.3、§7（§7.10）、§8.3、§10.1、§11、§14.2 · ADR: [0032](../adr/0032-manual-scan-upload-and-pdf-parsing.md)（部分取代 ADR 0006、ADR 0025 D1）、
  [0034](../adr/0034-admin-owner-split-priority-by-application-and-simpler-upload.md) D2、D8–D11（取代 ADR 0032 D2 / D3 / D5 / D7 / D8 / D10 的相应部分与 ADR 0033 D6 的作废默认）、
  0021、0031、0033 · CONTEXT 新词: 手动上传（Manual upload）、数据接入 / 扫描结果补充、待确认草稿（Pending draft）、确认入库（Confirm import）、
  手动检测序列（Manual scan series）、作废上传（Void upload）、已接入（手动）、新增应用、删除应用
* 依赖：[Spec 0015](0015-three-roles-configurable-permissions.md) 工单 1（`upload_scan_results`、`void_manual_upload`、`maintain_application` 按功能 × 应用判定）；
  工单 5 的管理后台入口依赖 Spec 0015 工单 6（「应用」页签）。

## 问题

第三方渗透测试、其他工具的扫描结果和没有 GitHub 流水线的应用，目前进不了 SSCC，只能在系统外跟踪；需求方要求在安全问题 › 扫描运行里手动上传，
既用于数据接入，也用于补充 GitHub 扫描结果，并能解析 PDF / Word 报告。第三轮（2026-11-25）：上传信息要少（工具或厂商选填，删除测试范围与复测类型）；
应用要能在扫描运行与管理后台新增和删除。

## 范围

做：

* 「上传扫描结果」：先选应用；文件（SARIF / 已支持 JSON）、PDF / Word（`.docx`）报告、手工录入三种方式；上传信息：必填应用、测试类型、测试完成日期，
  选填工具或厂商、版本或 commit、备注；文件与报告先进入待确认草稿逐条核对，手工录入在表单中核对；确认入库。
* 确认入库前列出「确认后将转为已完成的问题（n）」（ADR 0034 D9）。
* 手动 Scan Run（`M-000123`）与手动检测序列（应用 + 测试类型）：同一序列下一次确认入库中没有再出现的问题获得有效 absent；SLA 从确认入库时间起算。
* 手动问题的 Asset Scope 按每条位置判断（ADR 0034 D10）。
* 作废上传（原因必填）；应用负责人默认可作废本人负责应用上的任何一次上传。
* 「新增应用」（扫描运行列表标题行、管理后台 › 应用）、「删除应用」（扫描运行应用行「⋯」、管理后台 › 应用）与平台管理员「恢复」；仅手动来源应用的「已接入（手动）」。
* PDF / Word 解析框架：模板解析器注册与版本；AI 抽取接口（默认关闭）。
* 整改包、问题详情、运行列表 / 详情对手动来源的展示。

不做：

* Excel 模板批量导入（PRD §14.2 D10）。
* 在 AI 服务获批前启用 AI 抽取（D8）；在拿到样例前实现具体厂商模板（D9）。
* 测试范围、复测类型（首次 / 完整复测 / 部分复测）与按测试范围确定 Asset Scope（ADR 0034 D9 / D10 删除）。
* 旧版 Word `.doc`；对 HTML / Markdown 的解析（ADR 0006 不变）。
* 删除上传记录；物理删除应用；手工把问题改为 Done。
* 总览上的「新增应用」入口。

## 方案

### 数据

一个 Alembic 迁移 `20261124_0002_manual_upload`，SQLite（batch mode）与 MSSQL 都可 upgrade / downgrade。

| 对象 | 变化 |
|---|---|
| `scan_runs` | 新增 `source`（`github` · `manual_upload`，默认 `github`）、`application_id`（手动必填）、`manual_number`（唯一，`M-` + 6 位）；`repository_id`、`workflow_id`、`github_run_id` 对手动运行可空（唯一约束改为仅约束 `source=github`） |
| 新表 `manual_uploads` | `id`、`scan_run_id`（确认后关联）、`application_id`、`method`（`file` · `report` · `manual_entry`）、`test_type`（`pentest` · `sast` · `dast` · `sca` · `secret` · `other`）、`tool_vendor`（可空）、`test_completed_on`、`version_ref`、`notes`、`status`（`draft` · `confirmed` · `discarded` · `voided`）、`uploaded_by/at`、`confirmed_by/at`、`voided_by/at`、`void_reason`、`row_version`。没有测试范围与复测类型字段 |
| 新表 `manual_upload_files` | `upload_id`、`filename`、`sha256`、`blob_uri`、`size`、`content_type`（SARIF / JSON、PDF、`.docx`）、`purpose`（`source` · `evidence`） |
| 新表 `manual_draft_items` | `upload_id`、`seq`、标题、严重度、`cve` / `cwe` / `vendor_issue_id`、位置（`endpoint`、`method`、`parameter`、`file_path`、`symbol`、`line`）、描述、修复建议、`evidence_page`、`extracted_by`（`parser:<name>@<ver>` · `ai:<service>` · `user`）、`edited`、`included`、`row_version` |
| `scan_series` | 手动序列键 `manual\|{application}\|{test_type}`（工具或厂商不参与）；不绑定单一 Asset Scope；无预期频率（不参与 Stale） |
| `observations` / `findings` | 不变；确认时按既有引擎写入，Asset Scope 按每条位置判断（见判定规则）。Observation 记录 `manual_upload_id` 与 `evidence_page` |
| 新表 `manual_upload_voids` | 只追加：`upload_id`、`reason`、`voided_by/at`、受影响 Finding 数；作废通过它与 `observation_corrections` 排除 Observation，并追加投影纠错 |
| `applications` | 新增 `onboarding_source`（`github` · `manual`，可空；仅手动来源应用可无 Repository / Workflow）、`removed_at`、`removed_by`（删除应用；空 = 正常） |
| `user_roles.application_ids` | 范围为 `selected` 的管理员新增应用时追加该应用 |
| `audit_events.action` | `scan.manual_uploaded`、`scan.manual_draft_edited`、`scan.manual_confirmed`（含转为已完成的问题编号）、`scan.manual_discarded`、`scan.manual_voided`、`application.created`、`application.removed`、`application.restored`、`application.onboarded_manual`（均带 `application_id`）；审计视图第七类「扫描上传」（PRD §6.7），含新增、删除与恢复应用 |
| 配置 | `SSCC_UPLOAD_MAX_MB=50`；`SSCC_PDF_AI_EXTRACTION=off`（D8 批准前不得为 on，同时作用于 PDF 与 Word）；`SSCC_PDF_AI_SERVICE`（空） |

### API

| 方法 / 路径 | 功能 | 请求 / 响应 | 错误 · 审计 |
|---|---|---|---|
| `POST /api/manual-uploads` | `upload_scan_results` × 应用 | multipart：`metadata`（JSON：`application_id`、`method`、`test_type`、`test_completed_on`，选填 `tool_vendor`、`version_ref`、`notes`）+ 文件；或 JSON（手工录入条目）。同步解析，返回草稿：条目、计数、解析告警、`closing_findings`、`row_version` | 404 应用不在范围或已删除；422 `metadata_invalid` · `unsupported_format`（含 `.doc`）· `file_too_large` · `report_unrecognised`（PDF / Word 未识别且 AI 关闭：草稿为空，转手工录入）；审计 `scan.manual_uploaded` |
| `GET /api/manual-uploads/{id}` | 同上 | 草稿、状态与 `closing_findings` | 404 |
| `POST /api/manual-uploads/{id}/items`、`PATCH …/items/{seq}` | 同上 | 新增 / 修改 / 排除条目（`included`）；响应带重新计算的 `closing_findings` | 409；审计 `scan.manual_draft_edited` |
| `POST /api/manual-uploads/closing-preview` | 同上 | `{application_id, test_type, items[]}` → `closing_findings[]`；供手工录入表单即时显示，不写入 | 404 |
| `POST /api/manual-uploads/{id}/confirm` | 同上 | `{row_version, closing_finding_ids}`（用户看到的清单）→ 写手动 Scan Run、Observation、序列快照，返回 `scan_run_id` | 422 `draft_empty`（没有入库条目且该序列没有待整改问题）；409（`row_version` 过期，或 `closing_changed`：确认时重新计算的清单与提交的不同，返回新清单，不写入）；审计 `scan.manual_confirmed` |
| `POST /api/manual-uploads/{id}/discard` | 同上 | 放弃草稿 | 审计 `scan.manual_discarded` |
| `GET /api/manual-uploads/{id}/files/{file_id}` | `view_scan_runs` × 应用 | 以附件下载原件（`Content-Disposition: attachment`） | 404；写下载审计 |
| `POST /api/scan-runs/{id}/void` | `void_manual_upload` × 应用（应用负责人默认有，可作废本人负责应用上任何人的上传） | `{row_version, reason}` | 422 `not_manual` · `reason_required` · `already_voided`；409；审计 `scan.manual_voided` |
| `GET /api/scan-runs`、`/groups`、`/{id}` | 不变 | 增加 `source`、`manual_number`、上传信息、作废状态、本次转为已完成的问题；仅手动来源应用的分组显示手动序列而非 CI / CD / UAT | — |
| `POST /api/applications` | `maintain_application`，来自范围为 `all` / `selected` 的角色分配；负责人另需 `maintain_owners` | 名称、重要程度、负责人（1–2 位）、通知对象；仓库 / Workflow 可空；范围为 `selected` 的管理员新增后该应用加入其 `application_ids` | 403；422 名称重复、负责人 0 位或超过 2 位；审计 `application.created`（`details` 记录加入了谁的指定应用清单） |
| `POST /api/applications/{id}/remove` | `maintain_application` × 该应用 | `{row_version}`；不填原因；写 `removed_at` / `removed_by`，不删除任何数据 | 404 应用不可见；403；409；审计 `application.removed` |
| `POST /api/applications/{id}/restore` | `manage_access`（平台管理员） | `{row_version}`；清空 `removed_at` / `removed_by`，应用连同历史回到所有页面、统计、提醒与采集，接入状态不变 | 其他人 404；409；审计 `application.restored` |
| `GET /api/applications?removed=true` | `manage_access` | 管理后台 › 应用 › 已删除：名称、负责人、`removed_at`、`removed_by`、问题数、`row_version` | 其他人 404 |

草稿对上传人与该应用上其他持有 `upload_scan_results` 的人可见；草稿不进入任何列表统计。

已删除的应用：从所有列表、筛选、统计、KPI、报告、导出与提醒中排除，停止采集（reconcile、Webhook、`import-local`、手动上传）；其应用、问题、运行与上传对业务接口返回 404；
问题、运行、上传原件与审计全部保留（审计照常写入，界面不提供查看，ADR 0035 D4）；负责人登记保留，删除期间不构成应用负责人的数据范围。

### 判定规则

* 手动检测序列 = 应用 + 测试类型；工具或厂商、版本不参与。
* 序列的每次确认入库都是一次完整快照：条目为出现；本序列此前出现、本次没有再出现（按 Asset Scope 与三元组）的 Finding 获得有效 absent。
* 状态仍按 ADR 0021 聚合全部 active bindings：手动序列与 GitHub 序列互不关闭对方发现的问题，一个问题所有曾发现它的 active 序列都 absent 才 Done。
* 「确认后将转为已完成的问题」= 按上述规则投影后会由 To do 变为 Done 的问题（仍被其他 active 序列发现的不列入）；草稿每次编辑后重新计算，确认时再算一次，与提交的 `closing_finding_ids` 不同则 409 `closing_changed`。
* 条目为 0 只在该序列有待整改问题时可确认（「本次未发现问题」）；否则 422 `draft_empty`。
* 序列内按 `test_completed_on` + `manual_number` 排序；乱序（测试完成日期早于已确认的报告）时追加 Projection Correction，当前结论按最新测试完成日期。
* 作废：排除该次 Observation 与快照并重新投影；只由它发现的问题撤下并标「来源已作废」；由它给出 absent 而转为 Done 的问题按前一次快照恢复为待整改。
* Asset Scope（ADR 0034 D10）：文件路径 → 该应用登记的仓库（应用没有或有多个已登记仓库时为「应用」，不与 GitHub 问题合并）；URL → 按域名匹配的已登记环境（「应用 + 环境」），
  匹配不上为「应用 + 域名」；没有位置 → 「应用」。只有 Asset Scope 与三元组完全一致才与已有问题合并。
* 手工录入与 PDF / Word 抽取的 Fingerprint：Rule 按 CVE → CWE → 厂商问题编号 → 规范化标题取第一个；Location 为 endpoint + method + parameter，或仓库相对文件路径 + symbol（行号只作证据）。
* 首次出现、SLA 起算、整改耗时的时间点均为 `confirmed_at`。

### 页面

| 模块 | 内容 | 操作 | 六态 |
|---|---|---|---|
| 安全问题 › 扫描运行页头 | 「上传扫描结果」（需 `upload_scan_results` 在任一应用） | 打开对话框；应用分组头另有「上传」直接预填应用 | 无功能时不显示 |
| 扫描运行 › 列表标题行 | 「新增应用」（需 `maintain_application`） | 对话框：名称、重要程度、负责人、第二负责人（选填）、通知对象、GitHub 仓库（选填） | 名称重复就地提示；新应用为「未接入」，首次确认入库后为「已接入（手动）」 |
| 扫描运行 › 应用行「⋯」 | 「删除应用」（需该应用 `maintain_application`） | 确认框：「{应用} 将从所有页面、统计和提醒中移除并停止采集。{n} 个问题（待整改 {m}）与运行、上传和审计记录保留，平台管理员可以在管理后台恢复。」不填原因 | 成功 toast「已删除 {应用}」与审计编号；409 提示刷新；无功能时不显示「⋯」 |
| 管理后台 › 应用（Spec 0015） | 同一「新增应用」与行内「删除」；平台管理员「已删除」列表（删除人、时间、问题数） | 「恢复」不填原因 | toast「已恢复 {应用}」 |
| 上传对话框 | 应用（只列可上传的应用，显示接入状态）、方式（SARIF / JSON 文件、PDF / Word 报告、手工录入）、测试类型、工具或厂商（选填）、测试完成日期、版本或 commit（选填）、备注（选填）；文件与报告上传后进入「待确认草稿」（条目表：入库、标题、严重度、Rule、位置、页码；可编辑、排除、新增）；手工录入在表单中逐条填写；两处都在确认按钮上方列出「确认后将转为已完成的问题（n）」（编号、严重度、名称），随编辑即时更新 | 「确认入库（n 条）」；草稿「返回修改」不丢已填内容；关闭时提示「草稿已保存，可在运行详情继续」 | 解析中骨架；解析失败显示原因并可转手工录入；没有入库条目且该序列没有待整改问题时不能确认（「至少保留一条问题」）；`closing_changed` 时刷新清单并要求再次确认 |
| 运行列表 | 手动运行显示「手动上传」、`M-` 编号、测试类型 / 厂商、待确认 / 已入库 / 已作废 | 点击进入运行详情 | 作废运行灰显并标「已作废」 |
| 运行详情（手动） | 上传信息、文件与 SHA-256、检测序列、四阶段（结果写入在确认后）、条目与结果计数、本次转为已完成的问题、数据质量、作废记录 | 「继续确认」「作废本次上传」（原因必填；需该应用 `void_manual_upload`） | 没有「删除」按钮 |
| 问题详情 | 来源显示「手动上传 M-000123」、测试类型 / 厂商、原报告页码与下载 | — | 来源已作废时标注 |

### 调度 / CLI

* `uv run python -m sscc.worker replay-manual --upload-id N --reason …`：用新版 PDF / Word 模板解析器重新生成草稿（只生成新草稿，不改已确认数据）。
* Reconcile、Webhook 与 `import-local` 跳过已删除应用；恢复后下一轮 reconcile 恢复采集。

## 验收标准

1. [ ] 选择 Datafabric2、上传 Trivy SARIF（该应用 SCA 序列的第一次上传）：先进入待确认草稿，草稿计数 = 文件原始记录数；确认后运行列表出现「手动上传 M-000001」，
   问题进入安全问题问题列表，SLA 起算为确认时间。
2. [ ] 上传信息只要求应用、测试类型、测试完成日期：不填工具或厂商也能确认（`tool_vendor` 为空）；表单、API 与运行详情都没有测试范围与复测类型。
3. [ ] 草稿未确认时（SARIF / JSON、PDF / Word、手工录入三种方式），总览、安全问题、报告、提醒都不受影响。
4. [ ] Datafabric2 渗透测试序列第一次上传 3 条（厂商 A）；下一次渗透测试上传（厂商 B）只报其中 2 条：草稿列出「确认后将转为已完成的问题（1）」与该问题，确认后它为 Done；
   同一应用的 SAST 上传不改变这 3 个问题。
5. [ ] 一个问题同时被渗透测试序列与 GitHub CI 序列发现：下一次渗透测试上传没有它时它不在清单中，确认后仍为待整改；之后 CI 不再发现它而渗透测试序列仍发现时也保持待整改。
6. [ ] 在草稿中排除一条与待整改问题对应的条目，清单即时加 1；手工录入表单删去一条同样即时更新；确认前同一序列另一次上传先确认使清单变化时，确认返回 409 `closing_changed` 且不写入。
7. [ ] 0 条：该序列有待整改问题时可以确认，清单列出将因此转为已完成的问题；该序列没有待整改问题（如第一次上传）时 422 `draft_empty`。
8. [ ] 测试完成日期早于已确认报告的上传：清单为空，确认后当前状态不变（追加纠错，结论按测试完成日期）。
9. [ ] 手工录入 3 条（含 CVE、仅 CWE、仅标题各一）：Fingerprint 按 CVE → CWE → 厂商编号 → 标题；与 GitHub 扫描 Asset Scope 与三元组完全一致的合并为同一 Finding，否则分立。
10. [ ] Asset Scope 按位置：只登记 1 个仓库的应用，文件路径条目与该仓库同三元组的 GitHub 问题合并；登记 2 个仓库时不合并；URL 域名匹配已登记 UAT 环境时与该环境同三元组的 DAST 问题合并，
    匹配不上为「应用 + 域名」；没有位置为「应用」。
11. [ ] 上传未识别模板的 PDF 与 `.docx` 且 AI 关闭：原件存证（SHA-256），草稿为空并提示转手工录入；`.doc` → 422 `unsupported_format`；`SSCC_PDF_AI_EXTRACTION=on` 在 D8 批准前无法通过配置校验。
12. [ ] 作废一次上传（原因必填）：只由它发现的问题从列表与统计撤下并标「来源已作废」，由它转为已完成的问题恢复为待整改；原件、草稿、审计保留；界面只有「作废本次上传」，没有「删除」；
    无 `void_manual_upload` 时按钮不出现、接口 403。
13. [ ] 应用负责人默认可在本人负责的应用上传，并可作废这些应用上任何人的上传；对其他应用 404。
14. [ ] 51 MB 文件 → 422 `file_too_large`；含路径穿越的 ZIP 被拒绝；报告文本以纯文本渲染；原件下载为附件。
15. [ ] 手动来源问题的整改包包含确认记录与原报告页码，不含 SARIF 片段与未脱敏内容。
16. [ ] 管理员在扫描运行标题行新增一个无仓库的应用（名称、重要程度、负责人）：显示「未接入」；首次确认上传后显示「已接入（手动）」，从不出现「长时间未运行」；总览没有「新增应用」。
    范围为指定应用的管理员新增后，其 `/api/me` 与指定应用清单立即包含该应用；管理后台 › 应用的「新增应用」结果相同。
17. [ ] 管理员在扫描运行 Client Portal 行「⋯」删除应用：确认框显示问题数，不要求原因；之后总览、安全问题、扫描运行、筛选、报告、导出、KPI 与提醒都不再出现它，采集停止，向它上传 → 404；
    问题、运行、上传原件与审计保留；写 `application.removed`。无 `maintain_application` 的人看不到「⋯」，调用 → 403。
18. [ ] 平台管理员在管理后台 › 应用 › 已删除恢复 Client Portal：所有页面与统计连同原有历史恢复，写 `application.restored`；管理员调用 `restore` 或 `GET /api/applications?removed=true` → 404。
19. [ ] 所有上传、编辑、确认、放弃、作废与新增、删除、恢复应用写审计并带 `application_id`，归入「扫描上传」；GitHub 无任何写调用。

## 测试策略

* 后端：上传 → 草稿 → 确认的端到端（三种方式）；序列判定 × 多序列聚合 × 乱序 × 作废的属性测试；清单计算（草稿编辑、0 条、`closing_changed`）；Fingerprint 回退与按位置的 Asset Scope；
  删除 / 恢复后的排除（列表、统计、提醒、采集）与历史保留；文件安全（大小、ZIP、PDF / Word 解析无网络进程）；授权负测。
* 前端：对话框与草稿步骤、回退；清单即时更新；六态；仅手动应用的分组；删除确认框与恢复。
* 浏览器：SARIF、手工录入、PDF / Word（未识别）三条路径；只复测了部分问题的报告在确认前列出将被关闭的问题；作废；新增应用到「已接入（手动）」；删除与恢复。

## 工单

| # | 工单 | 阻塞于 | 验证方式 |
|---|---|---|---|
| 1 | 最小闭环：已登记应用上传 SARIF → 待确认草稿与计数 → 确认 → 手动 Scan Run 与序列（应用 + 测试类型）→ 问题进入问题列表 | Spec 0015 工单 1 | 验收 1–3、19 |
| 2 | 手工录入、Fingerprint 回退规则与按位置的 Asset Scope | 1 | 验收 9、10 |
| 3 | 下一次确认的 absent、「确认后将转为已完成的问题」（草稿、表单、`closing-preview`、`closing_changed`）、0 条规则、序列排序与投影纠错 | 1 | 验收 4–8 |
| 4 | 作废上传（含恢复被它关闭的问题）与应用负责人默认作废 | 3 | 验收 12、13 |
| 5 | 新增应用、删除 / 恢复应用（扫描运行标题行与「⋯」、管理后台 › 应用入口、`removed_at` 排除与停止采集）、「已接入（手动）」与仅手动应用的扫描运行分组 | 1、Spec 0015 工单 6 | 验收 16–18 |
| 6 | PDF / Word 原件存证 + 模板解析器框架 + 首个厂商模板 | 1、D9 | 验收 11 |
| 7 | AI 抽取适配器（受 `SSCC_PDF_AI_EXTRACTION` 控制）+ threat-model 签字 | 6、D8 | 安全负责人签字 |
| 8 | 整改包与问题详情对手动来源的展示；文件安全加固 | 1 | 验收 14、15 |
| 9 | 权限负测、文档、UAT（必须覆盖「确认后将转为已完成的问题」） | 2–8 | 两组命令全绿；UAT 签署 |

## 实施记录（2026-11-25）

* 后端（commit a9992af）：手动 Scan Run 与序列（应用 + 测试类型）、SARIF / JSON / PDF / Word / 手工录入都先成草稿、
  `closing-preview` 与 `closing_changed`、作废（撤下只由本次上传发现的问题并恢复被它关闭的问题）、新增 / 删除 / 恢复应用、
  仅手动来源应用首次确认入库为「已接入（手动）」；`SSCC_PDF_AI_EXTRACTION` 只能为 `off`。
* 本轮补充：问题详情返回 `manual`（测试类型、厂商、原始报告文件名与页码）并把手动上传列入相关运行；应用详情运行历史带上传信息；
  只有 URL 的手动问题位置显示为「方法 + 地址」（原先 `location` 为空）；运行详情 `related_total` 只计范围内可见的问题；
  运行的 `manual.row_version` 供作废使用。
* 前端：`pages/findings/Upload.tsx`（三种方式、草稿核对、确认前列出将转为已完成的问题）、`lib/manualRows.ts`（规则与位置解析，单测）、
  扫描运行「手动上传」列、手动上传记录、页头与行内「上传扫描结果」、「新增应用」与行「⋯ 删除应用」（`AppDialogs.tsx`）、运行详情手动版（文件下载、继续确认、作废）。
* 有 GitHub 仓库的未接入应用（Registry 登记）上传后仍为「未接入」，由平台管理员完成接入（ADR 0025、ADR 0032 D10），其问题在接入前不进入任何列表。
* 浏览器核对：给未接入应用手工录入一条并确认入库 → 运行详情；Client Portal 应用详情与手动问题详情（来源、原始报告与页码）。

* 代码评审（high）后修正：草稿行只提交改动的字段（规则文本只替换它显示的那个标识，改标题或严重程度不会改变匹配的 Finding）；
  草稿行按序号保持，保存一行不再清掉其他行正在输入的内容；手工录入确认失败时进入同一草稿重试，不再重复创建；
  问题位置与手动身份一致，先用 endpoint 再用路径；运行详情先过滤可见问题再取前 50 条。

## 未决

| # | 问题 | 建议 | 谁定 |
|---|---|---|---|
| D8 | PDF / Word 抽取使用哪家 AI 服务（如沿用 CI 已使用的 Claude） | 先只做模板解析；获批后启用 | 需求方 + 安全负责人 |
| D9 | 首批 PDF / Word 模板来自哪几家厂商，提供 1–2 份样例 | 拿到样例再实现工单 6 的首个模板 | 需求方 |
| D10 | 是否需要 Excel 模板批量导入 | 看实际来源后再定 | 需求方 |
