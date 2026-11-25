# Design — SSCC

本文件只维护指针，不写细节。

| 问题 | 位置 |
|---|---|
| 设计原则、布局、组件、状态、图表、迁移规则 | [docs/design/design-system.md](docs/design/design-system.md) |
| 唯一 token 来源 | [frontend/src/styles/tokens.css](frontend/src/styles/tokens.css) |
| 界面文案（zh-CN 默认、en） | [frontend/src/i18n/](frontend/src/i18n/)；服务端叙述模板 [backend/sscc/analytics/narrative.py](backend/sscc/analytics/narrative.py) |
| v2 页面与视觉（中文默认、指标带、页面筛选、侧栏与标题品牌色） | [ADR-0024](docs/adr/0024-v2-ui-redesign-zh-default-and-owner-first.md) · [Spec 0011](docs/specs/0011-v2-ui-redesign-and-i18n.md) · [原型](docs/design/prototype/index.html) |
| 登录页与测试账号：CSOP 企业账号（@csopasset.com）登录；测试阶段一个测试账号；之后由权限门户开通权限 | [ADR-0026](docs/adr/0026-sign-in-and-test-account.md) · [Spec 0012](docs/specs/0012-sign-in-and-access-onboarding.md) |
| 管理员开通的账号与密码：登录卡片「设置新密码」一步、侧栏「修改密码」、权限门户账号区与一次性密码框（`PasswordField` / `SecretReveal`） | [ADR-0029](docs/adr/0029-admin-managed-password-sign-in.md)（Accepted）· [Spec 0013](docs/specs/0013-admin-managed-accounts-and-passwords.md)（Done） |
| 第七轮评审：侧栏 CSOP 标志与「安全扫描工作台」、侧栏字号、指标带三主格占一半并与趋势卡对齐、页头视图切换加大、趋势浮窗不溢出 | [ADR-0028](docs/adr/0028-sidebar-csop-brand-and-kpi-band-split.md)（Accepted；原型已于 2026-11-24 同步） |
| 2026-11-25 第四轮（原型第十一轮）：删除工作字段（预计完成时间、工作说明、处理中），问题详情右栏为只读「整改状态」卡；应用负责人没有管理后台（`maintain_application` / `maintain_owners` 锁定）；管理后台 › 应用「负责人与重要程度」，重要程度决定总览应用列表默认排序；「报告与审计」改为「报告」，删除审计视图；整改包一个应用一个、组头「下载整改包（n）」直接可用，删除卡片勾选 | [ADR-0035](docs/adr/0035-drop-work-fields-and-audit-view-importance-sort-package-per-application.md) · Spec 0014 / 0015（第四轮修订，待批准）· [原型](docs/design/prototype/index.html)（第十一轮） |
| 2026-11-25 第三轮（原型第十轮）：管理员决定 Priority 与期限、应用负责人执行整改，管理员范围只有全部应用 / 指定应用（删除直属上级与汇报链）；Priority 按「应用 × 严重级别」设置（筛选卡「批量调整 Priority」，待整改卡片 P0–P3 中性标签，不改到期日与统计）；删除选择条与批量更新；管理后台三个页签（人员 / 应用 / 角色与权限），三个角色都可勾选；「新增应用」移到扫描运行与管理后台「应用」，「删除应用」在应用行「⋯」菜单（不物理删除，可恢复）；上传扫描结果简化（工具或厂商选填、删除测试范围与复测类型、「确认后将转为已完成的问题（n）」、Word 报告） | [ADR-0034](docs/adr/0034-admin-owner-split-priority-by-application-and-simpler-upload.md) · Spec 0014–0016（第三轮修订，待批准）· [原型](docs/design/prototype/index.html)（第十轮） |
| 2026-11-24 第二轮：整改看板并入安全问题列表的「待整改 \| 已完成」两列（紧凑卡片、组头整改包；选择条已被 ADR-0034 删除）、安全问题应用多选、总览删除看板且应用列表数字钻取到安全问题、应用负责人默认可上传、按人调整功能 | [ADR-0033](docs/adr/0033-board-in-findings-and-per-person-permissions.md) · Spec 0014–0016（待批准）· [原型](docs/design/prototype/index.html)（第九轮） |
| 2026-11-24 需求修订：总览承载整改看板（已被 ADR-0033 取代）、删除 Applications 页；三个角色（平台管理员 / 管理员 / 应用负责人）、可调整功能权限、数据范围与汇报链（汇报链已被 ADR-0034 删除）、「管理后台」；安全问题 › 扫描运行「上传扫描结果」（SARIF / JSON、PDF 草稿确认、手工录入） | [ADR-0030](docs/adr/0030-overview-hosts-remediation-board.md) · [ADR-0031](docs/adr/0031-three-roles-configurable-permissions-and-scope.md) · [ADR-0032](docs/adr/0032-manual-scan-upload-and-pdf-parsing.md)（Accepted）· [Spec 0014](docs/specs/0014-overview-remediation-board.md) · [Spec 0015](docs/specs/0015-three-roles-configurable-permissions.md) · [Spec 0016](docs/specs/0016-manual-scan-upload.md)（待批准，未实施）· [原型](docs/design/prototype/index.html)（已同步） |
| 为什么选这个设计系统 | [ADR-0011](docs/adr/0011-design-system.md) |
| 为什么用 CSS 变量 + 全局类而不是组件库 | [ADR-0012](docs/adr/0012-frontend-styling.md) |
| 现状代码与目标架构的落差 | [docs/architecture.md](docs/architecture.md) |
| 数据契约（API、表、字段） | [docs/PRD.md](docs/PRD.md) §7–§11 · [docs/field-dictionary.md](docs/field-dictionary.md) |
| 其它决策 | [docs/adr/](docs/adr/) |

硬性约束（详见 design-system.md）：

- 页面大标题下不加副标题，不加解释性小字。
- 工作区（主内容）宽度 ≥ 视口 80%。
- 颜色、字号、圆角、阴影只用 token；间距 token 尚未定义（design-system.md §11）；新代码不写内联样式。
- DQ 异常显示状态，不显示 0。
- 筛选按页面独立：每个业务页面有自己的页面筛选，不做全局筛选（ADR-0024 D14）。
- 品牌蓝 `--brand*` / `--side-*` 只用于侧栏与标题，不用于链接、按钮或数据（ADR-0024 D15）。
