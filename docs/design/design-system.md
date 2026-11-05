# SSCC 设计系统

> 版本：1.1 · 2026-11-04 · 依据 [ADR-0011](../adr/0011-design-system.md)、[ADR-0012](../adr/0012-frontend-styling.md)、
> [ADR-0013](../adr/0013-management-information-architecture.md)（四个导航页，spec 0002 新组件）
> 唯一 token 来源：[`frontend/src/styles/tokens.css`](../../frontend/src/styles/tokens.css)
> 界面语言英文；本文件中文。

## 1. 原则

| # | 原则 | 含义 |
|---|---|---|
| P1 | 工作区优先 | 主内容区宽度 ≥ 视口 80%。侧栏、顶栏、留白都为内容让路 |
| P2 | 一屏一事 | 页面只有一个大标题，下面直接是内容。不加副标题，不加解释性小字，不加「本页用于…」 |
| P3 | 状态即语义 | severity / status / DQ 的颜色、字形只表达这一个意思，不挪作装饰 |
| P4 | 绝不显示为 0 | DQ 异常、未计算、无权限的数字一律显示状态文案，不显示 0 |
| P5 | 密度高、噪音低 | 表格优先，卡片只用于 KPI 和图表；去掉所有非信息性的装饰、图标、说明 |
| P6 | token 唯一 | 颜色、字号、间距、圆角、阴影只用 `tokens.css` 变量 |

## 2. 布局

| 区域 | 规格 |
|---|---|
| 顶栏 | 高 `--topbar-h`（68px）。内容：产品名、环境徽标（非 production）、当前用户与角色、dev persona 切换。无搜索框、无通知铃、无口号 |
| 侧栏 | 宽 `--sidebar-w`，上限 **240px**，≥ 1440px 视口时可收窄为 200px；≤ 1280px 时自动折叠为 56px 图标栏，hover / 点击展开。只放四个导航项（Overview、Findings、Applications、Reports & Audit）；不放「Platform health」之类的状态卡片（同步状态只在 Overview 页头徽标，不可点击） |
| 工作区 | `minmax(0, 1fr)`，**不设 `max-width`**；内边距 `--gap-lg`（24px）/ ≤ 1280px 时 `--gap`（16px）。1440px 视口下工作区 ≥ 1152px，1280px 下 ≥ 1024px |
| 页面头 | 面包屑（详情页）+ `h1` + 可选徽标 + 右侧操作区。`PageHeader` 的 `subtitle` / `eyebrow` 属性废弃，不再传值 |
| 栅格 | `grid-main-side`：主区 + 侧栏 `minmax(280px, 340px)`（仅详情页）；KPI 磁贴 `auto-fill, minmax(180px, 1fr)` |
| 响应 | ≤ 1024px 侧栏抽屉化；≤ 600px 只保证列表、详情可读与关键操作可点 |

## 3. 字体与文字

| 用途 | token | 规则 |
|---|---|---|
| 页面标题 | `--fs-2xl` / `--font-display` | 每页一个 |
| Application 分组标题 | `--fs-xl` / `--font-display`；≤ 680px 为 `--fs-lg` | Findings 与 Applications 使用相同层级，优先于 Owners 和摘要指标 |
| 区块标题 | `--fs-md` 600 | 卡片 / 表格段落标题；下面不再有次级标题 |
| 正文 / 表格 | `--fs-sm` | 默认 |
| 辅助文字 | `--fs-xs` `--ink-muted` | 只用于时间戳、hash、次要标识。**不用于解释说明** |
| 数字 | `.num`（`font-variant-numeric: tabular-nums`） | 所有计数、金额、百分比 |
| 等宽 | `--font-mono` | commit、路径、hash、规则 ID |

文案规则：

- 不写帮助性句子（「Use this page to…」「This shows…」）。需要解释的信息放 `title` 属性或文档。
- 标签用名词，按钮用动词，错误用「发生了什么 + 怎么办」一句话。
- 术语只用 `CONTEXT.md` 中的英文词，映射在 `frontend/src/lib/vocab.ts`。

## 4. 颜色

| 组 | token | 规则 |
|---|---|---|
| 页面 / 表面 | `--page` `--surface` `--surface-sunk` `--surface-hover` `--surface-selected` | 背景只用这五个 |
| 文字 | `--ink` `--ink-2` `--ink-muted` `--ink-faint` | 四级 |
| 线 | `--hairline` `--hairline-strong` `--grid` `--axis` | 分割、表格线、图表网格 |
| 强调 | `--accent` `--accent-strong` `--accent-soft` `--focus` | 链接、主按钮、选中、焦点环 |
| 严重度 | `--sev-{critical,high,medium,low,info}` 及 `-bg` `-ink` | **只用于 Priority / Scanner Severity**；glyph 对白 ≥ 3:1，ink 对 tint ≥ 7:1 |
| 状态 | `--good` `--warn` `--bad` 及 `-bg` `-ink`，`--muted-bg` `--muted-ink` | DQ、Freshness、SLA、通知结果 |
| 图表 | `--series-1..3`，`--seq-100..700` | 分类序列 ≤ 3 种；顺序量用 `--seq-*` |

禁止：在 TSX / CSS 中出现十六进制、`rgb()`、命名颜色；用 severity 色表示非严重度信息；新增 token 不经 ADR。

## 5. 组件

| 组件 | 文件 | 用途 | 规则 |
|---|---|---|---|
| `Layout` / `PageHeader` | `components/Layout.tsx` | 壳、侧栏、顶栏、页面头 | 页面头只传 `title` `crumbs` `badges` `actions` |
| `PriorityBadge` `PriorityCell` `StatusChip` `DqBadge` `FreshnessBadge` `SlaChip` `TypeTag` `ConclusionText` | `components/Badges.tsx` | 所有枚举值的视觉表达 | 页面不得自己拼 chip；新增枚举先加 `vocab.ts` 再加组件 |
| `ImportedCell` `DqHero` | `components/RunCells.tsx` | DQ 相关计数与隔离横幅 | 任何展示 Run 计数的地方必须用 `ImportedCell` |
| `SortHeader` `Pagination` `MultiSelect` `Menu` `Tabs` `TabPanel` `SearchInput` `Field` `ExternalLink` | `components/Controls.tsx` | 列表与表单控件 | 筛选值写 URL（`lib/url.ts`） |
| `FormDialog` `ConfirmCheck` | `components/Dialog.tsx` | 写操作表单与二次确认 | 复测、例外、Invalidated、Closed 必须用 |
| `EmptyState` `ErrorState` `InlineError` `TableSkeleton` `BlockSkeleton` `FullPageMessage` | `components/States.tsx` | 四态 | 见 §6 |
| `Toast` | `components/Toast.tsx` | 操作结果 | 成功一句话，失败用 `InlineError` 留在原位 |
| `PersonPicker` | `components/PersonPicker.tsx` | 选人 | |
| `StatTile` `BarList` `SegmentedMeter` `TrendChart` `TrendTable` `HeatMatrix` `ChartCard` | `components/charts/` | 图表 | 见 §7 |
| `SeverityIcon` `SeverityCount` | `components/Portfolio.tsx` | Critical / High / Medium 计数（Overview 矩阵、Findings 分组、Applications、Owner 工作量） | Critical 八边形、High 三角形、Medium 圆形图标，颜色 `--sev-*`；**图标始终配数字**，数字可点击钻取；0 也显示数字（这是集合计数，不是 DQ 状态）；Findings / Applications 卡片摘要在 > 680px 时图标用 `--fs-lg`、数字用 `--fs-md` |
| `ProgressMeter` | `components/Portfolio.tsx` | 30 d progress | 显示 `rate` 百分比 + `completed / total` + 细条；`rate = null`（分母 0）显示 `—`，不画空条，`title` 说明口径 |
| `ProgressDonut` | `components/Portfolio.tsx` | Overview 每 Application 的 30 d progress | 原生 SVG；中心百分比 + completed / total；`rate = null` 为中性圆环与 `—`；有文本等价信息 |
| `RunProgress` | `components/Portfolio.tsx` | Run health 四步进度 Workflow / Artifact / Import / DQ | 每步 glyph + 状态色（`done` good、`warn` warn、`failed` bad、`active` accent、`skipped` / `pending` muted）；不显示百分比；每步带 `aria-label` |
| `RunResultCell` | `components/Portfolio.tsx` | Run 的 Scanner Severity 计数 | `result_status=not_counted` 显示 `⊘ Not counted`，`pending` 显示 `Pending`，`not_applicable` 显示 `—` |
| `RunHealthTable` | `components/RunHealth.tsx` | Overview Run health 表 | 列 `Application｜Workflow｜Run｜Completed｜Progress｜Result｜Conclusion｜DQ Status`；行展开最近 30 天最多 5 条异常 Run，键盘可操作 |
| Workflow monitor | `pages/FindingsPage.tsx` | Findings 的 Application → workflow → Runs 监测 | workflow 行显示未过滤的最新默认分支 health；二级展开显示筛选后所有分支 Run；两层按钮均带 `aria-expanded` / `aria-controls` |
| Lane count circle | `pages/ApplicationsPage.tsx` | 折叠 App 卡的 To do / In progress / Done 总数 | 数字与文字同时显示；warn / accent / good 状态 token，不使用 severity 色；计数跟随看板筛选 |
| `OwnerList` / `OwnerEditor` | `components/Portfolio.tsx` / `components/OwnerEditor.tsx` | Application Owners 显示与编辑 | 显示为姓名列表（缺失显示 `Owners required` 状态徽标）；编辑器仅 Security Admin，多选最多 2 人，达到上限其余选项禁用并标注 `Max 2 owners`，必须点 Save 才提交；409 用 `InlineError` 并刷新 |
| `OwnerTags` | `components/Portfolio.tsx` | App 卡标题旁的 Owner 全名标签 | Person oid 稳定映射到 token 色槽；不得用随机色或字面颜色；管理员点击进入 `OwnerEditor` |

新增组件的条件：至少两个页面需要，或承载一条铁律（如 `ImportedCell`）。否则写在页面文件内。

## 6. 状态

每个数据区块（表格、卡片、图表、KPI）必须覆盖下面六态，缺一不可：

| 态 | 触发 | 表现 |
|---|---|---|
| loading | 请求中 | `TableSkeleton` / `BlockSkeleton`，不显示旧数据的数字 |
| empty | 请求成功且无记录 | `EmptyState`，标题一句名词短语（`No findings match`），可带一个清除筛选操作 |
| error | 请求失败 | `ErrorState` 带 Try again；401 / 403 / 404 文案固定 |
| forbidden / out of scope | 服务端 404 | 等同 Not found，不区分 |
| **dq blocked** | Run 的 `dq_status` 属于 DQ 异常 | 计数位置显示 `⊘ Not counted`（`ImportedCell`、Run health 的 Result 列 `RunResultCell`）；详情页顶部 `DqHero`；KPI 与图表剔除该 Run |
| **not available** | 字段为 `null`、指标未计算、`pending`、比率分母为 0（如 `progress_30d.rate`、`sla.rate`）、Overview `kpis = null` | 显示 `—`，`title` 说明原因；永不 `?? 0` |

`count-or-status` 规则：渲染任何数字前先判定上面两态。`?? 0` 只允许用于「集合中确实没有该键 = 0」的场景
（如热力矩阵某格、某 Priority 在 passed Run 中无记录），并且必须在 DQ 判定之后。

## 7. 图表

| 规则 | 说明 |
|---|---|
| 色 | 分类 `--series-*`，顺序 `--seq-*`，严重度分布用 `--sev-*` |
| null | 缺失点断线，不画 0；tooltip 显示 `—` |
| 可读 | 每个图表有 `aria-label` 和等价表格（`TrendTable`）或 `title` |
| 交互 | 点击跳转到带筛选的列表页（URL 真相源） |
| 文案 | 图表卡片只有标题和图；不加说明文字 |

## 8. 表格

- 服务端分页、排序；列头用 `SortHeader`；筛选用 URL 参数。
- 行高 `--row-h`（44px）；数字右对齐 `.num`；长文本 `.truncate` + `title`。
- 行点击进详情；外链用 `ExternalLink`，新窗口。
- 批量勾选只在允许批量操作的列表（Findings）出现。

## 9. 交互与可访问性

- 焦点环 `--ring`；所有可点击元素可键盘到达。
- 状态区块带 `role="status"` / `role="alert"`。
- 写操作：乐观锁冲突（409）→ `InlineError` 固定文案并自动刷新。
- 扫描器输出只按文本渲染；禁止 `dangerouslySetInnerHTML`（ESLint 强制）。

## 10. 代码规则

| 规则 | 执行方式 |
|---|---|
| 不写内联 `style={{}}` | ESLint `no-restricted-syntax`（现为 warn，存量清零后升 error） |
| 不写字面颜色 | Code review；后续加 stylelint |
| 类名 BEM：`block__element--modifier` | Code review |
| 样式文件职责：`tokens.css` 变量 · `base.css` 重置与元素 · `components.css` 复用组件 · `pages.css` 页面专属 | 新样式先问「是不是组件」 |
| 新 token、新色、新字号 | 需 ADR |

## 11. 存量迁移

按「碰到即改」执行，不单独起大 PR；每张涉及页面的工单顺手清掉该页的下列项：

| 项 | 现状 | 目标 |
|---|---|---|
| 内联样式 | 120 处（`FindingDetailPage` 24、`ReportsPage` 18、`FindingsPage` 12…） | 0；改为类 |
| `PageHeader` 的 `subtitle` / `eyebrow` | Overview 已清；其余 7 页仍在用 | 随各页工单删除，最后移除属性与 `.page-sub` |
| 侧栏「Platform health · Healthy」 | 已删除；同步健康状态只在 Overview 页头徽标（不可点击，System 页已按 ADR 0013 删除） | ✓ |
| `DqHero` 说明段落 | 三句解释 | 保留标题 + DQ 消息列表，解释移到 `title` |
| `components.css` 两段定义 | 1534 行与 2083 行起各定义一次 `.app-shell` / `.sidebar` 等（后段 "Calm Control Room" 覆盖前段） | 合并为一段 |
| 侧栏 244px、无折叠 | 已改为 240px 上限，≤ 1280px 图标栏，`.page` 无 max-width | ✓ |
| System 页、Scan Runs 页 | 已按 ADR 0013 删除（Scan Runs 并入 Findings，Run detail 移到 `/findings/runs/:id`） | ✓ |
| Overview / Findings / Applications 的副标题与内联样式 | spec 0002 改版时清除；新组件（`Portfolio.tsx`、`OwnerEditor.tsx`、`RunHealth.tsx`）零内联样式（CSS 自定义属性除外，ADR 0012） | 随 spec 0002 |
| 字面颜色 / 尺寸 | 页面文件约 100 处 | 0 |
