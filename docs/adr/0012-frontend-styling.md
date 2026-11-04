# ADR 0012 — 前端样式方案：CSS 变量 + 全局 BEM 类

* Status: Accepted (2026-11-04)
* Related: [ADR 0011](0011-design-system.md)、`frontend/src/styles/`、`frontend/eslint.config.js`

## Context

前端用的是四个全局 CSS 文件（`tokens.css` / `base.css` / `components.css` / `pages.css`）加 BEM 风格类名，
没有 CSS Modules、没有 CSS-in-JS、没有组件库。这个选择从未写下来，所以页面开发时「加个 `style={{}}`」成了默认
动作。备选方案：CSS Modules（作用域隔离）、Tailwind（原子类）、组件库（AntD / MUI）。

## Decision

* 保持 **CSS 变量 + 全局 BEM 类**，不迁移到 CSS Modules / Tailwind / 组件库。
  * 代码量小（161 个类、约 3.5k 行），全局类足够管理；
  * 高密度表格工作台对组件库的默认间距与视觉要么大改要么妥协；
  * 与 CSP 单源策略兼容，无运行时样式注入。
* 文件职责固定：`tokens.css` 只有变量；`base.css` 重置与原生元素；`components.css` 复用组件；`pages.css` 单页专属。
* 类名 `block__element--modifier`；状态用 modifier 或 `aria-*` / `data-*` 属性选择器，不用 JS 拼颜色。
* 禁止：内联 `style`（ESLint warn → error）、字面颜色、`!important`、同一组件在两处定义。
* 允许的唯一动态样式：CSS 自定义属性通过 `style={{ "--x": value }}` 传数值（如图表高度、进度百分比），
  并在 CSS 中消费。

## Consequences

* 样式复用靠纪律与 review，而不是工具隔离；`components.css` 需要在下一次触碰时合并重复段。
* 新控件自写，成本由 `Controls.tsx` 承担；遇到复杂控件再评估单点引入 headless 库（如 Radix）并写 ADR。
* 后续可加 stylelint 禁字面颜色；现阶段先靠 ESLint 与 review。
