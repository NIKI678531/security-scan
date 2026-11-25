# ADR 0034 — 管理员与应用负责人分工、按应用设置 Priority、应用增删与手动上传简化

* Status: Accepted（2026-11-25，需求方第三轮 grill 后确认；实施见 [Spec 0014](../specs/0014-overview-remediation-board.md) / [Spec 0015](../specs/0015-three-roles-configurable-permissions.md) / [Spec 0016](../specs/0016-manual-scan-upload.md) 第三轮修订，待批准）
  Superseded in part by [ADR 0035](0035-drop-work-fields-and-audit-view-importance-sort-package-per-application.md)（2026-11-25）：D1 / D2 中应用负责人「记录进度」与 `update_work_fields`、五项查看中的 `view_audit`、`maintain_application` / `maintain_owners` 可开放给应用负责人（D2、D7）、D4 工作字段与卡片勾选、D8「应用」页签对应用负责人开放
* Related: [ADR 0014](0014-application-ownership-replaces-assignment.md)、[ADR 0021](0021-source-independent-occurrence-fingerprint-and-series-state.md)、
  [ADR 0025](0025-scan-onboarding-status-and-page-data-boundaries.md)、[ADR 0031](0031-three-roles-configurable-permissions-and-scope.md)、
  [ADR 0032](0032-manual-scan-upload-and-pdf-parsing.md)、[ADR 0033](0033-board-in-findings-and-per-person-permissions.md)、[rbac-matrix.md](../rbac-matrix.md)、[sla-policy.md](../sla-policy.md)
* Supersedes：
  * ADR 0031 D2 中：管理员默认有 `update_work_fields`（改为默认关闭）；`maintain_application` 只属于平台管理员（管理员默认开启）；
    `maintain_owners` 只属于平台管理员、不可下放（管理员默认开启，可按角色或按人下放）；`set_priority`「调整 Priority、批量更新」的含义（改为 D3）。
  * ADR 0031 D4 管理员的 `owned` / `owned_and_reports` 范围规则、D5 汇报链与直属上级、D7「应用负责人在管理后台只读、不能单独授予或撤销」、
    D8「管理后台只对 `manage_access` 开放、两个页签」、D11 中「逾期提醒直属上级并沿汇报链升级」。
  * ADR 0033 D4 中的选择条「批量调整」与批量更新、D6 中「应用负责人默认没有 `void_manual_upload`」、D7 中「`maintain_owners` 不能按人开放」；D1 中总览应用列表「已逾期」数字钻取（应用列表的列以原型为准，没有已逾期列）。
  * ADR 0032 D2 / D5 的「PDF」（扩展为 PDF / Word）、D3 的上传信息、D7 的手动检测序列键与首次 / 完整 / 部分复测、D8 按测试范围确定 Asset Scope、
    D10 中「在总览应用列表标题行新增应用」。
  * sla-policy.md §1 与 CONTEXT.md 中「Business Priority = 分诊后的严重度，驱动 SLA、指标与升级」。
  * ADR 0014（负责人是责任的唯一来源）、ADR 0021（多序列聚合判定 To do / Done）与 ADR 0031 D6（「功能 × 应用」逐对合并）不变。
* 原型：已同步（[docs/design/prototype/index.html](../design/prototype/index.html) 第十轮）。

## Context

需求方审阅 2026-11-24 第二轮需求文档与原型后（2026-11-25）提出：管理员的权限不清晰，与应用负责人看起来重复；末尾权限表没有写清谁能修改应用的负责人；
「调整 Priority、批量更新」不知道是什么意思，原型里也看不到；「管理员，可按人改为指定应用、本人负责或本人及下属负责」有歧义；
管理后台要能勾选全部角色，并在这里修改应用负责人的应用；上传扫描结果的「工具或厂商」改为选填，「测试范围」删除。

核对时发现两处不一致：Priority 在 sla-policy / CONTEXT 中是「分诊后的严重度」（改了会动到期日与指标），在代码与原型中是 P0–P3 标签（SLA 仍按严重度）；
需求文档 2.2.7 的应用列表列清单与原型（Spec 0011）不同。

## Decision

1. **角色按「谁决定 / 谁执行」划分。**

   | 角色 | 定位 | 数据范围 |
   |---|---|---|
   | 平台管理员 | 系统管理者：账号、角色与功能权限 | 全部应用，全部功能，不可调整 |
   | 管理员 | 监督管控者（安全团队、部门主管）：决定先修什么、多久修完，处理传错的上传，维护应用与负责人 | 平台管理员为每一位管理员单独设置，二选一：全部应用（默认，含以后新增的）或指定应用（固定清单） |
   | 应用负责人 | 整改执行者：记录进度、下载整改包、上传与作废扫描结果 | 本人负责的应用（来自负责人登记） |

   一句话：整改进度由应用负责人填写，优先级和期限由管理员决定。三个角色都可以同时持有，仍按「功能 × 应用」逐对合并。
2. **默认功能。**

   | 功能 | 代码 | 平台管理员 | 管理员 | 应用负责人 |
   |---|---|:-:|:-:|:-:|
   | 五项查看 | `view_*` | ✔ | ✔ | ✔ |
   | 更新工作字段（预计完成时间、工作说明、处理中） | `update_work_fields` | ✔ | — | ✔ |
   | 下载整改包 | `download_remediation_package` | ✔ | ✔ | ✔ |
   | 调整 Priority（按应用 × 严重级别） | `set_priority` | ✔ | ✔ | — |
   | 调整应用 SLA | `set_application_sla` | ✔ | ✔ | — |
   | 上传扫描结果、手工录入 | `upload_scan_results` | ✔ | ✔ | ✔ |
   | 作废手动上传 | `void_manual_upload` | ✔ | ✔ | ✔ |
   | Replay、安全门禁审批 | `replay` / `decide_security_gate` | ✔ | — | — |
   | 维护应用配置（含新增、删除应用） | `maintain_application` | ✔ | ✔ | — |
   | 修改应用负责人 | `maintain_owners` | ✔ | ✔ | — |
   | 权限管理（人员、角色、数据范围、角色功能与个人调整） | `manage_access` | ✔（不可下放） | — | — |

   只有 `manage_access` 锁定在平台管理员；其余各项都可以按角色或按人（个人调整）开放或收回，并且只在持有人的数据范围内生效。
3. **Priority 是「应用 × 严重级别」的处理优先级。** 取值 P0–P3，默认 Critical P0、High P1、Medium P2、Low P3，Info 不设。
   持有 `set_priority` 的人在安全问题筛选卡「批量调整 Priority」（位于「批量调整 SLA」旁）为一个或多个应用修改，作用于这些应用当前待整改与以后出现的问题；
   不需要填写原因，每个应用写一条审计（前后值）。Priority 显示在待整改卡片上、可作为卡片排序；**不改变到期日，也不进入任何统计、KPI 或提醒**。
   单个问题不能单独修改，问题详情只读显示。到期日仍只由严重度与「应用 SLA」决定。
4. **删除批量更新。** 选择条「已选 n 个 · 批量调整 · 清除」与 `POST /api/findings/bulk` 删除。待整改卡片的勾选只用于组头「下载整改包（n）」，
   没有整改包功能的人不显示勾选框。工作字段只在问题详情逐条修改。
5. **删除直属上级与汇报链。** 管理员范围只剩 `all` / `selected`；不再维护 `people.manager_oid`。
   逾期提醒：逾期当日提醒负责人；逾期满 `SSCC_ESCALATION_STEP_BUSINESS_DAYS`（默认 3）个香港工作日仍未完成时，提醒数据范围覆盖该应用的管理员；同一层级不重复发送。
6. **应用负责人在管理后台可勾选。** 管理后台「人员」中三个角色都可以勾选；勾选应用负责人时勾选此人负责的应用。它与问题列表组头、应用详情的「负责人」
   改的是**同一份负责人登记**（`application_owners`），每个应用写一条 `application.owners_changed` 审计。每个应用 1–2 位负责人：
   加入第三位或让某个应用没有负责人的修改不能保存，就地提示应用名与现有负责人。
7. **修改应用负责人可下放。** `maintain_owners` 默认给平台管理员与管理员（只在其数据范围内），可按角色或按人开放给应用负责人。
   入口：问题列表组头、应用详情、管理后台「应用」页签（按应用）；管理后台「人员」（按人，只有平台管理员能进入这个页签）。
8. **管理后台三个页签，应用可新增与删除。**
   * 「人员」「角色与权限」只对 `manage_access`（平台管理员）开放；新增「应用」页签，对持有 `maintain_application` 或 `maintain_owners` 的人开放，
     只列其数据范围内的应用（名称、重要程度、负责人、接入状态），可新增、删除、修改负责人。
   * 「新增应用」入口移到安全问题 › 扫描运行的列表标题行与管理后台「应用」页签，总览不再提供。数据范围为指定应用的管理员新增的应用自动加入其清单。
   * 「删除应用」在扫描运行应用行「⋯」与管理后台「应用」页签：**不是物理删除**。应用从所有页面、筛选、统计与提醒中移除并停止采集，
     问题、运行、上传原件与审计全部保留；确认框显示受影响的问题数，不填原因，写审计；平台管理员可在「应用」页签「已删除」中恢复。
   * 管理员持有 `maintain_application` 后可以维护应用配置、新增与删除应用；GitHub 来源的应用在接入检查通过后置为「已接入」仍只由平台管理员执行（ADR 0025 D1 不变）。
9. **手动上传简化。**
   * 上传信息：必填应用、测试类型、测试完成日期；选填工具或厂商、版本或 commit、备注。删除测试范围与复测类型。
   * 手动检测序列 = 应用 + 测试类型（工具或厂商不参与）。同一序列**下一次确认入库**的上传中没有再出现的问题获得有效 absent；
     其余仍按 ADR 0021：手动序列与 GitHub 序列互不关闭对方发现的问题，一个问题所有曾发现它的 active 序列都消失才 Done。
   * 因为没有部分复测，确认入库前（文件与 PDF / Word 在草稿步骤、手工录入在表单中）列出「确认后将转为已完成的问题（n）」（只列确认后真正转为 Done 的问题，仍被其他 active 序列发现的不列入），
     防止把只复测了部分问题的报告当作完整结果上传。条目为 0 时只有在该序列有待整改问题时才能确认（即「本次未发现问题」）。
   * SARIF / JSON 文件与 PDF / Word 一样先进入待确认草稿。
   * 应用负责人默认可以作废本人负责应用上的任何一次上传；按钮仍叫「作废」（记录、原件与审计保留），不叫「删除」。
10. **手动问题的 Asset Scope 按位置判断。** 文件路径 → 该应用登记的仓库（无法唯一确定时不与 GitHub 问题合并）；URL → 按域名匹配的已登记环境，
    匹配不上为「应用 + 域名」；没有位置 → 应用。仍然只有 Asset Scope 与三元组完全一致才合并。
11. **Word 报告。** `.docx` 与 PDF 相同：解析为待确认草稿、逐条确认后入库、原件按 SHA-256 存证；旧版 `.doc` 不支持。AI 抽取的批准前提（PRD §14.2 D8）同样适用。

## Consequences

* 后端（Spec 0015 / 0016 实施时）：`role_permission_sets` 初始值按 D2；`person_permission_overrides` 只拒绝 `manage_access`；`user_roles.scope_rule` 只允许
  `all` / `selected`；不新增 `people.manager_oid`；`applications` 增加 Priority 映射（`priority_policy`，JSON，空为默认）与移除标记（`removed_at` / `removed_by`），
  移除后所有列表、统计、提醒与采集排除该应用；`PUT /api/gateway/users/{oid}/access` 可带应用负责人的应用列表并写入 `application_owners`；
  `manual_uploads` 删除 `scope_*`、`retest_type`、`retested_finding_ids`，`tool_vendor` 可空；`POST /api/findings/bulk` 删除。
* 现有代码中 Finding 级 `business_priority`（P0–P3）与 `priority_changes` 改为由应用映射推导、只读；迁移时丢弃逐条 Priority 修改，迁移报告列出曾被修改过的 Finding。
* 管理员能新增、删除应用和修改负责人，等于在其范围内间接授权（成为负责人就获得该应用的访问权）。靠审计与「应用」页签事后核对；`manage_access` 仍只属于平台管理员。
* 没有部分复测后，一份只复测了几条的报告会关闭同类型的其余问题；「确认后将转为已完成的问题」清单是唯一的防线，UAT 必须覆盖。
* 需求文档 2.2.7 的应用列表列清单改为与原型一致（序号与应用（负责人）、待整改、已完成、整改率、人均整改耗时、严重 / 高危 / 中危）。
* PRD、CONTEXT.md、rbac-matrix、sla-policy、fingerprint-generation-rules、input-contract、threat-model、field-dictionary、Spec 0010 / 0011 / 0014 / 0015 / 0016、
  CLAUDE.md 铁律 12、UAT 脚本与设计系统同步修改。
