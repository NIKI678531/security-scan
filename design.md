# Design — SSCC

本文件只维护指针，不写细节。

| 问题 | 位置 |
|---|---|
| 设计原则、布局、组件、状态、图表、迁移规则 | [docs/design/design-system.md](docs/design/design-system.md) |
| 唯一 token 来源 | [frontend/src/styles/tokens.css](frontend/src/styles/tokens.css) |
| 为什么选这个设计系统 | [ADR-0011](docs/adr/0011-design-system.md) |
| 为什么用 CSS 变量 + 全局类而不是组件库 | [ADR-0012](docs/adr/0012-frontend-styling.md) |
| 现状代码与目标架构的落差 | [docs/architecture.md](docs/architecture.md) |
| 数据契约（API、表、字段） | [docs/PRD.md](docs/PRD.md) §7–§11 · [docs/field-dictionary.md](docs/field-dictionary.md) |
| 其它决策 | [docs/adr/](docs/adr/) |

硬性约束（详见 design-system.md）：

- 页面大标题下不加副标题，不加解释性小字。
- 工作区（主内容）宽度 ≥ 视口 80%。
- 颜色、字号、间距只用 token；新代码不写内联样式。
- DQ 异常显示状态，不显示 0。
