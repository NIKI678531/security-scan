# Requirements — SSCC

需求真相源分层存放，本文件只做入口。

| 优先级 | 问题 | 位置 |
|---|---|---|
| 1 | 做什么、页面需求、数据 pipeline、本地数据库、待决策 | [docs/PRD.md](docs/PRD.md) |
| 2 | 原始设计共识、Azure 目标架构、MVP 范围、测试与 UAT 计划 | [docs/plan/implementation-plan.md](docs/plan/implementation-plan.md)（PRD 未覆盖时生效） |
| 3 | GitHub 输入契约（workflow、Artifact、样本） | [docs/input-contract.md](docs/input-contract.md) |
| 4 | 权限、SLA、字段 | [docs/rbac-matrix.md](docs/rbac-matrix.md) · [docs/sla-policy.md](docs/sla-policy.md) · [docs/field-dictionary.md](docs/field-dictionary.md) |
| 5 | 这次具体怎么做、验收标准 | [docs/specs/](docs/specs/) |

规则：

- PRD 与实施计划冲突，以 PRD 为准，并在 PRD 中标注裁决。
- 改口径（SLA、状态机、DQ 规则、指纹、权限、部署形态）先更新 PRD 并写 ADR，之后才允许动代码。
- 新需求进入开发前必须有 `docs/specs/` 下的 spec；PRD 中的「待实现」只是需求，不是开工许可。
