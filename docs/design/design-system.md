# SSCC 设计系统

> 版本：1.8 · 2026-11-25（第四轮）· [ADR-0035](../adr/0035-drop-work-fields-and-audit-view-importance-sort-package-per-application.md)（删除工作字段与「处理中」标签、问题详情只读「整改状态」卡；应用负责人没有管理后台，角色表与个人功能区锁定两项管理功能；「负责人与重要程度」对话框与总览应用列表默认按重要程度排序；「报告与审计」改为「报告」，删除审计视图与审计图形；整改包按应用下载、删除卡片勾选）——已决定、未实施，原型第十一轮已同步；与 1.7 冲突处以 ADR-0035 为准
> · 1.7 · 2026-11-25（第三轮）· [ADR-0034](../adr/0034-admin-owner-split-priority-by-application-and-simpler-upload.md)（Priority 按「应用 × 严重级别」设置与中性 P 标签、删除选择条、管理后台三个页签与「应用」表、应用行「⋯」菜单、上传对话框简化）——已决定、未实施，原型第十轮已同步；与 1.6 冲突处以 ADR-0034 为准
> · 1.6 · 2026-11-24（第二轮）· [ADR-0033](../adr/0033-board-in-findings-and-per-person-permissions.md)（整改看板并入安全问题列表的「待整改 | 已完成」两列、安全问题应用多选、总览删除看板、按人调整功能）——已决定、未实施，原型已同步；与 1.5 冲突处以 ADR-0033 为准
> · 1.5 · 2026-11-24 · [ADR-0030](../adr/0030-overview-hosts-remediation-board.md)（总览承载整改看板、删除 Applications 页）、
> [ADR-0031](../adr/0031-three-roles-configurable-permissions-and-scope.md)（三个角色、管理后台、去掉查看身份）、
> [ADR-0032](../adr/0032-manual-scan-upload-and-pdf-parsing.md)（上传扫描结果）——已决定、未实施（Spec 0014–0016 待批准），原型已同步；下文标 *（待实施）* 的条目以这三份 ADR 为准
> · 1.4 · 2026-11-20 · 第七轮评审见 [ADR-0028](../adr/0028-sidebar-csop-brand-and-kpi-band-split.md)（侧栏 CSOP 标志与字号、指标带对半分栏、页头视图切换加大、趋势浮窗）· 依据 [ADR-0011](../adr/0011-design-system.md)、[ADR-0012](../adr/0012-frontend-styling.md)、
> [ADR-0022](../adr/0022-v2-page-boundaries-and-access.md)（四个业务页、角色专属导航与 Overview / Findings 边界）、
> [ADR-0024](../adr/0024-v2-ui-redesign-zh-default-and-owner-first.md) D10 / D14 / D15（指标带、页面筛选、侧栏与标题颜色；Accepted，
> 原型 [prototype/index.html](prototype/index.html) 已采用）；第五轮评审（2026-11-20，D6 / D7 / D10 / D14）：Findings 单张筛选卡、
> 集中问题卡片宽度、Applications 应用多选与 lane 折叠、Reports & Audit 8 : 4 网格与报告图形；第六轮评审（同日，D7 / D10 / D14）：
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
| 侧栏 | 宽 `--sidebar-w`，上限 **240px**，≥ 1440px 视口时可收窄为 200px；≤ 1280px 时自动折叠为 56px 图标栏，hover / 点击展开。最多三个导航项（总览、安全问题、报告；ADR 0030 删除 Applications、ADR 0035 删除审计 *（待实施）*），只显示 `/api/me` 返回的可见页面（由功能权限推导，ADR 0031 D3）；导航下方为「管理后台」入口（原「权限门户」，对持有 `manage_access`、`maintain_application` 或 `maintain_owners` 的人显示，即平台管理员与管理员；只持有后两者的人只看到「应用」页签，ADR 0034 D8；应用负责人不能持有这两项，看不到入口，ADR 0035 D2）；不再有「查看身份」切换（ADR 0031 D6）；不放 Run health、Pipeline 状态或「Platform health」卡片。当前 `--sidebar-w` 240px。品牌（ADR 0028）：顶部 CSOP 双语标志（`assets/csop-logo.png`，显示宽 ≤ 188px），其下「安全扫描工作台」`--side-ink` 700、`--fs-xl`（英文 `--fs-lg`），与标志、导航图标左对齐，下接 `--side-line` 分隔线；不显示「SSCC」；折叠时只显示圆形标志（`assets/csop-mark.png`，40px）。字号：导航 `--fs-lg`、图标 20px、高 44px；语言分段按钮高 34px、`--fs-md`；管理后台入口 `--fs-md`、高 42px；登录人头像 36px、姓名 `--fs-lg`、邮箱 `--fs-xs`。颜色：导航文字 `--side-ink`、图标 `--side-ink-2`，悬停底 `--side-fill`，当前项 `--brand-soft` 底 + `--brand` 文字与图标，上下文区块底 `--side-fill`，分隔线 `--side-line`（ADR 0024 D15）。底部为当前登录人（头像、姓名、邮箱）与「退出登录」（ADR 0026 / Spec 0012） |
| 工作区 | `minmax(0, 1fr)`，**不设 `max-width`**；内边距 `--gap-lg`（24px）/ ≤ 1280px 时 `--gap`（16px）。1440px 视口下工作区 ≥ 1152px，1280px 下 ≥ 1024px |
| 页面头 | 面包屑（详情页）+ `h1` + 可选徽标 + 右侧操作区。`PageHeader` 的 `subtitle` / `eyebrow` 属性废弃，不再传值。有两个视图的页面（Findings「问题列表 / 扫描运行」）在右侧用分段切换控件；报告页只有一个视图（ADR 0035 D4 删除「报告 / 审计」切换） |
| 页面筛选 | 总览、安全问题（问题列表）、报告页面头下方一条：时间、Application、负责人、严重程度、Finding State，5 等分栅格。每页独立保存，不跨页同步；钻取只把来源页条件写入目标页作为初始值。Scan Runs 视图不显示（ADR 0024 D14）。第五轮评审：Findings 只有一张筛选卡，6 等分栅格——第一行五个字段 + SLA 状态；第二行搜索（跨 2 列）+ 快捷视图 + 清除筛选 + 更多筛选 + 批量调整 Priority（双箭头图标，持有 `set_priority` 时显示，ADR 0034 D3）+ 批量调整 SLA，与第一行之间一条 `--hairline`；「更多筛选」展开第三行。总览与安全问题的 Application 字段为多选（ADR 0030 D4、ADR 0033；沿用原 Applications 的多选，见 §5），所应用的范围作用于本页整页；从总览钻取到安全问题时带入所应用的全部 Application。安全问题的 Finding State 默认「待整改和已完成」（ADR 0033） |
| 列表标题行 | Findings 摘要与分组之间不再放卡片：区块标题「问题列表」+ 计数（`--ink-muted`），右侧排序、全部展开 / 收起、导出（ADR 0024 D6 第五轮）；勾选后不出现批量栏（ADR 0034 D4） |
| 总览顺序 | *（待实施，ADR 0033 取代 ADR 0030 D2）* 页头 → 页面筛选 → 指标带 → 「应用风险趋势 · 应用列表」两栏 → 「AI 风险总结 · 热点问题 · 运行异常」三栏；总览不再有整改看板。应用列表增加「整改率」「人均整改耗时」两列；排序默认「重要程度」（关键 → 高 → 中，同级按风险分，未接入置底），应用名 `title` 显示重要程度，不新增列（ADR 0035 D3）；严重度、待整改、已逾期数字是按钮，点击跳到安全问题并按「该应用 + 该严重度 / 已逾期 + 待整改」筛选、展开该应用分组；应用名点击只按该应用筛选；总览不显示 CI / CD / UAT 状态 |
| 安全问题列表 | *（待实施，ADR 0033 / 0034）* 筛选卡 → 集中问题与隐患 → 列表标题行（结果计数、分组排序、卡片排序、全部展开 / 收起、导出）→ 应用分组。分组头不变（应用名、`OwnerTags` 与持有 `maintain_owners` 的人的铅笔、「SLA 已调整」、异常标签、严重度数量、待整改 / 已完成计数环），右侧加「下载整改包（n）」（n = 该应用全部待整改数，不需勾选、不受筛选影响，`btn--sm` 主按钮；没有待整改时不渲染，ADR 0035 D5）；组内为单行 AI 一句话（默认收起）与「待整改 | 已完成」两列（见 §5 双列分组）。所应用 ≤ 3 个时全部展开，否则只展开第一个；未接入的应用置底、没有两列，有上传权限时组头有「上传扫描结果」 |
| 指标带 | 只在总览：Critical、High、Medium 三格在前，合计占一半，右边缘与 Overview 两栏网格左栏右边缘对齐（每格 `(100% − var(--gap) − 6px) / 6`，`.ov-grid` 间距同为 `--gap`；ADR 0028），`--sev-*-bg` 底 + 3px 严重度色顶边 + `--sev-*-ink` 数值，悬停保留底色只叠 `--hover-veil`；各格用 subgrid 共用标签 / 数值 / 环比三行，次格标签与环比可换行、不截断；其后为 Low、To do 与其余指标，白底、正文色、数值 `--fs-kpi-sm`；共 9 格，不加「即将到期」（ADR 0030 D5），统计页面筛选所应用的全部 Application 的合计。原 Applications 的 10 格指标带随页面删除 *（待实施）*。Reports & Audit 不显示指标带（ADR 0024 D10） |
| 页头视图切换 | `Seg size="lg"`（`.seg--lg`）：内边距 4px、按钮高 34px、左右 18px、`--fs-md`；用于安全问题「问题列表 / 扫描运行」（ADR 0028；报告页的「报告 / 审计」切换由 ADR 0035 删除）。其余分段控件保持默认尺寸 |
| 栅格 | `grid-main-side`：主区 + 侧栏 `minmax(280px, 340px)`（仅详情页）；KPI 磁贴 `auto-fill, minmax(180px, 1fr)`。报告页用 12 列栅格，每行固定 8 : 4（`span 8` + `span 4`），间距 `--gap`，`align-items: stretch`，卡片内部纵向 flex，使同一行卡片等高、所有卡片左右边缘对齐（ADR 0024 D10 第五轮） |
| 响应 | ≤ 1024px 侧栏抽屉化；≤ 600px 只保证列表、详情可读与关键操作可点 |

## 3. 字体与文字

| 用途 | token | 规则 |
|---|---|---|
| 页面标题 | `--fs-2xl` / `--font-display`，颜色 `--brand` | 每页一个 |
| Application 分组标题 | `--fs-xl` / `--font-display`；≤ 680px 为 `--fs-lg` | 安全问题分组与 Application Detail 使用相同层级，优先于 Owners 和摘要指标 |
| 区块标题 | `--fs-md` 600，颜色 `--brand`，标题前 3px × 0.9em 的 `--brand` 竖线 | 卡片 / 表格段落标题；下面不再有次级标题。对话框标题、Application 分组标题与 lane 标题用 `--ink`，不与链接混淆 |
| 正文 / 表格 | `--fs-sm` | 默认 |
| 辅助文字 | `--fs-xs` `--ink-muted` | 只用于时间戳、hash、次要标识。**不用于解释说明** |
| 数字 | `.num`（`font-variant-numeric: tabular-nums`） | 所有计数、金额、百分比 |
| 等宽 | `--font-mono` | commit、路径、hash、规则 ID |

文案规则：

- 不写帮助性句子（「Use this page to…」「This shows…」）。需要解释的信息放 `title` 属性或文档。
- 标签用名词，按钮用动词，错误用「发生了什么 + 怎么办」一句话。
- 术语只用 `CONTEXT.md` 中的词；界面文案在 `frontend/src/i18n/zh-CN.ts` / `en.ts`（两份字典键相同，缺键编译失败），服务端叙述在 `backend/sscc/analytics/narrative.py`。

## 4. 颜色

| 组 | token | 规则 |
|---|---|---|
| 页面 / 表面 | `--page` `--surface` `--surface-sunk` `--surface-hover` `--surface-selected` | 背景只用这五个 |
| 文字 | `--ink` `--ink-2` `--ink-muted` `--ink-faint` | 四级 |
| 线 | `--hairline` `--hairline-strong` `--grid` `--axis` | 分割、表格线、图表网格 |
| 强调 | `--accent` `--accent-strong` `--accent-soft` `--focus` | 链接、主按钮、选中、焦点环 |
| 品牌（侧栏与标题） | `--brand #2361ad` `--brand-strong #163e73` `--brand-soft #eaf1fb` `--side-ink #1a1f2b` `--side-ink-2 #4a5568` `--side-line #e4e8ee` `--side-fill #f6f8fb` | 取自 DESIGN (2)（CSOP 内部设计系统）；**只用于侧栏与页面 / 区块标题**，链接与按钮仍用 `--accent*`。`--brand` 白底 6.20:1，`--side-ink-2` 7.53:1（ADR 0024 D15） |
| 严重度 | `--sev-{critical,high,medium,low,info}` 及 `-bg` `-ink` | **只用于严重度（Scanner Severity）**；Priority（P0–P3）用中性 `tag`，不用严重度色（ADR 0034 D3）；glyph 对白 ≥ 3:1，ink 对 tint ≥ 7:1 |
| 状态 | `--good` `--warn` `--bad` 及 `-bg` `-ink`，`--muted-bg` `--muted-ink` | DQ、Freshness、SLA、通知结果 |
| 图表 | `--series-1..3`，`--seq-100..700` | 分类序列 ≤ 3 种；顺序量用 `--seq-*` |

禁止：在 TSX / CSS 中出现十六进制、`rgb()`、命名颜色；用 severity 色表示非严重度信息；新增 token 不经 ADR。

v2 实施时随原型（ADR 0024）移植、此前未登记的 token：

| token | 值 | 用途 |
|---|---|---|
| `--on-accent` | `#ffffff` | 主按钮、选中分段、品牌标识上的文字与图标 |
| `--scrim` / `--scrim-soft` | 深色 36% / 30% | 对话框与移动端抽屉遮罩 |
| `--toast-ok` | 浅绿 | 深色 Toast 上的成功图标 |
| `--shadow-lift` | `0 4px 14px` 6% | 悬停抬起的卡片（问题卡、集中问题卡） |
| `--fs-chart` | 11px | 图表坐标轴与标签轨 |
| `--fs-ring` | 18px | 分组头计数圆内数字 |
| `--fs-h1-sm` | 24px | ≤ 719px 的页面标题 |
| `--fs-kpi-xs` | 19px | ≤ 1440px 时指标带次要格的数值 |
| `--radius-3xs` `--radius-2xs` `--radius-xs` `--radius-sm` `--radius-md` `--radius` `--radius-lg` | 2 / 6 / 8 / 10 / 12 / 14 / 18px | 圆角阶梯：条形与标记 / 标签与分段按钮 / 输入与小按钮 / 卡内块 / 图标标识 / 卡片 / 弹层 |
| `--radius-pill` `--radius-round` | 999px / 50% | 胶囊芯片、圆形头像与圆点 |

## 5. 组件

| 组件 | 文件 | 用途 | 规则 |
|---|---|---|---|
| `Shell` `LangSeg` | `components/Shell.tsx` | 壳、侧栏（折叠为图标栏）、≤ 1024px 顶栏与抽屉、语言切换、管理后台入口、登录用户 | 导航项只来自 `/api/me` 的 `pages`；「查看身份」切换删除 *（待实施，ADR 0031 D6）*；原型中的「演示账号」切换只用于原型评审，不进入产品 |
| `PageHead` `Fact` `Seg` `DataUpdated` | `components/ui.tsx` | 页面头（标题、面包屑、右侧操作）、事实列表、分段按钮、「数据更新 … HKT」 | 页面头不传副标题；刷新失败时 `DataUpdated` 显示「更新失败 · 显示 t 的数据」 |
| `Glyph` `SevBadge` `StateTag` `SlaTag` `CveLink` `RuleCell` | `components/ui.tsx` | 严重度图形、状态、SLA、CVE 外链（只认 `CVE-yyyy-n`）、Rule 短名（`ProcTag`「处理中」随工作字段删除，ADR 0035 D1 *（待实施）*） | 页面不得自己拼 chip；文案只来自 i18n 字典 |
| `Spill` `Ring` `CountOrDash` `KpiBand` | `components/ui.tsx` / `components/KpiBand.tsx` | 严重度计数胶囊、待整改 / 已完成计数圆、指标带 | 承载 count-or-status：未知为 `—`，真实 0 显示 `0` |
| `OwnerChips` `Avatar` | `components/ui.tsx` | Owner 芯片（最多 2 枚，头像色按人员固定） | 编辑入口只对持有 `maintain_owners` 的人（平台管理员、管理员；不能授予应用负责人，ADR 0035 D2）在其数据范围内渲染 |
| `PageFilters` `AppMultiSelect` | `components/PageFilters.tsx` | 业务页面的页面筛选；总览与安全问题的应用多选（ADR 0030 D4、ADR 0033） | 筛选值写本页 URL（`lib/filters.ts`），各页独立 |
| `Segments` `Cites` `SentenceView` | `components/Narrative.tsx` | 服务端叙述句（数字、Application、Finding、Run、钻取查询）与引用 | 只渲染类型化片段，从不插入 HTML |
| `Modal` `ToastProvider` `TipLayer` / `useToast` | `components/Overlays.tsx` / `components/toast.ts` | 对话框、操作结果、`data-tip` 提示 | 提示只按纯文本渲染；不得提供手工 Done 表单 |
| `PasswordField`（Spec 0013） | `components/PasswordField.tsx` | 登录卡片、修改密码对话框、权限门户的密码输入：显示 / 隐藏；门户中另有「重新生成」 | 与 `input` 同高同样式；显示 / 隐藏为图标按钮并带 `aria-pressed`；规则错误显示在字段下方 `field__error`；`autoComplete` 按场景为 `current-password` / `new-password` |
| `SecretReveal`（Spec 0013） | `components/SecretReveal.tsx` | 门户添加用户、设置 / 重置密码后的一次性显示（承载铁律 11：明文只显示一次） | `--surface-sunk` 底、`--hairline` 边框、`--radius-md`；标签「只显示这一次」；账号与密码用 `--font-mono`；「复制账号和密码」按钮成功后变「已复制」；关闭即从前端状态清除明文，不写入 URL、存储或 toast |
| `RunStatusTag` `Stages` `RunsCard` | `pages/findings/RunsCard.tsx` | Run 结果标签、四阶段条、Scan Runs 总览 | 未计入的 Run 显示「⊘ 不计数」，不显示条数；「长时间未运行」只用于最近一次 Run。*（待实施，ADR 0034 D8）* 卡片头右侧「新增应用」（持有 `maintain_application` 时；总览应用列表不再提供），应用行末尾为行菜单「⋯」 |
| `GroupCard` `PendingGroup` `SlaAdjustedTag` | `pages/findings/Groups.tsx` | Findings 按 Application 分组、未接入分组、只读「SLA 已调整」 | 不提供整改包（ADR 0023 / 0030） |
| `RiskLineChart` `RiskTable` `LineSwatch` | `pages/overview/RiskTrend.tsx` | 应用风险趋势与等价数据表 | 色槽按 `series_slot`，筛选时不变 |
| Application 多选 | `components/PageFilters.tsx`（`AppMultiSelect`） | 总览与安全问题页面筛选的应用字段（ADR 0030 D4、ADR 0033；原为 Applications，ADR 0024 D14 第五、六轮） | 与其他筛选字段同高同样式；按钮文案「全部应用」/ 1–2 个名称 /「已选 n 个应用」，单行截断；弹层宽 ≥ 字段宽且 ≥ 320px：搜索；三态「全选 / 取消全选」行（部分勾选时 `indeterminate`，`--hairline` 下边线，右侧「已选 n / 总数」）；按已接入 / 未接入分组的勾选项（右侧待整改数或「未接入」标签，选中项 `--surface-selected` 底）；底部 `--hairline` 上边线，左侧状态提示「至少选择一个应用」，右侧「取消」与主按钮「应用（n）」（无勾选时禁用）。勾选只改草稿，「应用」才生效；「取消」、Esc 或点击外部丢弃草稿；60 秒刷新不关闭弹层。打开时焦点进入搜索框，关闭后回到按钮。第六轮评审删除「已接入」快捷选择与「最后一个勾选项禁用」。报告与审计的应用字段仍为单选 `select` |
| 看板分节（Board section，retired） | `pages/applications/Board.tsx`（`BoardCardView`） | 原 Applications / 总览整改看板的分节（ADR 0024 D7、ADR 0030 D3）；ADR 0033 起由下方「双列分组」取代，以下样式仅作历史记录 | 卡片内分节纵向排列，间距 12px；收起的分节 `--surface` 底 + `--hairline` 边框，展开的分节 `--surface-sunk` 底，内部 AI 行与 lane 为 `--surface` 底 + `--hairline` 边框；节头最小高 56px：折叠开关（`aria-expanded` / `aria-controls`）、Application 名（与分组标题同一层级，`--ink`）、`OwnerTags`、`--fs-sm` `--ink-muted` 计数（数字加粗、逾期用逾期色）、右对齐的本节「下载整改包」；未接入分节只有节头，计数位置为说明文字。Application Detail 用同一组件的单个分节，不渲染折叠开关 |
| 双列分组（Two-column group） *（待实施，ADR 0033）* | 安全问题列表、Application Detail | 每个应用分组的「待整改 \| 已完成」两列 | 两列等宽并排，`--gap` 间距，各列 `--surface` 底 + `--hairline` 边框，列头为列名与计数（待整改用 `--accent` 计数底，已完成用 `--good` 计数底）；问题状态筛选为「待整改」或「已完成」、或快捷视图「已逾期 / 即将到期」（只待整改）与「最近完成」（只已完成）时只渲染一列并铺满宽度。待整改列按卡片排序（默认紧急程度：已逾期 → 即将到期 → 严重度 → 到期日）并以严重度小标题分段；已完成列为所选时间段内完成的问题，最近在前。每列默认 5 张，末尾虚线按钮「展开其余 n 条」，展开后为「收起」；Application Detail 用同一组件，始终展开。≤ 680px 两列改为上下排列 |
| 紧凑问题卡（Compact finding card） *（待实施，ADR 0033 / 0034）* | 双列分组的待整改列 | 一条 To do Finding | 没有勾选框（ADR 0035 D5 删除卡片勾选与「全选本组待整改」，整改包按应用在组头下载；没有选择条与批量调整，ADR 0034 D4）；第一行 `SevBadge`、Priority 标签、CVE 链接或 Rule（`--font-mono`）、SLA 标签、「到期 {日期}」，未逾期显示「剩余 n 个工作日」；第二行问题名（链接到问题详情，`--fs-md` 600）；第三行说明，最多 2 行 `line-clamp` 省略；第四行位置（文件 / 包图标 + `--font-mono`）；「修复建议」幽灵小按钮展开一段修复建议；底部 `--fs-xs` `--ink-muted` 编号 · 扫描器 · 来源运行，右侧「修复建议」与「详情」（没有「整改包」与「处理中」标签）。已完成卡片保持简洁：严重度、CVE、名称、「由 {运行} 于 {日期} 确认消失」 |
| 整改状态卡（Remediation status card） *（待实施，ADR 0035 D1）* | 问题详情右栏（`grid-main-side` 侧栏） | 取代原工作字段表单 | 卡片头「整改状态」；`lock-note`（锁形图标 + 「状态由扫描决定：当前为「{状态}」。不能手工标记完成。」）；一个只读字段 Priority（P 标签，Info 为 `—`）；没有输入框与保存按钮 |
| Priority 标签（P tag） *（待实施，ADR 0034 D3）* | 紧凑问题卡第一行（`SevBadge` 之后）、问题详情 | 应用 × 严重级别推导出的 P0–P3 | 中性 `tag`（`--muted-bg` 底、`--muted-ink` 字、`--fs-xs` 600），`title`「Priority」；不用 `--sev-*`、不加图形，严重度色只表达严重度；问题详情只读显示，没有编辑控件；Info 不显示。卡片排序可选「Priority」（P0 → P3，同级按紧急程度） |
| 行菜单（Row menu，`rowmenu`） *（待实施，ADR 0034 D8）* | 安全问题 › 扫描运行的应用行 | 低频、破坏性的行操作（目前只有「删除应用」） | 原生 `<details class="rowmenu">`：`summary` 为小号图标按钮「⋯」，`aria-label`「更多操作 · {应用}」；面板右对齐、`--surface` 底、`--hairline` 边框、`--radius-sm`、`--shadow-pop`，最小宽 150px；菜单项高 34px、`--fs-sm`、图标 + `--bad-ink` 文字，悬停 `--bad-bg`；点击菜单外关闭。选择后打开确认框（显示受影响的问题数，不填原因）。常用操作不收进菜单；只对持有 `maintain_application` 的人渲染 |
| Lane fold（retired） | `pages/applications/Board.tsx` | 原看板 lane 默认折叠（ADR 0024 D7 第五、六轮），由「双列分组」的 5 张 +「展开其余 n 条」取代 | 每个分节的每个 lane 默认只渲染第一张卡，各自展开；lane 头右侧幽灵小按钮「展开 N 个 / 收起」带 `aria-expanded` / `aria-controls`；折叠时 lane 底部一行虚线 `--hairline-strong` 边框、`--accent-strong` 文字的「展开其余 N 个」，悬停变实线；lane 只有一张卡时不显示控件 |
| 上传扫描结果对话框 *（待实施，ADR 0032 / 0034、Spec 0016）* | 安全问题 › 扫描运行页头、应用分组 | 手动上传 | `Modal` 宽版，两步：上传信息 → 待确认草稿。上传信息为两列表单：应用 *（只列 `upload_scan_results` 范围内的应用，从应用分组进入时预填）、方式 *（分段按钮：PDF / Word 报告、SARIF / JSON 文件、手工录入）、测试类型 *、工具或厂商（选填）、测试完成日期 *、版本或 commit（选填）、备注（选填，跨两列）；其下为文件框（PDF / Word 接受 `.pdf` `.docx`，文件接受 `.sarif` `.json`）或手工录入表。没有测试范围与复测类型（ADR 0034 D9）。文件与 PDF / Word 先进入草稿；手工录入在表单中确认，表下显示「确认后将转为已完成的问题（n）」。错误在 `field__error`。不加说明性小字；解释放 `title` |
| 草稿核对表 *（待实施）* | 上传对话框的草稿步骤 | 逐条核对解析 / 抽取 / 录入结果 | 每行一条：纳入勾选、严重度 `SevBadge`、标题、Rule / CVE（`--font-mono`）、位置、页码（PDF / Word）、已修改标记；单元格可编辑。表下为「确认后将转为已完成的问题（n）」清单（编号 `--font-mono` `--ink-faint`、`SevBadge`、问题名；n = 0 时不显示），即同一应用 + 测试类型中本次没有再出现的待整改问题；它是防止把部分复测当作完整结果的唯一提示，不得折叠或省略。底部左侧「已选 n / 共 m」，右侧「返回修改」、主按钮「确认入库（n）」（n = 0 且该序列没有待整改问题时不可确认）与「放弃草稿」；草稿的数字不进入任何指标带、看板或图表 |
| 角色 × 功能勾选表 *（待实施，ADR 0031 / 0034、Spec 0015）* | 管理后台 › 角色与权限 | 三个角色的功能权限默认值（个人调整见「个人功能区」，修改默认不覆盖已有个人调整的项） | 行为功能、列为平台管理员 / 管理员 / 应用负责人；平台管理员列全部勾选且禁用；`manage_access` 一行在另两列禁用并显示锁形图标；应用负责人一列的 `maintain_application`、`maintain_owners` 两格禁用且不勾选，同样显示锁形图标与「不可授予应用负责人」（ADR 0035 D2）；原因放 `title`；行中没有「查看审计」「更新工作字段」；点「保存」即生效，不填原因、不弹确认框；保存失败（409 等）用 `InlineError` |
| 角色勾选（人员详情） *（待实施，ADR 0034 D5 / D6）* | 管理后台 › 人员 | 一个人的三个角色、管理员数据范围与应用负责人的应用 | 三个角色各一行（`role-row`：`--hairline` 边框、`--radius-sm`；勾选后 `--surface-selected` 底），都可勾选。管理员行展开「数据范围」`select`（全部应用 / 指定应用），选「指定应用」时下方为应用勾选清单；应用负责人行展开「负责的应用」勾选清单，每项右侧 `--ink-muted` 显示该应用的其他负责人；平台管理员行只显示固定范围文字。没有直属上级字段。保存时某应用将超过 2 位或没有负责人，在底部 `field__error` 写明应用名与现有负责人，不保存 |
| 个人功能区（Per-person permissions） *（待实施，ADR 0033）* | 管理后台 › 人员详情「功能」 | 按「人 × 角色」的个人调整 | 这个人有几个角色就有几列，列头为角色名与该分配的数据范围（如「管理员 · 指定应用：A、B」「应用负责人 · 本人负责」）；行按查看、处理、上传、管理分组；勾选框默认跟随角色默认，与默认不同的格右侧显示 `tag`「个人调整」，行尾幽灵小按钮「恢复角色默认」，区块右上「全部恢复角色默认」；`manage_access` 一行禁用并显示锁形图标（ADR 0034 D2）；应用负责人一列的 `maintain_application`、`maintain_owners` 两格禁用、不勾选，标「不可授予应用负责人」（ADR 0035 D2）；平台管理员一列固定全选且禁用；点「保存」即生效，不填原因、不弹确认框。人员列表中有个人调整的人显示 `tag`「个人调整」；「角色与权限」每个角色列头下显示「n 人有个人调整」 |
| 管理后台「应用」表 *（待实施，ADR 0034 D8）* | 管理后台 › 应用 | 数据范围内可维护的应用（持有 `maintain_application` 或 `maintain_owners`） | 卡片头「应用」+ 数量，右侧「新增应用」（持有 `maintain_application` 时）；表格列：应用（链接到 Application Detail）、重要程度、负责人、接入状态（`tag`：已接入 / 已接入（手动）/ 未接入）、操作（右对齐：「负责人与重要程度」按钮，需 `maintain_owners` 或 `maintain_application`；「删除应用」幽灵按钮，需 `maintain_application`）；空时 `EmptyState`。
「负责人与重要程度」对话框（ADR 0035 D3）：上方「重要程度」`select`（关键 / 高 / 中；无 `maintain_application` 时 `disabled`），下方与「负责人」对话框相同的芯片 + 搜索（无 `maintain_owners` 时只读）；底部变更摘要（+ / − 负责人、重要程度 前 → 后），没有变化时「保存」禁用；不填原因。平台管理员另有「已删除」卡：应用名、`--ink-muted`「{人} 于 {时间} 删除」、「恢复」按钮 |
| 集中问题卡片 | `pages/findings/Summary.tsx` | Findings 摘要的集中问题 | 宽 212px（第五轮评审，原 252px）；四行：严重度图形 + 名称、Rule / CVE（`--font-mono` `--fs-xs` `--ink-faint`）、计数（逾期用逾期色）、涉及的 Application（`--fs-2xs`，单行截断）；修复方式与全部 Application 只在悬停 / 键盘聚焦的提示中；选中时 `aria-pressed="true"` 并描边 |

新增组件的条件：至少两个页面需要，或承载一条铁律（如 `CountOrDash`、`RunStatusTag`）。否则写在页面文件内。

## 6. 状态

每个数据区块（表格、卡片、图表、KPI）必须覆盖下面六态，缺一不可：

| 态 | 触发 | 表现 |
|---|---|---|
| loading | 首次请求中 | 页面 / 区块 `aria-busy`，不显示数字；60 秒自动刷新期间保留上次数据 |
| empty | 请求成功且无记录 | `EmptyState`，标题一句名词短语（「没有匹配的问题」），可带一个清除筛选操作 |
| error | 请求失败 | 有旧数据时保留并由 `DataUpdated` 提示更新失败；401 回登录页（带「会话已过期」）；403 显示未开通提示 |
| forbidden / out of scope | 服务端 404 | 等同 Not found，不区分 |
| **dq blocked** | Run 的 `dq_status` 属于 DQ 异常 | 计数位置显示「⊘ 不计数」（`RunStatusTag`、Scan Runs 单元格、Run Detail 数据数量）；Run Detail 顶部 `.dq-hero`；KPI 与图表剔除该 Run，趋势点为 `null` |
| **not available** | 字段为 `null`、指标未计算、比率分母为 0（`remediation_rate.rate`、`per_owner_days`）、`kpis = null`、未接入 Application | 显示 `—`（`CountOrDash` `Spill` `Ring` `KpiBand` `fmtPct`）；永不 `?? 0` |
| **draft / voided**（手动上传，*待实施*） | 手动上传尚未确认入库，或已作废 | Scan Runs 结果单元格与运行详情显示「待确认」/「已作废」状态，不显示条数；只由已作废上传发现的问题显示「来源已作废」并退出统计 |

`count-or-status` 规则：渲染任何数字前先判定上面两态。`?? 0` 只允许用于「集合中确实没有该键 = 0」的场景
（如热力矩阵某格、某严重度在 passed Run 中无记录），并且必须在 DQ 判定之后。

## 7. 图表

| 规则 | 说明 |
|---|---|
| 色 | 分类 `--series-*`，顺序 `--seq-*`，严重度分布用 `--sev-*` |
| null | 缺失点断线，不画 0；tooltip 显示 `—` |
| 可读 | 每个图表有 `aria-label` 和等价表格（`TrendTable`）或 `title` |
| 交互 | 点击跳转到带筛选的列表页（URL 真相源） |
| 文案 | 图表卡片只有标题和图；不加说明文字 |

报告页使用的图形（ADR 0024 D10 第五轮；第六轮删除已保存快照后不再使用覆盖周期条带；ADR 0035 D4 删除审计视图后「每日柱状图」「单色横向条」不再使用，下表保留作历史记录；均为页面内 SVG，颜色只用 token）：

| 图形 | 用途 | 规则 |
|---|---|---|
| 堆叠构成条 | 周期对比「待整改构成」：本期、上期各一条 | 段按严重度用 `--sev-*`，上期同色相不透明度约 0.4；段间 2px `--surface` 描边作间隔；底轨 `--surface-sunk`；条内不写数字，数字在下方四格严重度统计中；悬停显示该段数值 |
| 哑铃图 | 周期对比「数量变化」：待整改、已逾期、本期新增、本期完成 | 四行共用一个刻度；上期为空心点（`--surface` 填充、`--seq-300` 描边），本期为实心 `--accent` 点，连线 `--seq-100`；每行两侧给出上期数、本期数与变化，变化按是否变坏用 `--good` / `--bad` 系；以表格语义输出 |
| 进度条（meter） | 整改效率的整改率 | 底轨 `--seq-100`、填充 `--accent`；上期位置用 2px `--ink-2` 刻度线；分母为 0 时不画条，显示 `—` |
| 每日柱状图 | 审计活动：每日事件数 | 柱 `--seq-300`，今天 `--accent`，悬停 `--accent-strong`；柱顶 4px 圆角、底部直角；每柱整列为悬停目标，提示列出当日各类型数量；下方「查看数据表」 |
| 单色横向条 | 审计活动：按事件类型分布（七类，ADR 0032 增加「扫描上传」*（待实施）*） | 单一色相 `--accent`，底轨 `--surface-sunk`，按数量降序；不按类型换色 |

## 8. 表格

- 服务端分页、排序；列头用 `SortHeader`；筛选用 URL 参数。
- 行高 `--row-h`（44px）；数字右对齐 `.num`；长文本 `.truncate` + `title`。
- 行点击进详情；外链用 `ExternalLink`，新窗口。
- 勾选框只在手动上传的草稿核对表与管理后台（角色、功能、应用清单）出现；待整改卡片没有勾选框（ADR 0035 D5），没有批量更新（ADR 0034 D4）。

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
| 内联样式 | v2 重写后 0 处 | ✓（ESLint 可升 error） |
| `PageHeader` 的 `subtitle` / `eyebrow` | v2 `PageHead` 无副标题属性 | ✓ |
| 侧栏「Platform health · Healthy」 | 已删除；System 页已删除，Overview 只显示 Spec 0010 的运行异常提示 | ✓ |
| `DqHero` 说明段落 | v2 `.dq-hero` 为标题 + 一句影响说明，DQ 消息列表在处理阶段卡 | ✓ |
| `components.css` 两段定义 | v2 样式从原型整体移植，单段定义 | ✓ |
| 侧栏 244px、无折叠 | 已改为 240px 上限，≤ 1280px 图标栏，`.page` 无 max-width | ✓ |
| System 页、独立 Scan Runs 页 | 已删除；Scan Runs 作为 Findings 模块，Run detail 使用 `/findings/runs/:id` | ✓ |
| Overview Run health / Pipeline 状态 | 已删除；Overview 只有运行异常卡 | ✓ |
| Overview / Findings / Applications 的副标题与内联样式 | 已清除 | ✓ |
| 字面颜色 / 字号 / 圆角 | 0（颜色、字号、圆角全部走 token） | ✓ |
| 字面间距 | 约 370 处 px 间距（原型移植；仓库此前也无间距 token） | 先定义间距阶梯 token（需 ADR），再碰到即改 |
