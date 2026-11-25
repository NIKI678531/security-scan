# Spec 0014 — 删除 Applications 页，整改看板并入安全问题列表，Priority 按应用设置

* Status: Done（2026-11-25 实施，见「实施记录」；UAT 待签署。修订：2026-11-24 第二轮；2026-11-25 第三轮按 ADR 0034 修订：Priority 按「应用 × 严重级别」设置、删除选择条与批量更新、总览应用列表列清单；
  2026-11-25 第四轮按 ADR 0035 修订：删除工作字段、整改包按应用下载（删除卡片勾选）、总览应用列表默认按重要程度排序；文件名沿用第一轮）
* PRD: §5、§6.1、§6.2、§6.4、§6.5、§6.6、§10.3、§11 · ADR: [0030](../adr/0030-overview-hosts-remediation-board.md)（D1、D5、D7 仍有效）、
  [0033](../adr/0033-board-in-findings-and-per-person-permissions.md)（取代 ADR 0030 D2–D4、D6、D8、D9 与 ADR 0023 D1 的相应部分）、
  [0034](../adr/0034-admin-owner-split-priority-by-application-and-simpler-upload.md) D3、D4、D8（取代 ADR 0033 D4 的选择条与批量更新、ADR 0031 D2 中 `set_priority` 的含义）、
  [0035](../adr/0035-drop-work-fields-and-audit-view-importance-sort-package-per-application.md) D1、D3、D5（取代 ADR 0033 D4 / ADR 0034 D4 的卡片勾选与工作字段）、
  [0031](../adr/0031-three-roles-configurable-permissions-and-scope.md)、0028 · CONTEXT 新词: 卡片排序、Priority（应用 Priority 设置）、整改状态卡；退役：选择条 / 批量更新、工作字段、卡片勾选（「整改看板」「看板分节」改为问题列表的应用分组）
* 依赖：[Spec 0015](0015-three-roles-configurable-permissions.md) 工单 1（功能 × 应用判定）——整改包与 Priority 设置的授权按 Spec 0015；未完成前沿用现有能力并在其落地时切换。

## 问题

整改看板只在 Applications（第一轮曾计划搬到总览），而整改动作和问题证据都在安全问题页；需求方要求在问题列表里直接按「待整改 / 已完成」处理整改，
总览只看态势、能一键跳到对应问题，安全问题页的应用筛选与总览一致。第三轮（2026-11-25）：「调整 Priority、批量更新」含义不清、原型里看不到；
Priority 改为管理员按「应用 × 严重级别」设置，只用于排序，删除批量更新。第四轮（2026-11-25）：不需要工作字段；整改包不逐个问题勾选，每个应用一个整改包；
组头「下载整改包」在未勾选时灰色不可用，要恢复为直接可用；总览应用列表要能按重要程度排序。

## 范围

做：

* 删除 Applications 导航页，`/applications` 重定向到 `/findings`（带入 `application_id`）。
* 安全问题页：Application 多选 + 应用；问题列表分组主体改为「待整改 | 已完成」两列紧凑卡片；AI 一句话；5 张默认；卡片排序（含 Priority）；
  组头「下载整改包（n）」按应用下载该应用全部待整改问题，卡片没有勾选框。
* Priority 按「应用 × 严重级别」设置（P0–P3，默认 Critical P0、High P1、Medium P2、Low P3，Info 无）：筛选卡「批量调整 Priority」（「批量调整 SLA」旁）；
  问题的 Priority 由所属应用推导、只读；待整改卡片显示 P 标签。
* 删除选择条「已选 n 个 · 批量调整 · 清除」与 `POST /api/findings/bulk`。
* 删除工作字段（预计完成时间、工作说明、处理中）、`PATCH /api/findings/{id}` 与卡片「处理中」标签；问题详情右栏为只读「整改状态」卡（ADR 0035 D1）。
* 总览：不放看板；应用列表列为序号、应用（负责人）、待整改、已完成、整改率、人均整改耗时、严重 / 高危 / 中危，数字与应用名钻取到安全问题；
  排序默认「重要程度」（关键 → 高 → 中，同级按风险分），应用名悬停显示重要程度（ADR 0035 D3）。
* Application Detail：面包屑「安全问题 › 应用」，内容含同一两列组件（始终展开）与「下载整改包（n）」，删除「集中整改机会」卡。

不做：

* 总览指标带增加「即将到期」；总览显示 CI / CD / UAT 状态或 Run health（ADR 0022 D2）。
* 集中整改机会、Applications 应用表与 10 格指标带（删除）。
* 问题详情 / 运行详情的整改包入口；拖拽或手工改 To do / Done。
* 单个问题单独修改 Priority；Priority 影响到期日、SLA、KPI、统计或提醒；任何人工工作字段或「处理中」信号。
* 按所选问题生成整改包；整改包受页面筛选影响。
* 修改重要程度（在管理后台 › 应用「负责人与重要程度」与「配置应用」，[Spec 0015](0015-three-roles-configurable-permissions.md)）；重要程度影响 SLA、Priority、统计或提醒。
* 「新增应用」「删除应用」（[Spec 0016](0016-manual-scan-upload.md) 工单 5；入口在扫描运行与管理后台 › 应用，总览不提供）。

## 方案

### 数据

两个 Alembic 迁移 `20261125_0001_application_priority_policy`、`20261125_0002_drop_finding_work_fields`，SQLite（batch mode）与 MSSQL 都可 upgrade / downgrade。

| 对象 | 变化 |
|---|---|
| `applications` | 新增 `priority_policy`（JSON `{critical, high, medium, low}` → `P0`–`P3`，可空；空 = 默认 P0 / P1 / P2 / P3；与默认相同时存空）；修改走 `row_version` |
| `findings.business_priority` | 不再存逐条值，迁移删除该列（downgrade 恢复为空列）；API 中的 `business_priority` 改为读取时推导：所属应用 `priority_policy`[严重度]，Info 为 `null` |
| `priority_changes` | 只追加表保留为历史（铁律 4），不再写入 |
| 迁移报告 | 迁移输出 JSON：在 `priority_changes` 中有记录的 Finding（编号、应用、最后的逐条值、迁移后推导值），供需求方核对被丢弃的逐条修改 |
| `findings.expected_completion` / `work_note` / `processing` | 删除（downgrade 恢复为空列）；迁移报告按应用列出曾填写过任一字段的 Finding 数 |
| `audit_events.action` | 新增 `application.priority_policy_changed`（带 `application_id`，前后映射，归入「问题处理」）；`finding.priority_changed`、`finding.work_updated` 不再写入，历史保留 |

### API

| 方法 / 路径 | 变化 |
|---|---|
| `GET /api/overview`、`GET /api/overview/risk-series` | `application_id` 可重复；`applications[]` 每行新增 `remediation_rate {done, due, rate}`、`remediation_time_per_owner`（无 Done 为 `null`）与 `importance`；默认按重要程度（关键 → 高 → 中）、同级按风险分排序，未接入置底；不返回看板数据 |
| `GET /api/findings/groups` | `application_id` 可重复；`state` 默认 `todo,done`；新增 `card_sort`（`urgency` · `due` · `found` · `severity` · `priority`；`priority` 按 P0 → P3、同级按紧急程度，Info 置末）；每组返回 `todo`（前 5 条 + 总数，每条带推导的 `business_priority`）、`done`（筛选期间内前 5 条 + 总数）、`ai_line`、`permissions {package}` 与 `package_count`（该应用全部待整改数，不受筛选影响）；分组排序参数不变 |
| `GET /api/findings/groups/{application_id}/lane/{todo\|done}` | 新增：分页取一列其余卡片（同 `remediation-lanes` 的语义，按 `card_sort`） |
| `GET /api/findings`、`GET /api/findings/{id}`、导出 | `application_id` 可重复（导出与快捷视图沿用）；`business_priority` 为推导值、只读 |
| `PATCH /api/findings/{id}` | 删除（405）：没有可由人修改的 Finding 字段（工作字段删除，`business_priority` 只读） |
| `POST /api/findings/bulk` | 删除（404） |
| `PUT /api/applications/priority-policy` | 新增。请求 `{applications: [{id, row_version}], priorities: {critical, high, medium, low}}`（取值 `P0`–`P3`）；不填原因；需每个所列应用的 `set_priority`；全部成功或全部失败；返回各应用新 `row_version` 与审计编号 |
| `GET /api/applications`、`GET /api/applications/{id}` | 增加 `priority_policy`（空为默认） |
| `POST /api/applications/{id}/remediation-package` | 按应用生成：包含该应用当前全部待整改问题（服务端按当前状态取清单，不受页面筛选影响）；不接受 `finding_ids`（带上 → 422）；没有待整改问题 → 422 `package_empty`；入口为问题列表组头与 Application Detail；授权 `download_remediation_package` × 该 Application |
| `GET /api/applications/remediation-dashboard`、`…/remediation-board`、`…/remediation-lanes/{lane}` | 退役（404），由 `findings/groups` 与 lane 端点取代；`…/risk-summary` 并入 `ai_line` 后退役 |

错误：范围外 Application → 404；有范围无功能 → 403。`priority-policy`：任一应用范围外 → 404、缺 `set_priority` → 403，取值不在 P0–P3 或应用列表为空 → 422，
任一 `row_version` 过期 → 409，均不写入；每个应用写一条 `application.priority_policy_changed`（同一 request ID）。整改包下载写 `remediation_package.generated` / `downloaded`（带 `application_id`、问题清单与文件校验值）。

Priority 只决定卡片 P 标签与排序：到期日、SLA 状态、KPI、报告统计与提醒都不读取它（到期日仍只由严重度与应用 SLA 决定，sla-policy.md）。

### 页面

| 模块 | 内容 | 操作 | 六态 |
|---|---|---|---|
| 安全问题 › 筛选卡 | 第一行：时间、Application（多选 + 应用）、负责人、严重程度、问题状态（默认「待整改和已完成」）、SLA 状态；「批量调整 SLA」旁为「批量调整 Priority」 | 草稿勾选，「应用」生效；快捷视图：全部 / 严重和高危（两列）、已逾期 / 即将到期（只待整改）、最近完成（只已完成）；「批量调整 Priority」需在任一应用持有 `set_priority` | 无可选应用时空态；无 `set_priority` 时不显示按钮 |
| 批量调整 Priority 对话框 | 应用清单（数据范围内持有 `set_priority` 的已接入应用，默认勾选当前筛选命中的；全部 / 清空）；严重 / 高危 / 中危 / 低危四行：默认值、Priority（P0–P3；所选应用映射相同时预填，否则为默认） | 「保存」一次提交所选应用；不填原因、无确认框 | 未选应用时不可保存；成功 toast「已调整 n 个应用的 Priority」；409 提示刷新；403 / 422 就地显示 |
| 安全问题 › 列表标题行 | 结果计数、分组排序、卡片排序（紧急程度 / 到期日 / 发现时间 / 严重度 / Priority）、全部展开 / 收起、导出 | — | — |
| 应用分组 | 组头不变 + 「下载整改包（n）」（n = 该应用全部待整改数）；组内 AI 一句话（收起）+ 待整改 / 已完成两列，各 5 张 +「展开其余 n 条」；待整改卡片显示 P 标签（Info 无），没有勾选框、「处理中」标签与「整改包」按钮；问题状态只选一种时单列铺满 | 「下载整改包（n）」打开对话框：应用、全部待整改问题清单、包内文件、`AI_PROMPT.md` 提示，「校验并下载」；卡片详情、修复建议展开；没有选择条与批量修改 | 无 `download_remediation_package` 或该应用没有待整改问题时不显示整改包按钮；≤ 3 组全部展开，否则只展开第一个；未接入组置底，无两列，可上传；DQ 异常显示状态 |
| 问题详情 | 右栏只读「整改状态」卡：「状态由扫描决定，不能手工标记完成」与 Priority（按应用设置） | 没有可编辑字段与保存按钮；没有整改包 | — |
| 总览 › 应用列表 | 列：序号、应用（负责人）、待整改、已完成、整改率、人均整改耗时、严重 / 高危 / 中危；标题行没有「新增应用」；应用名悬停显示重要程度 | 排序：重要程度（默认，关键 → 高 → 中，同级按风险分）/ 风险优先 / 待整改最多 / 整改率最低 / 名称；严重度数字 → 安全问题（带入应用、该严重度、问题状态待整改，并展开该组）；待整改 / 已完成数字 → 带入应用与对应问题状态；应用名 → 只带入应用 | 未接入行置底，显示「未接入」与 `—`；仅手动来源显示「已接入（手动）」 |
| Application Detail | 4 个指标、应用信息、配置应用、负责人、历史运行、两列（始终展开，标题行「下载整改包（n）」） | 「负责人」需 `maintain_owners`；「配置应用」需 `maintain_application`；整改包同问题列表组头 | 范围外 → 404 页 |

组件：`pages/applications/Board.tsx` 的 lane / 卡片改造为 `pages/findings/` 的分组主体（Findings 与 Application Detail 共用）；`ApplicationsPage`、`AppsTable`、
`OpportunitiesCard`、选择条、卡片勾选与问题详情工作字段表单删除；`PageFilters` 的 `AppMultiSelect` 用于总览与安全问题；批量调整 Priority 对话框与批量调整 SLA 共用应用清单组件。遵守 design-system.md。

### 调度 / CLI

无。

## 验收标准

1. [ ] 侧栏没有 Applications；`/applications?application_id=datafabric2` 落到 `/findings` 且 Application 筛选为 Datafabric2。
2. [ ] 总览 DOM 顺序：指标带 → 应用风险趋势 / 应用列表 → AI 风险总结 / 热点问题 / 运行异常；没有整改看板；DOM、API 与导出不含 CI / CD / UAT 状态。
3. [ ] 总览应用列表的列依次为序号、应用（负责人）、待整改、已完成、整改率、人均整改耗时、严重 / 高危 / 中危；总览任何位置都没有「新增应用」。
   排序默认「重要程度」：关键应用在前、其次高、中，同级按风险分；未接入应用置底；悬停应用名显示其重要程度。
4. [ ] 点击总览应用列表中 Datafabric2 的「高危」数字，落到安全问题页：Application = Datafabric2、严重程度 = 高危、问题状态 = 待整改，Datafabric2 分组展开且只显示待整改列。
5. [ ] 点击「待整改」数字带入问题状态 = 待整改；点击「已完成」数字带入问题状态 = 已完成且只显示已完成列；点击应用名只带入 Application。
6. [ ] 安全问题页 Application 多选：选 2 个并「应用」后只显示这 2 个分组；从总览带入 3 个应用时安全问题页也是这 3 个。
7. [ ] 问题状态默认两列；选「已完成」只显示已完成列；快捷视图「已逾期」只显示待整改列。
8. [ ] 每列默认 5 张；「展开其余 n 条」取回其余卡片；卡片排序改为「到期日」后待整改列按到期日排序。
9. [ ] 页面没有选择条、勾选框与批量修改：Datafabric2 组头无需勾选即显示可用的「下载整改包（n）」，n 等于 Datafabric2 全部待整改数；
   严重程度筛选为高危时 n 与包内清单仍为全部待整改问题；待整改卡片没有「整改包」按钮；没有待整改问题的应用不显示该按钮；
   无 `download_remediation_package` 者不显示整改包按钮，直接调用返回 403；请求带 `finding_ids` → 422；`POST /api/findings/bulk` 返回 404。
10. [ ] 管理员打开「批量调整 Priority」，勾选 Datafabric2、Client Portal，把高危改为 P0 并保存（不填原因、无确认框）：两组待整改高危卡片显示 P0，之后新出现的高危问题也为 P0；
    写两条 `application.priority_policy_changed`（各含前后值，归入「问题处理」，同一 request ID）；卡片排序选「Priority」后 P0 在前、Info 置末；
    两应用问题的到期日、SLA 状态、总览指标、报告数字与提醒和保存前完全相同。
11. [ ] 应用负责人（默认无 `set_priority`）看不到「批量调整 Priority」，调用 `PUT /api/applications/priority-policy` 对本人应用 403、对范围外应用 404；
    请求含一个过期 `row_version` 时 409 且所列应用都不变；取值 `P4` → 422。
12. [ ] 问题详情右栏为只读「整改状态」卡（状态由扫描决定的提示 + Priority），没有预计完成时间、工作说明、处理中与保存按钮；卡片没有「处理中」标签；
    `PATCH /api/findings/{id}` 返回 405；`/api/me` 的功能清单不含 `update_work_fields`。
13. [ ] 迁移后每个 Finding 的 Priority 等于所属应用映射；迁移报告列出曾逐条修改过 Priority 的 Finding（编号、应用、原值、推导值）与按应用汇总的曾填写工作字段的 Finding 数；
    `findings` 不再有 `expected_completion` / `work_note` / `processing`；`priority_changes` 行数与历史 `finding.work_updated` 审计不变。
14. [ ] 问题详情、运行详情没有整改包入口；To do / Done 不可拖拽或手工修改。
15. [ ] Application Detail 面包屑「安全问题 › {应用}」，含始终展开的两列，无「集中整改机会」卡。
16. [ ] `remediation-dashboard`、`remediation-board`、`remediation-lanes`、`risk-summary` 返回 404。
17. [ ] 管理员把 Gold Bar 的重要程度由「中」改为「关键」（Spec 0015）后，总览应用列表默认排序中 Gold Bar 进入关键应用一组（组内按风险分）；
    其到期日、SLA 状态、Priority、总览指标与报告数字和修改前相同。

## 测试策略

* 后端：`findings/groups` 的两列、5 条截断、`card_sort`（含 `priority`）、多 `application_id`、`permissions.package` 与 `package_count`；lane 分页；总览新列口径（分母 0、无 Done）与重要程度默认排序；
  Priority 推导（默认、自定义、Info）、`priority-policy` 全部成功或全部失败与审计条数、属性测试「任意 Priority 设置前后到期日、SLA 状态、KPI 与提醒不变」、迁移报告；
  工作字段迁移与 `PATCH` 405；退役端点与 `findings/bulk` 404；整改包按应用生成（全部待整改、忽略筛选、拒绝 `finding_ids`、空包 422）与授权负测。
* 前端：多选筛选草稿 / 应用 / 取消；钻取参数；两列显示规则（状态、快捷视图）；组头整改包计数与可用状态；批量调整 Priority 对话框与 P 标签；展开其余；总览排序。
* 浏览器：三类演示账号核对分组数量（3 / 2 / 1）、钻取落点、批量调整 Priority 后 P 标签变化而到期日不变、组头整改包不勾选即可下载、1366 / 1920 宽度下两列不溢出。

## 工单

| # | 工单 | 阻塞于 | 验证方式 |
|---|---|---|---|
| 1 | 最小闭环：`findings/groups` 返回两列 + 分组主体改为两列卡片（单选筛选下可用）；删除 Applications 导航并重定向 | Spec 0015 工单 1（或临时沿用现有能力） | 验收 1、7、14 |
| 2 | 安全问题 Application 多选 + 问题状态默认两列 + 快捷视图映射 + 卡片排序（紧急程度 / 到期日 / 发现时间 / 严重度）+ lane 分页 | 1 | 验收 6–8 |
| 3 | 整改包按应用：组头与 Application Detail「下载整改包（n）」、生成全部待整改问题、拒绝 `finding_ids`；删除卡片勾选、卡片整改包按钮、选择条与 `POST /api/findings/bulk` | 1、Spec 0015 工单 1 | 验收 9 |
| 4 | Priority 按应用与删除工作字段：迁移（`priority_policy`、删除逐条值与工作字段、迁移报告）、推导、`PUT /api/applications/priority-policy`、筛选卡对话框、P 标签与 Priority 排序、问题详情「整改状态」卡、删除 `PATCH` | 2、Spec 0015 工单 1 | 验收 10–13 |
| 5 | 总览删除看板依赖、应用列表列、重要程度默认排序与钻取 | 2 | 验收 2–5、17 |
| 6 | Application Detail 改造；退役旧端点；删除 `ApplicationsPage` 等；文档与 UAT | 1–5 | 验收 15、16；两组命令全绿 |

## 实施记录（2026-11-25）

* 工单 1–6 全部实施。后端（commit a9992af）：`findings/lanes.py`（两列、每列 5 条、`card_sort` 含 `priority`、lane 分页）、
  `GET /api/findings/groups` 与 `/groups/{app}/lane/{todo|done}`、`PUT /api/applications/priority-policy`（全部成功或全部失败、每应用一条审计）、
  按应用整改包 `POST /api/applications/{id}/remediation-package`（忽略筛选、拒绝 `finding_ids`、空包 422）、工作字段迁移与迁移报告、
  `PATCH /api/findings/{id}` 405、退役端点 404。
* 前端：`pages/findings/Lanes.tsx` / `Groups.tsx`（组头「下载整改包（n）」、只读「SLA 已调整」、AI 一句话、两列）、`FindingsPage`
  （卡片排序、批量调整 Priority / SLA、`open` 参数展开钻取的分组）、总览应用列表（新列、默认按重要程度、计数可钻取、行打开该应用的安全问题）、
  Application Detail（面包屑「安全问题 › 应用」、与分组相同的两列与整改包）、问题详情只读「整改状态」卡；删除 `ApplicationsPage` 与
  `pages/applications/*`、`ProcTag`、`useFindingList`。
* 浏览器核对（1600 宽，临时库 `sscc-review.db` + `sscc-seed --demo`，不改本机 `.env`）：验收 1–4、9、12、15 的页面表现；
  「上传扫描结果」等宽版对话框按原型改为 920px。

* 代码评审（high）后修正：快捷视图与带快捷视图时改筛选都在一次 URL 更新里同时写问题状态与快捷视图（原先两次更新互相覆盖）；
  「集中问题 / 隐患」只在问题列表视图请求（只有 `view_scan_runs` 的人不再收到 404）；「负责人与重要程度」只改重要程度时不受负责人数量限制；
  未知的运行结果数显示「—」而不是 0。

## 未决

* 无。
