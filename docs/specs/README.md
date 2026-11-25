# Specs

每个需求一份，文件名 `NNNN-<kebab-name>.md`，编号只增。spec 是对话的产物：grill 收敛后固化，批注循环到认可，
然后切工单。spec 未批准不写代码。

| 编号 | 需求 | 状态 |
|---|---|---|
| [0001](0001-system-page.md) | System / Data Sync 页 | Done；页面与 `/api/admin/*` 已被 ADR 0013 取代（Worker 备份 / 校验与 `/api/system/health` 保留） |
| [0002](0002-management-portfolio.md) | 历史管理者视角改版 | Done；页面范围由 spec 0010 取代 |
| [0003](0003-remediation-progress-and-sla.md) | 历史 30 d 进度与看板；SLA 天数规则保留 | 页面范围由 spec 0010 取代 |
| [0004](0004-workflow-run-monitoring.md) | Findings 内 Scan Runs 的查询与分组基础 | Partially superseded；页面范围由 spec 0010 取代 |
| [0005](0005-event-driven-remediation-analytics.md) | 被否决的 Work Item / Release Manifest 与旧分析页方案 | Superseded；不实施 |
| [0006](0006-scan-provenance-and-fingerprint.md) | CI / CD 扫描分层、Artifact 来源与旧 Fingerprint v2 方案 | Draft（Fingerprint / 状态由 spec 0009 取代） |
| [0007](0007-automatic-github-remediation-linking.md) | 原 PR base/head 修复归因方案 | Superseded before approval（spec 0008） |
| [0008](0008-scan-presence-two-state-lifecycle.md) | 扫描出现即 To do、消失即 Done；单一响应时间 | Done（批准 2026-11-10，实施 2026-11-20） |
| [0009](0009-source-independent-fingerprint-and-series-state.md) | Source-independent `Rule + Finding + Location` Fingerprint；多 Scan Series 聚合状态与乱序纠错 | Done（批准 2026-11-13，实施 2026-11-20） |
| [0010](0010-v2-functional-scope-and-page-access.md) | v2 四角色、页面权限、四页功能范围、Applications 整改包 / 完成反馈与首页 / Run 边界 | Done（批准 2026-11-18，ADR 0023 修订；实施 2026-11-20）；角色与页面部分被 0015 取代，Applications 部分被 0014 取代 |
| [0011](0011-v2-ui-redesign-and-i18n.md) | v2 界面重设计与中英文切换（ADR 0024 / 0025 / 0027）：简体中文默认、四页页面筛选、应用风险趋势、Findings 分组、按 Application 分节的整改看板、应用 SLA 批量设置、报告与审计 | Done（批准并实施 2026-11-20） |
| [0012](0012-sign-in-and-access-onboarding.md) | 登录页与测试账号（ADR 0026）：CSOP 企业账号（@csopasset.com）登录；测试阶段一个测试账号；之后由权限门户开通权限 | Approved（2026-11-20）；工单 1–6 已实施，Entra（工单 7）待租户注册；测试账号与「不做修改密码」部分被 spec 0013 取代 |
| [0013](0013-admin-managed-accounts-and-passwords.md) | 管理员开通的账号与密码（ADR 0029）：`password` 模式取代 `local_test`；门户设置 / 重置密码（只显示一次）、改邮箱、停用；首次登录必须改密；侧栏修改密码 | Done（批准并实施 2026-11-23） |
| [0014](0014-overview-remediation-board.md) | 删除 Applications 页；整改看板并入安全问题问题列表（按应用分组、待整改 / 已完成两列、组头按应用下载整改包）；Priority 按「应用 × 严重级别」设置（批量调整 Priority，删除批量更新）；删除工作字段；安全问题与总览 Application 多选；总览应用列表钻取与重要程度默认排序（ADR 0030 / 0033 / 0034 / 0035） | Draft（2026-11-24，同日第二轮修订；2026-11-25 第三轮按 ADR 0034、第四轮按 ADR 0035 修订） |
| [0015](0015-three-roles-configurable-permissions.md) | 三个角色（平台管理员 / 管理员 / 应用负责人，按谁决定 / 谁执行分工）、可调整的功能权限与个人调整、数据范围规则（管理员全部 / 指定应用）、管理后台三个页签（人员 / 角色与权限 / 应用，负责人可按人勾选，「负责人与重要程度」；应用负责人没有管理后台）、删除审计页签与 `view_audit`、逾期升级给管理员（ADR 0031 / 0033 / 0034 / 0035） | Draft（2026-11-24，同日第二轮修订；2026-11-25 第三轮按 ADR 0034、第四轮按 ADR 0035 修订） |
| [0016](0016-manual-scan-upload.md) | 手动上传扫描结果（数据接入与结果补充）：SARIF / JSON 与 PDF / Word 解析为待确认草稿、手工录入、手动检测序列（应用 + 测试类型，确认前列出将转为已完成的问题）与作废；新增、删除与恢复应用（ADR 0032 / 0034） | Draft（2026-11-24；2026-11-25 第三轮按 ADR 0034 修订，第四轮按 ADR 0035 小改）；PDF / Word 厂商模板与 AI 抽取待 PRD §14.2 D8 / D9 |

## 模板

```markdown
# Spec NNNN — <名称>

* Status: Draft / Approved / Done
* PRD: §x.y · ADR: 000x · CONTEXT 新词: …

## 问题
一句话：谁、在什么场景、缺什么。

## 范围
做什么 / 不做什么。

## 方案
### 数据
表、字段、迁移（引用 field-dictionary）。
### API
方法 / 路径 / 角色 / 请求 / 响应 / 错误码 / 审计事件。
### 页面
模块表（模块 · 内容 · 操作 · 六态表现）。遵守 design-system.md。
### 调度 / CLI
新增任务与子命令。

## 验收标准
可执行、可勾选；每条对应至少一个测试或一次浏览器核对。

## 测试策略
后端 / 前端 / 浏览器。

## 工单
| # | 工单 | 阻塞于 | 验证方式 |
第一张永远是最小闭环。

## 未决
问题 · 建议 · 谁定。
```
