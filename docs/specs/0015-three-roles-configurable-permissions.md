# Spec 0015 — 三个角色、可调整的功能权限、数据范围与管理后台

* Status: Done（2026-11-25 实施，见「实施记录」；UAT 待签署。修订：2026-11-24；同日第二轮按 [ADR 0033](../adr/0033-board-in-findings-and-per-person-permissions.md) 修订：个人调整、应用负责人默认可上传；
  2026-11-25 第三轮按 [ADR 0034](../adr/0034-admin-owner-split-priority-by-application-and-simpler-upload.md) 修订：管理员与应用负责人分工与默认功能、删除汇报链、
  负责人在管理后台可勾选、`maintain_owners` 可下放、「应用」页签；
  2026-11-25 第四轮按 [ADR 0035](../adr/0035-drop-work-fields-and-audit-view-importance-sort-package-per-application.md) 修订：删除 `update_work_fields` 与 `view_audit`、
  `maintain_application` / `maintain_owners` 不能授予应用负责人（应用负责人没有管理后台）、「负责人与重要程度」对话框）
* PRD: §2、§5.4、§6（各页「角色」行）、§8.3、§10.4、§11、§16.3、§16.6 · ADR: [0031](../adr/0031-three-roles-configurable-permissions-and-scope.md)（取代 ADR 0022 D1 / D4 / D5、
  ADR 0023 D3、ADR 0027 相应部分、ADR 0024 D13 的角色列表）、[0033](../adr/0033-board-in-findings-and-per-person-permissions.md) D6 / D7、
  [0034](../adr/0034-admin-owner-split-priority-by-application-and-simpler-upload.md) D1、D2、D5–D8（取代 ADR 0031 D2 部分默认值、D4 的 `owned` / `owned_and_reports`、D5、D7、D8、D11 的汇报链升级与 ADR 0033 D7 的 `maintain_owners` 锁定）、
  [0035](../adr/0035-drop-work-fields-and-audit-view-importance-sort-package-per-application.md) D1–D4（取代 ADR 0034 D2 / D7 / D8 中应用负责人可持有两项管理功能、ADR 0031 D10 审计可见范围）、0014、0029 ·
  CONTEXT 新词: 平台管理员 / 管理员 / 应用负责人、功能权限（Permission）、个人调整（Personal adjustment）、数据范围规则（Scope rule）、管理后台（Admin console）；退役：直属上级 / 汇报链
* 前置：Spec 0012 / 0013 已实施（人员、账号、门户）。新增 / 删除 / 恢复应用见 [Spec 0016](0016-manual-scan-upload.md) 工单 5；Priority 设置见 [Spec 0014](0014-overview-remediation-board.md) 工单 4。

## 问题

有人不属于任何固定角色却只该看部分应用；角色名称「IT Head」敏感；页面按角色写死，功能无法按需分配。需求方要求三个角色、功能可在后台调整、管理员的数据范围按人设置。
第三轮（2026-11-25）：管理员与应用负责人看起来重复、谁能修改负责人不清楚、「本人及下属负责」有歧义；管理后台要能勾选全部角色，并在这里修改负责人的应用。
第四轮（2026-11-25）：应用负责人不能有管理后台；管理后台「应用」页签的「负责人」按钮要能同时修改重要程度；不需要工作字段与审计页签。

## 范围

做：

* 角色收敛为 `dashboard_admin` / `admin` / `application_owner`，按「谁决定 / 谁执行」分工（ADR 0034 D1）：管理员决定先修什么、多久修完，处理传错的上传，维护应用、负责人与重要程度；
  应用负责人下载整改包、上传与作废扫描结果（ADR 0035 D1 删除工作字段，整改进度只由扫描决定）。
* 功能权限存为数据，默认值按 ADR 0034 D2 与 ADR 0035（删除 `update_work_fields`、`view_audit`）；平台管理员可按角色调整管理员与应用负责人的功能；
  `manage_access` 锁定在平台管理员，`maintain_application` / `maintain_owners` 在应用负责人一列锁定为不勾选（ADR 0035 D2）。
* 个人调整（ADR 0033 D7）：在角色默认之上按「人 × 角色」开放或收回功能，只在该角色分配的数据范围内生效；除上述锁定项外都可按人调整。
* 数据范围规则：管理员 `all`（默认，含以后新增的应用）或 `selected`（固定清单），由平台管理员逐人设置；应用负责人固定 `owned`；平台管理员固定 `all`。
* 授权改为「功能 × 应用」逐对判定；页面由查看类功能推导；删除「查看身份」与 `X-SSCC-Role`。
* 权限门户改名「管理后台」，只对平台管理员与管理员开放，三个页签：「人员」（账号区；三个角色都可勾选：管理员选数据范围，应用负责人勾选负责的应用；功能区个人调整）、
  「角色与权限」（功能 × 三个角色勾选表）、「应用」（数据范围内的应用、重要程度与负责人；每行「负责人与重要程度」）。保存即生效，不填原因，无确认框。
* 负责人登记只有一份（`application_owners`）：问题列表组头、Application Detail、管理后台 › 应用按应用修改（`maintain_owners` × 该应用），管理后台 › 人员按人修改（`manage_access`）。
* 重要程度（`applications.importance`）在管理后台 › 应用「负责人与重要程度」对话框与 Application Detail「配置应用」修改（`maintain_application` × 该应用）；它决定总览应用列表默认排序（Spec 0014）。
* 删除 `view_audit` 与报告页的审计页签（审计照常写入，界面不查看）；逾期提醒：逾期当日给负责人，逾期满 n 个香港工作日仍未完成给数据范围覆盖该应用的管理员。
* 迁移 `it_head` / `security_admin` → `admin`，`user_access` 并入角色分配。

不做：

* 新建自定义角色；按角色或按人开放 `manage_access`；把 `maintain_application` / `maintain_owners` 开放给应用负责人角色。
* 在界面查看审计事件（ADR 0035 D4；服务端调取不在本 spec 范围）。
* 直属上级、汇报链，以及管理员的「本人负责」「本人及下属负责」范围（ADR 0034 D5 删除）。
* 改变账号、密码、停用规则（ADR 0029 不变）。
* 新增 / 删除 / 恢复应用的接口与对话框（Spec 0016 工单 5）；Priority 设置（Spec 0014 工单 4）。

## 方案

### 数据

一个 Alembic 迁移 `20261124_0001_configurable_permissions`（第四轮的锁定与功能删除并入同一迁移；若已发布则另建 `20261125_0003_owner_console_lock`），SQLite（batch mode）与 MSSQL 都可 upgrade / downgrade。

| 对象 | 变化 |
|---|---|
| 新表 `role_permission_sets` | `role` PK（`admin` · `application_owner`；平台管理员不存，固定全部）；`permissions`（JSON 数组，取值见 ADR 0034 D2 减去 ADR 0035 删除的 `update_work_fields`、`view_audit`，不含 `manage_access`；`application_owner` 行不得含 `maintain_application` / `maintain_owners`）；`updated_by`、`updated_at`、`row_version`。初始值：管理员 = 四项查看、`download_remediation_package`、`set_priority`、`set_application_sla`、`upload_scan_results`、`void_manual_upload`、`maintain_application`、`maintain_owners`；应用负责人 = 四项查看、`download_remediation_package`、`upload_scan_results`、`void_manual_upload` |
| 新表 `person_permission_overrides` | `person_oid`、`role`（`admin` · `application_owner`）、`permission`、`granted`（布尔：开放 / 收回）、`updated_by`、`updated_at`；主键（`person_oid`, `role`, `permission`）；`people.row_version` 作为该人调整的乐观锁。不允许 `manage_access`，`application_owner` 行不允许 `maintain_application` / `maintain_owners`；迁移删除已有的此类行与全部 `update_work_fields` / `view_audit` 行，迁移报告列出受影响的人。应用负责人行在不再负责任何应用时保留 |
| `user_roles` | `role` 允许值改为 `dashboard_admin` · `admin`；新增 `scope_rule`（`all` · `selected`；`dashboard_admin` 固定 `all`）、`application_ids`（JSON，仅 `selected`）、`row_version`。数据迁移：`it_head` / `security_admin` → `admin`（同一人两行合并为一行），范围取自 `user_access.scope_all / application_ids` |
| `people` | 结构不变（不新增 `manager_oid`）；`row_version` 沿用 Spec 0013 的手动加 1 规则 |
| `user_access` | 迁移后删除；`pages` 不再使用。迁移报告（CLI 输出 JSON）列出曾被收窄页面的人员 |
| `application_owners` | 结构不变，每个应用 1–2 位；按应用（`PUT /api/applications/{id}/owners`）与按人（`PUT /api/gateway/users/{oid}/access` 的 `owned_application_ids`）两条入口写同一份数据、同一校验；应用负责人角色由此推导（已删除的应用不计，Spec 0016） |
| `audit_events.action` | 新增 `access.role_permissions_changed`（角色、前后功能列表）、`access.person_permissions_changed`（人、角色、前后个人调整）；`access.changed` 的 `details` 改为角色分配前后值（含数据范围），均归入「登录与权限」。`application.owners_changed` 无论从哪个入口修改，每个应用一条（前后负责人，`details.source` 标出入口）；新增 `application.importance_changed`（前后重要程度，`details.source` 标出入口） |
| 配置 | `SSCC_ESCALATION_STEP_BUSINESS_DAYS=3`（逾期满 n 个香港工作日仍未 Done 时提醒管理员）；Registry `escalation_contact` 不再参与升级（字段保留只读） |

### 授权

* `can(principal, cap, application_id)`：存在一条角色分配，其有效功能（角色默认，加上此人对该角色开放的、减去收回的个人调整）含 `cap`，且 `application_id` ∈ 该分配的数据范围。平台管理员恒真。
* `visible_application_ids(principal, cap)`：各分配中含 `cap` 的范围之并集；任一为 `all` 返回「全部」。已删除的应用不在任何范围内（Spec 0016）。
* `selected` 是固定清单，唯一例外：该管理员新增的应用自动加入其清单（Spec 0016）。
* 页面：`overview` ← `view_overview`；`findings` ← `view_findings` 或 `view_scan_runs`；`reports`（报告）← `view_reports`。首页：`overview` 优先，否则第一个可见页。
* 管理后台页签：「人员」「角色与权限」← `manage_access`；「应用」← 在任一应用持有 `maintain_application` 或 `maintain_owners`，只列这两项功能范围并集内的应用。
  这两项只能来自平台管理员或管理员的角色分配，所以只持有应用负责人角色的人没有管理后台。
* 修改负责人按应用判定 `maintain_owners`，修改重要程度按应用判定 `maintain_application`；应用负责人角色不能持有这两项。成为负责人即获得该应用的应用负责人角色，
  因此持有 `maintain_owners` 的管理员在其范围内可间接授权；靠「应用」页签与服务端审计核对（ADR 0035 D4）。
* 对象级：对象所属 Application 不在该用户任何查看类功能的范围内 → 404；可见但缺所需功能 → 403。
* 审计：照常写入；界面不提供查看，`GET /api/audit-events` → 404（ADR 0035 D4）。

### API

| 方法 / 路径 | 角色 / 功能 | 请求 / 响应 | 错误 · 审计 |
|---|---|---|---|
| `GET /api/me` | 已登录 | 返回 `roles[]`（`role`、`scope_rule`、`application_ids`、`derived`）、`permissions`（每个功能的 `{all, application_ids}`）、`pages`、`home`、`admin_console`（可见页签：`people` · `roles` · `applications`；空数组 = 无管理后台入口，只持有应用负责人角色的人恒为空）；删除 `active_role`、`capabilities` 平铺列表 | — |
| `POST /api/me/active-role` | — | 退役 | 404 |
| `GET /api/gateway/users` | `manage_access` | 每人：账号区字段（Spec 0013）、角色分配、负责的应用（`owned_application_ids`）、个人调整（按角色）、`has_adjustments`、`row_version` | 403 |
| `PUT /api/gateway/users/{oid}/permissions` | `manage_access` | `{row_version, adjustments: [{role, permission, granted}]}`（整组替换；与角色默认相同的项不保存）；无 `reason` | 422 `permission_locked`（`manage_access`；`application_owner` × `maintain_application` / `maintain_owners`）· `unknown_permission`（含已删除的 `update_work_fields`、`view_audit`）· `role_not_held`（只能调整此人持有或曾持有的角色）；409；审计 `access.person_permissions_changed` |
| `PUT /api/gateway/users/{oid}/access` | `manage_access` | `{row_version, roles: [{role, scope_rule, application_ids}], owned_application_ids}`；`owned_application_ids` 为此人负责的全部应用（整组替换，空数组 = 不再负责任何应用），写入 `application_owners`；无 `reason`；全部成功或全部失败 | 422 `unknown_role` · `scope_rule_invalid`（管理员只能 `all` / `selected`）· `selected_requires_applications` · `cannot_remove_own_admin_role` · `last_admin` · `owners_full`（某应用已有 2 位负责人）· `owners_empty`（某应用将没有负责人）——两项负责人错误返回应用名与现有负责人；404 未知应用；409；审计 `access.changed`，负责人有变化的每个应用一条 `application.owners_changed` |
| `PUT /api/gateway/users/{oid}/manager` | — | 删除 | 404 |
| `GET /api/gateway/roles` | `manage_access` | 三个角色：功能列表、锁定项（`manage_access`；应用负责人另锁 `maintain_application`、`maintain_owners`）、持有人数（应用负责人为推导人数）、有个人调整的人数 | 403 |
| `PUT /api/gateway/roles/{role}/permissions` | `manage_access` | `{row_version, permissions[]}`；无 `reason` | 422 `role_locked`（`dashboard_admin`）· `permission_locked`（`manage_access`；给 `application_owner` 加 `maintain_application` / `maintain_owners`）· `unknown_permission`；409；审计 `access.role_permissions_changed` |
| `GET /api/applications?manage=true` | 任一应用的 `maintain_application` 或 `maintain_owners` | 「应用」页签：两项功能范围并集内的应用：名称、重要程度、负责人、接入状态、`row_version`、行级 `permissions {maintain_application, maintain_owners}`；已删除应用（`removed=true`）见 Spec 0016 | 两项功能都没有 → 403 |
| `PUT /api/applications/{id}/owners` | `maintain_owners` × 该应用（原为 `maintain_application`） | `{row_version, owner_oids}`（1–2 位，整组替换）；入口：问题列表组头、Application Detail、「应用」页签「负责人与重要程度」 | 404 应用不可见；403；422 空、超过 2 位、重复或未知人员；409；审计 `application.owners_changed` |
| `PATCH /api/applications/{id}`（`importance`） | `maintain_application` × 该应用 | `{row_version, importance}`（`critical` · `high` · `medium`）；入口：「应用」页签「负责人与重要程度」、Application Detail「配置应用」；不填原因。对话框两项都改时先提交重要程度，再用返回的 `row_version` 提交负责人；第二步失败时就地提示，已保存的重要程度不回滚 | 404；403；422 取值无效；409；审计 `application.importance_changed`（前后值；其余配置字段仍为 `application.updated`） |
| 其余业务端点 | — | 授权全部改为 `can(…, cap, application_id)`；对象 `permissions` 字段按同一判定生成 | 404 / 403 规则同上 |

`X-SSCC-Role` 请求头被忽略；`X-SSCC-Dev-User`（dev 模式）不变。

### 页面

| 模块 | 内容 | 操作 | 六态 |
|---|---|---|---|
| 侧栏 | 导航只来自 `/api/me.pages`（总览 / 安全问题 / 报告）；「管理后台」入口在 `admin_console` 非空时显示（只持有应用负责人角色的人不显示） | 删除「查看身份」 | — |
| 管理后台 | 页签按 `/api/me.admin_console` 显示；只有「应用」页签的人直接进入「应用」 | — | 没有任何页签时访问 `/gateway` 为 404 页 |
| 管理后台 › 人员 | 用户列表（标签：平台管理员 / 管理员 / 应用负责人、已停用、未设置密码、个人调整…）；详情：账号区（Spec 0013）、角色（三个角色都可勾选）：管理员勾选后选数据范围「全部应用（默认，含以后新增）/ 指定应用」，选「指定应用」时出现应用多选；应用负责人勾选后出现应用清单，勾选此人负责的应用，每个应用旁显示其现有其他负责人 | 「保存」直接生效，toast「已保存」；无原因、无核对框 | 422 错误就地显示：最后一位平台管理员、不能撤销自己的平台管理员、「{应用} 已有 2 位负责人（{姓名}），请先移除一位」、「{应用} 至少需要 1 位负责人」 |
| 管理后台 › 人员 › 功能 | 此人每个角色一列（标出数据范围），按查看 / 处理 / 上传 / 管理分组；默认跟随角色；与角色默认不同的项标「个人调整」；平台管理员列固定全选；`manage_access` 一行锁定；应用负责人一列的 `maintain_application` / `maintain_owners` 锁定为不勾选，标「不可授予应用负责人」 | 勾选后「保存」直接生效；逐项或整列「恢复角色默认」 | 人员列表显示「个人调整」标签 |
| 管理后台 › 角色与权限 | 功能 × 三个角色勾选表（查看类四项，没有「查看审计」；处理类没有「更新工作字段」）；平台管理员列全勾且禁用；`manage_access` 一行锁定；应用负责人一列的「维护应用配置」「修改应用负责人」锁定为不勾选；每列显示持有人数与「n 人有个人调整」 | 勾选后「保存」直接生效；已个人调整的项不随角色默认变化 | 409 时提示刷新 |
| 管理后台 › 应用 | 数据范围内的应用：名称、重要程度、负责人、接入状态；平台管理员另有「已删除」 | 每行「负责人与重要程度」（需该应用 `maintain_owners` 或 `maintain_application`）；「新增应用」「删除」需 `maintain_application`，「恢复」只对平台管理员（行为见 Spec 0016） | 无应用时空态；负责人 422 就地显示 |
| 负责人与重要程度（管理后台 › 应用） | 上方重要程度（关键 / 高 / 中，单选），下方当前 1–2 位负责人 | 重要程度需该应用 `maintain_application`、负责人需 `maintain_owners`，缺少的一项只读；「保存」不填原因，只提交有变化的项；toast「已保存」 | 没有变化时「保存」不可用；少于 1 位或多于 2 位负责人不能保存；409 提示刷新 |
| 修改负责人（问题列表组头、Application Detail） | 当前 1–2 位负责人 | 人员搜索，整组替换后保存；需该应用 `maintain_owners`；不含重要程度 | 无功能时不显示入口；少于 1 位或多于 2 位不能保存 |
| 各业务页 | 按钮与入口只看 `/api/me.permissions` 或对象 `permissions`；删除 `active_role` 判断 | — | — |

### 通知

* Critical / High 新问题：立即通知负责人。即将到期：每日摘要给负责人。逾期当日：负责人。
* 逾期满 `SSCC_ESCALATION_STEP_BUSINESS_DAYS`（默认 3）个香港工作日仍未 Done：通知 `view_overview` 数据范围覆盖该应用的每位管理员。只有负责人、管理员两个层级。
* `notifications.dedupe_key` 含层级，同一层级不重复发送。已删除的应用不发送任何提醒（Spec 0016）；Priority 不影响提醒（Spec 0014）。

### 调度 / CLI

* `uv run sscc-auth migrate-roles --dry-run | --apply`：输出迁移报告（角色合并、范围、被收窄页面的人员）；Alembic 迁移调用同一逻辑。
* `sscc-auth set-password <email> --grant-admin` 授予 `dashboard_admin`（不变）。

## 验收标准

1. [ ] 迁移后 `user_roles` 只有 `dashboard_admin` / `admin`、`scope_rule` 只有 `all` / `selected`；原 IT Head、Security Admin 均为 `admin` 且范围与迁移前一致；`user_access` 不存在，`people` 没有 `manager_oid`；SQLite 与 MSSQL upgrade / downgrade 通过。
2. [ ] 默认功能（`role_permission_sets` 初始值与各角色持有人的 `/api/me.permissions`）与 ADR 0034 D2（减去 ADR 0035 删除项）逐项一致：任何人的功能清单都没有 `update_work_fields`、`view_audit`；
   管理员有四项查看、`set_priority`、`set_application_sla`、`void_manual_upload`、`maintain_application`、`maintain_owners`；
   应用负责人有四项查看、`download_remediation_package`、`upload_scan_results`、`void_manual_upload`，没有 `set_priority`、`set_application_sla`、`maintain_application`、`maintain_owners`。
3. [ ] 同一人是管理员（指定应用：A）+ 应用 B 的负责人：在 A 上可调整应用 SLA、修改负责人与重要程度，在 B 上 403；A、B 都在总览可见；管理后台「应用」页签只列 A；无「查看身份」。
4. [ ] 平台管理员把「调整应用 SLA」勾给应用负责人并保存，不弹确认框；应用负责人下一次请求即可对自己的应用使用「批量调整 SLA」，对其他应用返回 404。
5. [ ] `PUT /api/gateway/roles/dashboard_admin/permissions` → 422 `role_locked`；给管理员或应用负责人加 `manage_access` → 422 `permission_locked`；
   给应用负责人角色加 `maintain_owners` 或 `maintain_application` → 422 `permission_locked`，「角色与权限」中这两格为禁用的不勾选状态；带 `update_work_fields` 或 `view_audit` → 422 `unknown_permission`。
6. [ ] 管理员 `scope_rule` 为 `owned` 或 `owned_and_reports` → 422 `scope_rule_invalid`；`selected` 不带应用 → 422 `selected_requires_applications`；`PUT /api/gateway/users/{oid}/manager` → 404。
   范围为 `all` 的管理员下一次请求即可看到新登记的应用；`selected`（A）只看到 A。
7. [ ] 去掉应用负责人的 `view_findings` 与 `view_scan_runs` 后，其侧栏没有「安全问题」，直接访问 `/findings` 与 `GET /api/findings` 被拒绝。
8. [ ] 撤销最后一位启用中的平台管理员 → 422 `last_admin`；撤销自己的平台管理员 → 422 `cannot_remove_own_admin_role`。
9. [ ] 每次保存写审计（操作人、时间、前后值），审计中没有原因字段也能完整回放。
10. [ ] 任何人的侧栏都显示「报告」而不是「报告与审计」，报告页没有审计页签；`GET /api/audit-events` → 404；权限保存、负责人与重要程度修改仍在 `audit_events` 中写入并保持哈希链连续。
11. [ ] 逾期当日只通知负责人；逾期满 3 个香港工作日仍未完成时，通知范围为全部的管理员与指定应用含该应用的管理员，指定应用不含该应用的管理员收不到；
    第 3 个工作日前已 Done 则不通知管理员；两个层级都不重复发送；`SSCC_ESCALATION_STEP_BUSINESS_DAYS=5` 时管理员提醒推迟到第 5 个工作日。
12. [ ] 界面、API 文本与导出中不再出现 IT Head、Security Admin、直属上级；`POST /api/me/active-role` → 404。
13. [ ] rbac-matrix §6 的负测全部通过。
14. [ ] 给应用负责人 Daniel Chan 个人开放「调整应用 SLA」：他能对自己负责的应用使用「批量调整 SLA」，其他应用负责人看不到入口；
    他的人员行显示「个人调整」，「角色与权限」显示「1 人有个人调整」；人员详情「功能」区他的应用负责人一列中「维护应用配置」「修改应用负责人」为锁定的不勾选，标「不可授予应用负责人」。
15. [ ] 之后把应用负责人的角色默认加上「调整应用 SLA」再去掉：Daniel Chan 的个人调整保持开放，其余应用负责人跟随角色默认。
16. [ ] 个人调整 `manage_access`、或给应用负责人一列调整 `maintain_application` / `maintain_owners` → 422 `permission_locked`；调整立即生效，不填原因，审计含前后值。
    迁移前已存在的应用负责人 × 这两项的个人调整被删除，迁移报告列出这些人。
17. [ ] 应用负责人默认可在本人负责的应用上传与作废扫描结果（Spec 0016 验收 13）；对其他应用 404。
18. [ ] 平台管理员在「人员」给 Wong Ka Ho 勾选应用负责人并勾选 Datafabric2、Client Portal 后保存：`application_owners` 更新，问题列表组头与 Application Detail 立即显示他；
    写一条 `access.changed` 与两条 `application.owners_changed`（每个应用一条）；他下一次请求获得这两个应用的应用负责人角色。
19. [ ] 「人员」中勾选一个已有 2 位负责人的应用 → 422 `owners_full`，就地显示应用名与两位现有负责人；取消某人在其唯一负责应用上的勾选 → 422 `owners_empty`；两种情况下同一次保存的其他修改都不写入。
20. [ ] 管理员（指定应用：A）在问题列表组头修改 A 的负责人成功并写审计；调用 `PUT /api/applications/B/owners`（B 不在范围）→ 404；没有 `maintain_owners` 的人看不到「修改」入口，调用返回 403。
21. [ ] 管理员（指定应用：A、B）的 `/api/me.admin_console` 只有 `applications`：侧栏出现「管理后台」，只有「应用」页签，只列 A、B（名称、重要程度、负责人、接入状态），没有「已删除」；
    其 `GET /api/gateway/users` → 403。平台管理员看到三个页签与「已删除」。只持有应用负责人角色的人（无论角色默认与个人调整如何）没有「管理后台」入口，访问 `/gateway` 为 404 页，`GET /api/applications?manage=true` → 403。
22. [ ] 管理员在「应用」页签点 Gold Bar 的「负责人与重要程度」：对话框上方重要程度、下方负责人；把重要程度由「中」改为「关键」并保存（不填原因）：写一条 `application.importance_changed`（前后值），
    负责人未变时不写 `application.owners_changed`；Application Detail 显示「关键」，总览应用列表默认排序随之变化（Spec 0014 验收 17）。
    被收回 `maintain_application` 的管理员在对话框中重要程度只读、仍可改负责人；问题列表组头与 Application Detail 的「负责人」对话框没有重要程度。

## 测试策略

* 后端：`can()` 的属性测试（随机角色分配 × 范围 × 功能 × 个人调整 × 应用，断言应用负责人角色永不持有两项管理功能）；默认功能表与 ADR 0034 D2 / ADR 0035 对账；`owned_application_ids` 的全部成功或全部失败与 1–2 校验；重要程度修改与审计；
  按应用与按人两条入口写同一份负责人登记；迁移 dry-run / apply 对账；全部端点的 404 / 403 负测矩阵；通知升级时间线（负责人 → 管理员、去重、提前 Done）。
* 前端：`/api/me` 新形状（`admin_console` 页签）；管理后台三个页签的保存与错误；锁定格的禁用状态；「负责人与重要程度」对话框按功能只读；无 `active_role` 残留（类型检查保证）。
* 浏览器：平台管理员调整角色功能、个人调整与负责人勾选后，用另一账号刷新核对导航、按钮与问题列表组头；指定应用的管理员只见「应用」页签。

## 工单

| # | 工单 | 阻塞于 | 验证方式 |
|---|---|---|---|
| 1 | 最小闭环：迁移（三角色、`role_permission_sets` 按 ADR 0034 D2、`user_roles` 范围 `all` / `selected`、删除 `user_access`）+ `can()` 逐对判定 + `/api/me` 新形状（含 `admin_console`）+ 删除查看身份 | — | 验收 1、12 |
| 2 | 页面由功能推导（报告 ← `view_reports`）；各端点与对象 `permissions` 切换到新判定（`PUT …/owners` 改为 `maintain_owners`）；删除审计页签与 `GET /api/audit-events` | 1 | 验收 2、3、7、10、13、20 |
| 3 | 角色功能 API 与「角色与权限」页签（含应用负责人两项锁定） | 1、2 | 验收 4、5 |
| 4 | 「人员」页签：三个角色可勾选、管理员数据范围二选一、应用负责人勾选负责的应用（写 `application_owners`）、保存即生效与错误（删除核对框） | 1、3 | 验收 6、8、9、18、19 |
| 5 | 个人调整：`person_permission_overrides`、`PUT …/permissions`、`can()` 叠加、人员「功能」区与标签 | 1、3 | 验收 14–16 |
| 6 | 「应用」页签：`GET /api/applications?manage=true`、应用列表与「负责人与重要程度」对话框（`application.importance_changed`；新增 / 删除 / 恢复入口由 Spec 0016 工单 5 接入） | 2 | 验收 21、22 |
| 7 | 逾期升级：负责人 → 数据范围覆盖该应用的管理员 | 1 | 验收 11 |
| 8 | 文档、UAT、rbac-matrix 负测清单 | 2–7 | 验收 17；两组命令全绿；UAT 签署 |

## 实施记录（2026-11-25）

* 工单 1–7 实施（后端 commit a9992af：三角色迁移、`role_permission_sets` / `person_permission_overrides`、逐对 `can()`、
  `/api/me` 新形状、`/api/gateway/users/{oid}/access` 与 `…/permissions`、`/api/gateway/roles`、逾期升级到覆盖该应用的管理员）。
* 前端：`lib/permissions.ts`（`can` 只用于显示，服务端判定）、导航由 `/api/me.pages` 推导、管理后台入口由 `admin_console` 决定（没有页签则 404 页）；
  管理后台三个页签 `pages/console/Access.tsx`（三行角色、管理员数据范围、负责的应用与其他负责人、个人调整列、当前可见应用、一次保存）、
  `Roles.tsx`、`Apps.tsx`（负责人与重要程度、新增 / 删除、平台管理员恢复）；删除「预览变更」对话框与页面组合。
* 「人员」的一次保存依次调用 `PUT …/access`（角色、范围、负责的应用）与 `PUT …/permissions`（个人调整），两次各自审计；
  第二次失败时第一次已生效，页面刷新后显示真实状态并提示错误。
* 浏览器核对：给一位应用负责人加管理员角色与一项个人调整并保存（toast、标签、角色表「1 人有个人调整」）；应用页签删除与恢复。

## 未决

* 无。
