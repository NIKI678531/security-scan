# ADR 0011 — 设计系统：工作区优先的 Calm Control Room

* Status: Accepted (2026-11-04)
* Related: [design-system.md](../design/design-system.md)、`frontend/src/styles/tokens.css`、
  [plan](../plan/implementation-plan.md) §2「浅色、高信息密度企业工作台」、[ADR 0012](0012-frontend-styling.md)

## Context

前端已有一套隐含的设计语言（`tokens.css` 注释中的 "Calm Control Room"），但从未成文：没有组件清单、没有状态
规范、没有布局约束。结果是 120 处内联样式、页面文件里约 100 处字面颜色与尺寸、`components.css` 中同一组件被
定义两次、页面头带副标题与说明小字、侧栏里有一块与真实状态无关的「Platform health」文案。
新需求（System 页、Register application 向导等）开工前必须先定下设计系统，否则每个页面都会再长出一套样式。

## Decision

1. **沿用现有 token 集**（`tokens.css`）作为设计系统基础，不引入第三方组件库；视觉方向保持浅色、高密度。
2. 在其上增加四条硬性约束，优先级高于美观：
   * 工作区（主内容区）宽度 ≥ 视口 80%：侧栏 ≤ 240px，≤ 1280px 视口自动折叠；工作区不设 `max-width`。
   * 页面只有一个大标题；标题下不加副标题、不加解释性小字；`PageHeader.subtitle` / `eyebrow` 废弃。
   * 界面不出现帮助性句子；需要解释的内容放 `title` 或文档。
   * 数字展示遵守 count-or-status：DQ 异常与 null 显示状态，不显示 0。
3. severity 色（`--sev-*`）只用于 Priority / Scanner Severity；状态色只用于 DQ / Freshness / SLA / 结果。
4. 新 token、新颜色、新字号需要新 ADR。
5. 存量按「碰到即改」迁移，不单独起大 PR；迁移清单见 design-system.md §11。

## Consequences

* 页面视觉信息密度上升，首屏可见行数增加；代价是新用户没有页内引导，由 `docs/` 和 UAT 培训承担。
* 不引入组件库，表单、下拉、对话框继续自维护（`Controls.tsx` / `Dialog.tsx`）；复杂控件（日期范围、树形选择）出现时再评估。
* `PageHeader` 接口收窄会触碰全部 9 个页面，与各自的工单一起改。
* ESLint 先以 warn 禁止内联样式，存量清零后升为 error。
