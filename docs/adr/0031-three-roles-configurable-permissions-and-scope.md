# ADR 0031 — 三个角色、可调整的功能权限、数据范围与汇报链

* Status: Accepted（2026-11-24，需求方四轮 grill 后确认；实施见 [Spec 0015](../specs/0015-three-roles-configurable-permissions.md)，待批准）
  Superseded in part by [ADR 0033](0033-board-in-findings-and-per-person-permissions.md)（2026-11-24）：D1「同一角色的功能对所有持有人相同」（改为可按「人 × 角色」个人调整）、D2 中应用负责人默认没有 `upload_scan_results`（改为默认拥有）
  Superseded in part by [ADR 0034](0034-admin-owner-split-priority-by-application-and-simpler-upload.md)（2026-11-25）：D2 中管理员默认的 `update_work_fields` / `maintain_application` / `maintain_owners` 与 `set_priority` 的含义、D4 的 `owned` / `owned_and_reports`、D5 汇报链、D7 应用负责人在管理后台只读、D8 两个页签只对 `manage_access` 开放、D11 沿汇报链升级
  Superseded in part by [ADR 0035](0035-drop-work-fields-and-audit-view-importance-sort-package-per-application.md)（2026-11-25）：D2 的 `update_work_fields` 与 `view_audit` 两行、D3 中报告与审计页需要 `view_audit`、D10 审计可见范围
* Related: [ADR 0014](0014-application-ownership-replaces-assignment.md)、[ADR 0022](0022-v2-page-boundaries-and-access.md)、
  [ADR 0023](0023-application-remediation-actions.md)、[ADR 0027](0027-owner-access-to-reports-and-audit.md)、
  [ADR 0029](0029-admin-managed-password-sign-in.md)、[ADR 0030](0030-overview-hosts-remediation-board.md)、
  [ADR 0032](0032-manual-scan-upload-and-pdf-parsing.md)、[rbac-matrix.md](../rbac-matrix.md)
* Supersedes：
  * ADR 0022 D1「Dashboard Admin、IT Head、Security Admin、Application Owner 四类角色」「按页面打包权限」及 D4 / D5 的角色—页面边界；
  * ADR 0023 D3（整改包下载按角色固定）；
  * ADR 0027 的「Owner 只能筛选、查看与导出」与 Owner 专用的审计可见规则（改为 D10 的通用规则；Owner 默认仍有报告与审计）；
  * ADR 0024 D13 中「应用 SLA 设置开放给 Dashboard Admin、IT Head、Security Admin」的角色列表（改为 `set_application_sla` 功能权限）；
  * Spec 0010 / Spec 0012 中的四角色、页面访问组合（`user_access.pages`）、「查看身份」切换与 `X-SSCC-Role`；
  * PRD §2.1–§2.3、§5.4「访问 Scope」、§10.4 中「Overdue 提醒 Security Admin」、§14.3 R13 / R14。
  * ADR 0014（Owners 是责任来源）与 ADR 0029（账号与密码）不变。
* 原型：已同步（[docs/design/prototype/index.html](../design/prototype/index.html)，含仅原型使用的「演示账号」切换）。

## Context

* 权限写死在代码里（`ROLE_CAPS`、`ROLE_PAGES`）：IT Head 与 Security Admin 拿到同一组功能，Owner 只能进 Applications 与报告，
  门户里的页面组合只能在角色已有页面上「减」。
* 需求方（2026-11-24）：有些人不属于四个角色中的任何一个，却需要看自己手下人负责的应用；「IT Head」这一称呼过于敏感；
  希望「不同角色展示不同的数据和功能」而不是「不同角色看不同页面」，并由后台配置。
* 系统里没有上下级关系，也不存部门。

## Decision

1. **三个角色。**

   | 角色 | 代码 | 数据范围 | 功能 | 获得方式 |
   |---|---|---|---|---|
   | 平台管理员（Dashboard Admin） | `dashboard_admin` | 固定为全部应用 | 全部功能，不可调整 | 管理后台授予；可以有多位，至少保留一位启用中的 |
   | 管理员（Admin） | `admin` | 默认全部应用，可按人改为指定应用 / 本人负责 / 本人及下属负责 | 按 D2 默认，平台管理员可调整 | 管理后台授予 |
   | 应用负责人（Application Owner） | `application_owner` | 固定为本人负责的应用 | 按 D2 默认，平台管理员可调整 | 登记为 Application Owner 即自动获得（ADR 0014） |

   不提供新建角色。同一角色的功能对所有持有人相同，人与人之间的差异只由数据范围区分。界面与文档不再出现 IT Head、Security Admin。
2. **功能权限与默认值。** 每项功能都只在持有人的数据范围内生效。

   | 功能 | 代码 | 平台管理员 | 管理员默认 | 应用负责人默认 |
   |---|---|:-:|:-:|:-:|
   | 查看总览（含整改看板） | `view_overview` | ✔ | ✔ | ✔ |
   | 查看安全问题与问题详情 | `view_findings` | ✔ | ✔ | ✔ |
   | 查看扫描运行与运行详情 | `view_scan_runs` | ✔ | ✔ | ✔ |
   | 查看报告、导出 CSV / PDF | `view_reports` | ✔ | ✔ | ✔ |
   | 查看审计 | `view_audit` | ✔ | ✔ | ✔ |
   | 更新工作字段（预计完成时间、工作说明、处理中） | `update_work_fields` | ✔ | ✔ | ✔ |
   | 下载整改包 | `download_remediation_package` | ✔ | ✔ | ✔ |
   | 调整 Priority、批量更新 | `set_priority` | ✔ | ✔ | — |
   | 调整应用 SLA | `set_application_sla` | ✔ | ✔ | — |
   | 上传扫描结果、手工录入（ADR 0032） | `upload_scan_results` | ✔ | ✔ | — |
   | 作废一次手动上传（ADR 0032） | `void_manual_upload` | ✔ | ✔ | — |
   | Replay | `replay` | ✔ | — | — |
   | 安全门禁审批 | `decide_security_gate` | ✔ | — | — |
   | 维护应用配置（含新增应用） | `maintain_application` | ✔ | — | — |
   | 维护负责人 | `maintain_owners` | ✔（不可下放） | — | — |
   | 权限管理（人员、角色功能、上下级） | `manage_access` | ✔（不可下放） | — | — |

   `maintain_owners` 与 `manage_access` 只属于平台管理员，不出现在管理员与应用负责人的可勾选项中——它们决定谁能看到什么，等于改权限。
   其余各项平台管理员可为管理员、应用负责人勾选或去掉，保存后对该角色全部持有人在下一次请求生效。任何功能都不能手工写 To do / Done。
3. **页面由功能推导。** 总览需要 `view_overview`；安全问题需要 `view_findings` 或 `view_scan_runs`（只有其一时只显示对应视图）；
   报告与审计需要 `view_reports` 或 `view_audit`。默认三个角色三页都可见。首页为第一个可见页面（总览优先）。没有任何可见页面的人等同未开通。
4. **数据范围规则。** `all` 全部应用（之后新增的应用自动进入）、`selected` 指定应用（静态列表）、`owned` 本人负责、
   `owned_and_reports` 本人及下属负责。范围挂在「人 × 角色」的分配上：平台管理员固定 `all`，应用负责人固定 `owned`，管理员默认 `all`、可逐人修改。
5. **汇报链。** 每个人最多一位直属上级（`people.manager_oid`），在管理后台「人员」中维护；保存时拒绝形成循环（含自己）。
   `owned_and_reports` = 本人以及汇报链下逐级所有人在 `application_owners` 中负责的应用；只按负责关系计算，下属通过角色获得的数据范围不传递。
   每次请求按当前汇报链与负责关系计算：下属接手新应用，上级立即可见；移交后立即收回。停用的下属仍按其负责关系计入。Entra 就绪后可改为同步 AD 的 manager 属性，本期手工维护。
6. **多角色按「功能 × 应用」合并。** 一个人可同时是管理员与应用负责人。某人能否在应用 A 上执行功能 P = 是否存在一个角色分配，
   其角色拥有 P 且 A 在该分配的数据范围内。不提供「查看身份」切换：删除 `X-SSCC-Role`、`POST /api/me/active-role` 与侧栏切换器；
   历史审计 `me.role_switched` 保留。页面、API、下载与导出都按同一判定；越权一律 404，有可见范围但缺功能时 403。
7. **应用负责人自动获得。** 由 `application_owners` 推导，管理后台显示为只读行，不能单独撤销，只能通过更换负责人去掉；可另加管理员角色。
   没有任何角色、也不负责任何应用的人登录仍返回 403 `access_not_granted`（Spec 0012 不变）。
8. **管理后台。** 「权限门户」改名「管理后台」，只对持有 `manage_access` 的人（平台管理员）开放，两个页签：
   * **人员**：账号区（ADR 0029 不变）、角色（平台管理员 / 管理员可勾选，应用负责人只读并列出负责的应用）、管理员的数据范围规则（选「指定应用」时选应用）、直属上级。
   * **角色与权限**：功能 × 三个角色的勾选表；平台管理员列全部勾选且不可改，`maintain_owners` / `manage_access` 两行锁定。
9. **保存即生效。** 人员与角色功能的修改点「保存」直接生效，不填原因、不弹确认框，删除原「变更前 → 变更后」核对框。
   保留的底线：每次保存写审计（操作人、时间、变更前后值，铁律 6）并带 `row_version`；不能撤销自己的平台管理员角色、不能停用自己、
   不能撤销或停用最后一位启用中的平台管理员（沿用 `cannot_remove_own_admin_role` / `cannot_disable_self` / `last_admin`）。
10. **审计可见范围。** 持有 `view_audit` 的人看到 `application_id` 在其 `view_audit` 数据范围内的事件与本人执行的事件；
    不属于任何应用的事件（登录、权限变更等）只对 `view_audit` 范围为全部应用的人可见。报告与导出按 `view_reports` 的范围过滤，范围外 `application_id` 返回 404。
11. **提醒与升级。** Critical / High 新问题立即提醒负责人；即将到期每日摘要发给负责人；逾期当日提醒负责人及其直属上级；
    持续未处理按配置天数沿汇报链逐级升级，汇报链上无人时发给数据范围覆盖该应用的管理员；同一问题不无限重复提醒。
12. **迁移。** `user_roles.role ∈ {it_head, security_admin}` → `admin`；`user_access.scope_all / application_ids` → 该管理员分配的 `all` / `selected`；
    `user_access.pages` 删除（页面改由 D3 推导），迁移报告列出曾被收窄页面的人员。Entra app role / group 映射中的 IT Head、Security Admin 映射为 `admin`。

## Consequences

* 后端：权限判定从 `ROLE_CAPS` / `ROLE_PAGES` 常量改为数据（角色功能表、带数据范围的角色分配、`people.manager_oid`），`can(principal, cap, application_id)`
  按 D6 逐对计算；`/api/me` 返回有效功能与页面，不再返回 `active_role`。细节见 Spec 0015。
* 前端：侧栏去掉「查看身份」；`active_role === "application_owner"` 一类判断全部改用 `/api/me` 功能或对象 `permissions`；管理后台新增「角色与权限」页签与直属上级字段。
* 应用负责人默认可进入安全问题与扫描运行（只见自己的应用）；平台管理员可随时收回。
* 风险：平台管理员可以把高风险功能（如上传、SLA）勾给全部应用负责人；保存即生效、不填原因，靠审计事后追溯。
* CLAUDE.md 铁律 12、PRD §2、rbac-matrix、CONTEXT.md、Spec 0010 / 0012、UAT 脚本同步修改。
