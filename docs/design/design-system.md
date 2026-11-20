# SSCC 设计系统

> 版本：1.3 · 2026-11-20 · 依据 [ADR-0011](../adr/0011-design-system.md)、[ADR-0012](../adr/0012-frontend-styling.md)、
> [ADR-0022](../adr/0022-v2-page-boundaries-and-access.md)（四个业务页、角色专属导航与 Overview / Findings 边界）、
> [ADR-0024](../adr/0024-v2-ui-redesign-zh-default-and-owner-first.md) D10 / D14 / D15（指标带、页面筛选、侧栏与标题颜色；Proposed，先行写入，
> 原型 [prototype/index.html](prototype/index.html) 已采用）；第五轮评审（2026-11-20，D6 / D7 / D10 / D14，Proposed）：Findings 单张筛选卡、
> 集中问题卡片宽度、Applications 应用多选与 lane 折叠、Reports & Audit 8 : 4 网格与报告图形；第六轮评审（同日，D7 / D10 / D14，Proposed）：
> 应用多选草稿 +「应用」、整改看板按 Application 分节、删除快照库与覆盖周期条带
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
| 侧栏 | 宽 `--sidebar-w`，上限 **240px**，≥ 1440px 视口时可收窄为 200px；≤ 1280px 时自动折叠为 56px 图标栏，hover / 点击展开。最多四个导航项（Overview、Findings、Applications、Reports & Audit），按当前角色隐藏无权限项；不放 Run health、Pipeline 状态或「Platform health」卡片。颜色：品牌标记底与「SSCC」用 `--brand`，导航文字 `--side-ink`、图标 `--side-ink-2`，悬停底 `--side-fill`，当前项 `--brand-soft` 底 + `--brand` 文字与图标，上下文区块底 `--side-fill`，分隔线 `--side-line`（ADR 0024 D15）。底部为当前登录人（头像、姓名、邮箱）与「退出登录」（ADR 0026 / Spec 0012，Proposed） |
| 工作区 | `minmax(0, 1fr)`，**不设 `max-width`**；内边距 `--gap-lg`（24px）/ ≤ 1280px 时 `--gap`（16px）。1440px 视口下工作区 ≥ 1152px，1280px 下 ≥ 1024px |
| 页面头 | 面包屑（详情页）+ `h1` + 可选徽标 + 右侧操作区。`PageHeader` 的 `subtitle` / `eyebrow` 属性废弃，不再传值。有两个视图的页面（Findings「问题列表 / 扫描运行」、Reports & Audit「报告 / 审计」）在右侧用同一个分段切换控件 |
| 页面筛选 | Overview、Findings（问题列表）、Applications、Reports & Audit（报告）页面头下方一条：时间、Application、负责人、严重程度、Finding State，5 等分栅格。每页独立保存，不跨页同步；钻取只把来源页条件写入目标页作为初始值。Scan Runs 与 Audit 视图不显示（ADR 0024 D14）。第五轮评审（Proposed）：Findings 只有一张筛选卡，6 等分栅格——第一行五个字段 + SLA 状态；第二行搜索（跨 2 列）+ 快捷视图 + 清除筛选 + 更多筛选 + 批量调整 SLA，与第一行之间一条 `--hairline`；「更多筛选」展开第三行。Applications 的 Application 字段为多选（见 §5） |
| 列表标题行 | Findings 摘要与分组之间不再放卡片：区块标题「问题列表」+ 计数（`--ink-muted`），右侧排序、全部展开 / 收起、导出；勾选后批量栏紧接其下（ADR 0024 D6 第五轮，Proposed） |
| 指标带 | Overview 与 Applications 共用一条：Critical、High、Medium 三格在前，`--sev-*-bg` 底 + 3px 严重度色顶边 + `--sev-*-ink` 数值；其后为 Low、To do 与其余指标，白底、正文色、数值 `--fs-kpi-sm`；Applications 统计页面筛选所应用的全部 Application 的合计（ADR 0024 D10 第六轮，Proposed，取代「只统计整改看板选中的 Application」），标签「整改概览」后按范围加「 · {Application}」或「 · 已选 n 个应用」；Reports & Audit 不显示指标带（ADR 0024 D10） |
| 栅格 | `grid-main-side`：主区 + 侧栏 `minmax(280px, 340px)`（仅详情页）；KPI 磁贴 `auto-fill, minmax(180px, 1fr)`。Reports & Audit 两个视图用同一个 12 列栅格，每行固定 8 : 4（`span 8` + `span 4`），间距 `--gap`，`align-items: stretch`，卡片内部纵向 flex，使同一行卡片等高、所有卡片左右边缘对齐（ADR 0024 D10 第五轮，Proposed） |
| 响应 | ≤ 1024px 侧栏抽屉化；≤ 600px 只保证列表、详情可读与关键操作可点 |

## 3. 字体与文字

| 用途 | token | 规则 |
|---|---|---|
| 页面标题 | `--fs-2xl` / `--font-display`，颜色 `--brand` | 每页一个 |
| Application 分组标题 | `--fs-xl` / `--font-display`；≤ 680px 为 `--fs-lg` | Findings 与 Applications 使用相同层级，优先于 Owners 和摘要指标 |
| 区块标题 | `--fs-md` 600，颜色 `--brand`，标题前 3px × 0.9em 的 `--brand` 竖线 | 卡片 / 表格段落标题；下面不再有次级标题。对话框标题、Application 分组标题与 lane 标题用 `--ink`，不与链接混淆 |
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
| 品牌（侧栏与标题） | `--brand #2361ad` `--brand-strong #163e73` `--brand-soft #eaf1fb` `--side-ink #1a1f2b` `--side-ink-2 #4a5568` `--side-line #e4e8ee` `--side-fill #f6f8fb` | 取自 DESIGN (2)（CSOP 内部设计系统）；**只用于侧栏与页面 / 区块标题**，链接与按钮仍用 `--accent*`。`--brand` 白底 6.20:1，`--side-ink-2` 7.53:1（ADR 0024 D15） |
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
| `FormDialog` `ConfirmCheck` | `components/Dialog.tsx` | 写操作表单与二次确认 | Priority、批量更新、Replay、安全门禁审批和配置变更按风险使用；不得提供手工 Done 表单 |
| `EmptyState` `ErrorState` `InlineError` `TableSkeleton` `BlockSkeleton` `FullPageMessage` | `components/States.tsx` | 四态 | 见 §6 |
| `Toast` | `components/Toast.tsx` | 操作结果 | 成功一句话，失败用 `InlineError` 留在原位 |
| `PersonPicker` | `components/PersonPicker.tsx` | 选人 | |
| `StatTile` `BarList` `SegmentedMeter` `TrendChart` `TrendTable` `HeatMatrix` `ChartCard` | `components/charts/` | 图表 | 见 §7 |
| `SeverityIcon` `SeverityCount` | `components/Portfolio.tsx` | Critical / High / Medium 计数（Overview、Findings、Applications） | Critical 八边形、High 三角形、Medium 圆形图标，颜色 `--sev-*`；**图标始终配数字**，数字可点击钻取；0 也显示数字（这是集合计数，不是 DQ 状态） |
| `ProgressMeter` | `components/Portfolio.tsx` | 30 d progress | 显示 `rate` 百分比 + `completed / total` + 细条；`rate = null`（分母 0）显示 `—`，不画空条，`title` 说明口径 |
| `ProgressDonut` | `components/Portfolio.tsx` | 旧 Overview 30 d progress 组件 | v2 页面不新增使用；整改率按 Spec 0010 以分子 / 分母和 `—` 规则展示 |
| `RunProgress` | `components/Portfolio.tsx` | Findings 的 Run 处理阶段 | 接收报告 / 格式解析 / 规则处理 / 结果写入；每步 glyph + 状态色，不显示百分比，每步带 `aria-label` |
| `RunResultCell` | `components/Portfolio.tsx` | Run 的 Scanner Severity 计数 | `result_status=not_counted` 显示 `⊘ Not counted`，`pending` 显示 `Pending`，`not_applicable` 显示 `—` |
| `RunHealthTable` | `components/RunHealth.tsx` | 旧 Overview Run health 表 | v2 Overview 禁止渲染；兼容代码删除前不得在新页面复用为首页模块 |
| Workflow monitor | `pages/FindingsPage.tsx` | Findings 内的 Application → workflow → Runs 模块 | 与 Finding 列表共存；总览显示 CI / CD / UAT 最近 Run，展开显示筛选后的历史；按钮带 `aria-expanded` / `aria-controls` |
| Lane count circle | `pages/ApplicationsPage.tsx` | 折叠 App 卡的 To do / Done 总数 | 数字与文字同时显示；warn / good 状态 token，不使用 severity 色；计数跟随看板筛选 |
| `OwnerList` / `OwnerEditor` | `components/Portfolio.tsx` / `components/OwnerEditor.tsx` | Application Owners 显示与编辑 | 显示为姓名列表（缺失显示 `Owners required` 状态徽标）；编辑器仅 Dashboard Admin，多选最多 2 人，必须点 Save；409 用 `InlineError` 并刷新 |
| `OwnerTags` | `components/Portfolio.tsx` | App 卡标题旁的 Owner 全名标签 | Person oid 稳定映射到 token 色槽；不得用随机色或字面颜色；管理员点击进入 `OwnerEditor` |
| Application 多选 | `pages/ApplicationsPage.tsx`（基于 `MultiSelect`） | Applications 页面筛选的应用字段（ADR 0024 D14 第五、六轮，Proposed） | 与其他筛选字段同高同样式；按钮文案「全部应用」/ 1–2 个名称 /「已选 n 个应用」，单行截断；弹层宽 ≥ 字段宽且 ≥ 320px：搜索；三态「全选 / 取消全选」行（部分勾选时 `indeterminate`，`--hairline` 下边线，右侧「已选 n / 总数」）；按已接入 / 未接入分组的勾选项（右侧待整改数或「未接入」标签，选中项 `--surface-selected` 底）；底部 `--hairline` 上边线，左侧状态提示「至少选择一个应用」，右侧「取消」与主按钮「应用（n）」（无勾选时禁用）。勾选只改草稿，「应用」才生效；「取消」、Esc 或点击外部丢弃草稿；60 秒刷新不关闭弹层。打开时焦点进入搜索框，关闭后回到按钮。第六轮评审删除「已接入」快捷选择与「最后一个勾选项禁用」。其余页面的应用字段仍为单选 `select` |
| 看板分节（Board section） | `RemediationBoard` | Applications 看板的每个所应用 Application（ADR 0024 D7 第六轮，Proposed） | 卡片内分节纵向排列，间距 12px；收起的分节 `--surface` 底 + `--hairline` 边框，展开的分节 `--surface-sunk` 底，内部 AI 行与 lane 为 `--surface` 底 + `--hairline` 边框；节头最小高 56px：折叠开关（`aria-expanded` / `aria-controls`）、Application 名（与分组标题同一层级，`--ink`）、`OwnerTags`、`--fs-sm` `--ink-muted` 计数（数字加粗、逾期用逾期色）、右对齐的本节「下载整改包」；未接入分节只有节头，计数位置为说明文字。Application Detail 用同一组件的单个分节，不渲染折叠开关 |
| Lane fold | `RemediationBoard` | 看板 lane 默认折叠（ADR 0024 D7 第五、六轮，Proposed） | 每个分节的每个 lane 默认只渲染第一张卡，各自展开；lane 头右侧幽灵小按钮「展开 N 个 / 收起」带 `aria-expanded` / `aria-controls`；折叠时 lane 底部一行虚线 `--hairline-strong` 边框、`--accent-strong` 文字的「展开其余 N 个」，悬停变实线；lane 只有一张卡时不显示控件 |
| 集中问题卡片 | `pages/FindingsPage.tsx` | Findings 摘要的集中问题 | 宽 212px（第五轮评审，原 252px）；四行：严重度图形 + 名称、Rule / CVE（`--font-mono` `--fs-xs` `--ink-faint`）、计数（逾期用逾期色）、涉及的 Application（`--fs-2xs`，单行截断）；修复方式与全部 Application 只在悬停 / 键盘聚焦的提示中；选中时 `aria-pressed="true"` 并描边 |

新增组件的条件：至少两个页面需要，或承载一条铁律（如 `ImportedCell`）。否则写在页面文件内。

## 6. 状态

每个数据区块（表格、卡片、图表、KPI）必须覆盖下面六态，缺一不可：

| 态 | 触发 | 表现 |
|---|---|---|
| loading | 请求中 | `TableSkeleton` / `BlockSkeleton`，不显示旧数据的数字 |
| empty | 请求成功且无记录 | `EmptyState`，标题一句名词短语（`No findings match`），可带一个清除筛选操作 |
| error | 请求失败 | `ErrorState` 带 Try again；401 / 403 / 404 文案固定 |
| forbidden / out of scope | 服务端 404 | 等同 Not found，不区分 |
| **dq blocked** | Run 的 `dq_status` 属于 DQ 异常 | 计数位置显示 `⊘ Not counted`（`ImportedCell`、Findings Scan Runs 的 `RunResultCell`）；详情页顶部 `DqHero`；KPI 与图表剔除该 Run |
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

Reports & Audit 使用的图形（ADR 0024 D10 第五轮，Proposed；第六轮删除已保存快照后不再使用覆盖周期条带；均为页面内 SVG，颜色只用 token）：

| 图形 | 用途 | 规则 |
|---|---|---|
| 堆叠构成条 | 周期对比「待整改构成」：本期、上期各一条 | 段按严重度用 `--sev-*`，上期同色相不透明度约 0.4；段间 2px `--surface` 描边作间隔；底轨 `--surface-sunk`；条内不写数字，数字在下方四格严重度统计中；悬停显示该段数值 |
| 哑铃图 | 周期对比「数量变化」：待整改、已逾期、本期新增、本期完成 | 四行共用一个刻度；上期为空心点（`--surface` 填充、`--seq-300` 描边），本期为实心 `--accent` 点，连线 `--seq-100`；每行两侧给出上期数、本期数与变化，变化按是否变坏用 `--good` / `--bad` 系；以表格语义输出 |
| 进度条（meter） | 整改效率的整改率 | 底轨 `--seq-100`、填充 `--accent`；上期位置用 2px `--ink-2` 刻度线；分母为 0 时不画条，显示 `—` |
| 每日柱状图 | 审计活动：每日事件数 | 柱 `--seq-300`，今天 `--accent`，悬停 `--accent-strong`；柱顶 4px 圆角、底部直角；每柱整列为悬停目标，提示列出当日各类型数量；下方「查看数据表」 |
| 单色横向条 | 审计活动：按事件类型分布 | 单一色相 `--accent`，底轨 `--surface-sunk`，按数量降序；不按类型换色 |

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
| 侧栏「Platform health · Healthy」 | 已删除；System 页已删除，Overview 只显示 Spec 0010 的运行异常提示 | ✓ |
| `DqHero` 说明段落 | 三句解释 | 保留标题 + DQ 消息列表，解释移到 `title` |
| `components.css` 两段定义 | 1534 行与 2083 行起各定义一次 `.app-shell` / `.sidebar` 等（后段 "Calm Control Room" 覆盖前段） | 合并为一段 |
| 侧栏 244px、无折叠 | 已改为 240px 上限，≤ 1280px 图标栏，`.page` 无 max-width | ✓ |
| System 页、独立 Scan Runs 页 | 已删除；Scan Runs 作为 Findings 模块，Run detail 使用 `/findings/runs/:id` | ✓ |
| Overview Run health / Pipeline 状态 | 存量 `RunHealth.tsx` 与 Overview 消费方 | 按 spec 0010 删除 Overview 消费方；Findings / Applications 使用各自明确的 Run 摘要 |
| Overview / Findings / Applications 的副标题与内联样式 | 存量清理 | 随 spec 0010 页面工单清除 |
| 字面颜色 / 尺寸 | 页面文件约 100 处 | 0 |
