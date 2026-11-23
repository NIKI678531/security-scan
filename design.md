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
