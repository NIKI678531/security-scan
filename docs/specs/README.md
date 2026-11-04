# Specs

每个需求一份，文件名 `NNNN-<kebab-name>.md`，编号只增。spec 是对话的产物：grill 收敛后固化，批注循环到认可，
然后切工单。spec 未批准不写代码。

| 编号 | 需求 | 状态 |
|---|---|---|
| [0001](0001-system-page.md) | System / Data Sync 页 | Done（工单 6 待 PAT spec） |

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
