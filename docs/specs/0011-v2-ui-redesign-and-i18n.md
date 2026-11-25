# Spec 0011 — v2 界面重设计与中英文切换

* Status: Approved（2026-11-20，需求方要求按原型与本 spec 实施；起草 2026-11-18，2026-11-19 第二至四轮、2026-11-20 第五、六轮评审修订）。已实施，见「实施记录」。
  **部分取代（2026-11-24）**：Applications 页、其指标带与集中整改机会、Overview 单选应用筛选由 [Spec 0014](0014-overview-remediation-board.md)（ADR 0030）取代；
  四角色、查看身份与「IT Head / Security Admin」角色列表由 [Spec 0015](0015-three-roles-configurable-permissions.md)（ADR 0031）取代；本文其余视觉与 i18n 规则不变。
  **部分取代（2026-11-25）**：勾选后的批量栏与批量编辑、逐条修改 Priority、负责人编辑只限 Dashboard Admin 由
  [ADR 0034](../adr/0034-admin-owner-split-priority-by-application-and-simpler-upload.md) 取代（筛选卡增加「批量调整 Priority」，Priority 按「应用 × 严重级别」设置、
  问题上只读、不改到期日；勾选只用于组头「下载整改包（n）」；持有 `maintain_owners` 的人编辑负责人）
  **部分取代（2026-11-25 第四轮）**：工作字段、卡片勾选、审计视图与应用负责人编辑负责人由 [ADR 0035](../adr/0035-drop-work-fields-and-audit-view-importance-sort-package-per-application.md) 取代
  （问题详情侧栏改为只读「整改状态」卡，删除预计完成 / 工作说明 / 处理中与「处理中」标签；整改包一个应用一个、组头「下载整改包（n）」不勾选即可用，删除卡片勾选与卡片整改包按钮；
  「报告与审计」改为「报告」，删除审计视图、审计筛选与审计事件类型；`maintain_owners` 不能授予应用负责人；总览应用列表默认按重要程度排序）
* PRD: §6.1、§6.2、§6.4、§6.5、§6.7、§11 · ADR: [0024](../adr/0024-v2-ui-redesign-zh-default-and-owner-first.md)（Accepted）、
  [0022](../adr/0022-v2-page-boundaries-and-access.md)、[0023](../adr/0023-application-remediation-actions.md)、
  [0025](../adr/0025-scan-onboarding-status-and-page-data-boundaries.md)、[0027](../adr/0027-owner-access-to-reports-and-audit.md)（Accepted，应用负责人访问报告与审计）、
  [0028](../adr/0028-sidebar-csop-brand-and-kpi-band-split.md)（Accepted，第七轮评审：侧栏 CSOP 标志、指标带对半分栏、浮窗与切换按钮）
* 依赖: [Spec 0010](0010-v2-functional-scope-and-page-access.md) 工单 1–6（四角色、Overview 收敛、Findings、Scan Runs、Applications、整改包）
* 原型: [docs/design/prototype/index.html](../design/prototype/index.html)（单文件，浏览器直接打开；数据为演示数据）
* CONTEXT 新词: Risk series、Knowledge base entry、Plain-language explanation、Evidence-cited summary、人均整改耗时、集中问题、隐患、数据更新时间、应用 SLA 设置、逾期起算日、页面筛选、整改效率、审计事件类型、看板分节（第六轮删除第五轮的覆盖周期、快照对比）
* 登录: 登录页与测试账号（ADR 0026 / Spec 0012，Proposed）：CSOP 企业账号（@csopasset.com）登录；测试阶段一个测试账号；之后由权限门户开通权限。原型中的登录页、侧栏当前登录人与「退出登录」、权限门户「添加用户」以该提案为准，不在本 spec 范围

## 问题

管理者在 Overview 看不出是哪个 Application 的风险在变化，热点、AI 总结和运行异常要逐块读才能得出结论；Owner 在 Applications
要翻到第五屏才看到整改看板，Finding 只有扫描器原文，不知道问题是什么、该怎么修；界面全英文，而使用者以中文为主。
第二轮评审补充：折线只给 3 个 Application 着色；Findings 是一张平铺长表，看不出每个 Application 的负担和负责人；
指标带不突出严重度且三页不一致；整改耗时的中位数口径难以解释。
第三轮评审补充：Findings 摘要占半屏，分组列表被压到第二屏；管理者需要按 Application 批量调整各等级的到期天数和逾期起算日。
第四轮评审补充：集中问题压成芯片后看不到修复方式与涉及的应用；SLA 设置只限 Dashboard Admin，且只能逐个应用调整；指标带突出五格仍不醒目，
Reports 的指标带与周期对比重复，Applications 的指标带与看板所选应用对不上；全局筛选让各页互相影响；侧栏与标题颜色要跟随 DESIGN (2)。
第五轮评审补充：集中问题卡片的修复方式一行使卡片偏宽偏高；Findings 两张筛选卡把分组列表压出首屏；分组头与列表卡各有一个 SLA 入口；
Applications 看板卡片铺开过长，且只能看一个应用；Reports & Audit 未按页面设计说明 §10 分成报告 / 审计两个视图，卡片边缘不齐，数字缺少图形。
第六轮评审补充：已保存快照与快照对比用不上；应用负责人需要本人应用的报告与审计（ADR 0027）；应用多选勾选即生效，且与看板自己的应用选择器重复，
指标带与看板对应的应用范围不一致。

## 范围

做：

* 全站界面默认简体中文，可切换英文。
* 指标带：Overview 与 Applications 共用一条，高度不超过原指标带，只突出严重 / 高危 / 中危三格；Applications 的指标带统计页面筛选所应用的
  全部 Application 的合计（第六轮评审）；Reports & Audit 不显示指标带；整改耗时改为人均整改耗时。
* 页面筛选：四个业务页面都有同一组筛选（时间、应用、负责人、严重程度、问题状态），各页独立，钻取只写入目标页的初始值（ADR 0024 D14）。
* Overview：删除 Risk trend 与 Remediation rate 图卡；「应用风险趋势」只保留折线，所有已接入 Application 着色并直接标注；
  右侧 Application 列表删除重要等级列，改为分组表头并加色样；热点问题、AI 风险总结、运行异常统一为「一句结论 + 列表」；
  12 栏栅格，同一行卡片等高。
* Findings：删除顶部分析卡，页面顶部只有一张筛选卡（页面筛选 + SLA 状态 + 搜索、快捷视图、更多筛选、批量调整 Priority、批量调整 SLA），其后为「集中问题 / 隐患」摘要
  （集中问题为卡片，修复方式在提示中；隐患为一行芯片）、问题列表标题行与按 Application 分组的 Finding 列表；分组头可编辑负责人（持有 `maintain_owners` 的人，ADR 0034 D7），
  只读显示「SLA 已调整」；应用 SLA 只从筛选卡的「批量调整 SLA」修改（Dashboard Admin、IT 主管、安全管理员）；删除原型中的整改包入口。
* Applications：页面筛选（应用字段多选，勾选后点「应用」生效）与指标带（所应用 Application 的合计）置顶，其后整改看板（按所应用的 Application 分节，
  每节附 AI 风险总结、CVE 外链、中文说明、两个默认折叠的 lane 和本节的整改包下载）、Application 列表、集中整改机会。
* Reports & Audit：报告 / 审计两个视图，12 列网格、每行 8 : 4；报告视图删除指标带，「生成报告」卡并入页面筛选，CSV / PDF 移到页头；
  报告视图只有周期对比与整改效率一行（第六轮评审删除已保存快照与快照对比）；审计视图为审计事件与审计活动；应用负责人可访问两个视图，
  范围限本人负责的 Application（ADR 0027，Proposed）。
* Finding Detail：增加「这是什么问题 / 风险 / 怎么修 / 怎样算修好」四段中文说明。
* 页头「数据更新 … HKT」与 60 秒自动刷新；ADR 0025 接入状态在各页面的显示。
* 视觉清理：去掉卡片说明小字、详情页 eyebrow、整改率进度环、热点气泡；指标带只在严重 / 高危 / 中危三格使用严重度色；图表分类色替换；
  侧栏与标题改用 DESIGN (2) 品牌蓝（ADR 0024 D15），其余颜色不变。

不做：

* 不接入外部 LLM，不把 Finding 或代码发送到公司外部。
* 不改变 Finding State 规则、Fingerprint；SLA 规则只新增 ADR 0024 D13 的应用 SLA 设置，其余写接口语义不变。
* 不新增页面；不把 Run health 或 CI / CD / UAT Pipeline 状态加回 Overview。
* 不翻译扫描器原文、Rule ID、CVE、路径、Run ID 和人名。

## 方案

### 语言

| 项 | 规则 |
|---|---|
| 默认 | `zh-CN`；首次访问不读浏览器语言，保证全员一致 |
| 切换 | 侧栏「语言 中文 / EN」分段按钮；保存到 `localStorage['sscc-lang']`；同步 `<html lang>` |
| 前端文案 | `frontend/src/i18n/{zh-CN,en}.ts` 两份字典，类型由 `zh-CN` 推导，缺 key 编译失败；不引入第三方 i18n 库 |
| 服务端文本 | AI 风险总结、Findings 摘要、Finding 中文说明等叙述文本按 `Accept-Language`（`zh-CN` / `en`）返回；引用 ID 与语言无关 |
| 日期 | 中文 `2026-11-18 16:00 HKT`；英文 `18 Nov 2026 · 16:00 HKT`；均为 HKT |
| 数字 | 千分位与百分比一位小数；DQ 异常显示「⊘ 不计数」/「⊘ Not counted」，不显示 0 |

界面术语（写入 CONTEXT.md 与 `vocab.ts`）：

| English | 中文 |
|---|---|
| Overview / Findings / Applications / Reports & Audit | 总览 / 安全问题 / 应用 / 报告与审计 |
| To do / Done | 待整改 / 已完成 |
| Critical / High / Medium / Low | 严重 / 高危 / 中危 / 低危 |
| Overdue / Due soon / On track | 已逾期 / 即将到期 / 正常 |
| Remediation rate / Remediation time per owner | 整改率 / 人均整改耗时 |
| Remediation board / Remediation package | 整改看板 / 整改包 |
| Hotspots / AI risk summary / Run anomalies | 热点问题 / AI 风险总结 / 运行异常 |
| Application risk trend | 应用风险趋势 |
| Concentrated issues / Blind spots | 集中问题 / 隐患 |
| Data updated | 数据更新 |
| Scan Runs / Run | 扫描运行 / 运行 |
| Finding list / Quick views / SLA state / More filters / Bulk Priority / Bulk-edit SLA | 问题列表 / 快捷视图 / SLA 状态 / 更多筛选 / 批量调整 Priority / 批量调整 SLA |
| All applications / {n} applications / Apply ({n}) / Select all / Clear all | 全部应用 / 已选 n 个应用 / 应用（n）/ 全选 / 取消全选 |
| Remediation overview / My remediation overview | 整改概览 / 我的整改概览 |
| Reports / Audit | 报告 / 审计 |
| Period comparison / Remediation pace | 周期对比 / 整改效率 |
| Audit events / Audit activity | 审计事件 / 审计活动 |
| Sign-in & access / Finding work / Packages / Exports / Reminders / Gate & replay | 登录与权限 / 问题处理 / 整改包 / 导出 / 提醒 / 门禁与重放 |
| Dashboard Admin / IT Head / Security Admin / Application Owner | 平台管理员 / IT 主管 / 安全管理员 / 应用负责人 |

### 指标带（Overview、Applications 共用；Reports & Audit 不显示）

```
[●严重 | ▲高危 | ●中危 ‖ ■低危 | 待整改 | 已逾期 | 本期完成 | 整改率 | 人均整改耗时]              ← Overview（9 格）
[●严重 | ▲高危 | ●中危 ‖ ■低危 | 待整改 | 即将到期 | 已逾期 | 本期完成 | 整改率 | 人均整改耗时]   ← Applications（10 格）
```

| 项 | 规则 |
|---|---|
| 高度 | 一条，每格三行（标签 / 数值 / 环比），不高于原指标带；整改率的分子分母与环比合为一行；各格共用这三行（subgrid），换行时数值仍在同一水平线（ADR 0028） |
| 主格 | 只有严重、高危、中危三格，放在最前；三格合计占指标带一半，右边缘与 Overview「应用风险趋势」卡片右边缘对齐（每格 `(100% − var(--gap) − 6px) / 6`，ADR 0028 取代 1.4 / 1.3 份宽）；数值 `--fs-kpi-lg`（28px） |
| 严重度格 | `--sev-*-bg` 底、严重度色 3px 顶边、标签带严重度图形、数值用 `--sev-*-ink`；第三行为环比与该等级已逾期数 |
| 次格 | 依次为低危、待整改、（Applications：即将到期）、已逾期、本期完成、整改率、人均整改耗时；平分另一半（ADR 0028 取代 0.8 份宽）；白底、正文色；数值 `--fs-kpi-sm`（20px）；与主格之间用 `--hairline-strong` 分隔；格窄时标签与环比换行，不截断 |
| 低危 / 待整改 | 低危只在标签前保留严重度图形，第三行为环比与已逾期数；待整改第三行为「较上期」环比；两格都没有底色、顶边或构成条 |
| 范围 | Overview：本页筛选；Applications：本页筛选所应用的全部 Application 的合计，即下方看板列出的同一组 Application（第六轮评审取代「整改看板当前选中的 Application」）；整改率按分子分母累加，人均整改耗时按本节公式在这组 Application 内计算；不再有「负责应用」格 |
| 标签 | Applications 的指标带标签为「整改概览」（应用负责人为「我的整改概览」）；只应用一个 Application 时加「 · {Application}」，应用部分 Application 时加「 · 已选 n 个应用」，全部时不加 |
| 环比 | 与上一等长周期比较；人均整改耗时的环比用中性色，不标好坏 |
| 操作 | Overview：点击进入 Findings，以本页筛选与该格条件作为 Findings 的初始筛选；Applications：点击严重度、待整改或已逾期格筛选下方看板的全部分节；点击严重度格时展开每个分节的待整改 lane |
| 响应式 | ≤ 1360px 时主格一行、次格一行；≤ 719px 时主格三列、次格两列 |
| 六态 | `kpis = null` 或所应用的 Application 都未接入时全部 `—`；整改率分母 0 显示 `—`；本期没有 Done 时人均整改耗时显示 `—`；不显示伪 0 |

人均整改耗时：

1. 单个 Finding 的整改耗时 = 本轮首次发现到有效扫描确认 Done 的天数；只计本期 Done，例外关闭不计；未 Done 只显示 Age。
2. 每位负责人的整改耗时 = 其负责 Application 本期 Done Finding 的整改耗时之和；双负责人的 Finding 两人各计一次。
3. 人均整改耗时 = 各负责人整改耗时之和 ÷ 本期有 Done Finding 的负责人人数。
4. 例：A 完成 2 个（5 天、9 天）计 14 天，B 完成 1 个（6 天）计 6 天，人均 =（14 + 6）÷ 2 = 10 天。
5. 显示 `10.0 天`，第三行为人数（`2 人`），`title` 为「完成 n 个 · 合计 m 天」。Application 列表的同名列按同一公式，范围为单个 Application。
6. 严格按人计算（2026-11-19 确认）：Done Finding 计入其 Application 的每一位负责人，不区分实际由谁修复。例：A、B 共同负责某 Application，
   A 修完全部问题，B 在该 Application 上的耗时与 A 相同；B 同时负责的其他 Application 也计入 B 的合计。
7. 本指标不采用 Spec 0005「双 Owner 不重复计数」；该去重规则仍用于组合计数（Done 数、To do 数等）。

### 页面筛选（ADR 0024 D14）

| 项 | 规则 |
|---|---|
| 位置 | Overview、Findings（问题列表视图）、Applications、Reports & Audit（报告视图）页头下方；扫描运行视图与审计视图不显示。Findings 的页面筛选是页面顶部唯一一张筛选卡的第一行（第五轮评审） |
| 字段 | 时间（本月、近 14 天、本周、自选；自选时显示开始 / 结束日期）、应用（Scope 内全部 Application，未接入标「未接入」）、负责人、严重程度、问题状态（待整改和已完成 / 待整改 / 已完成）；四页字段与样式相同。Findings 第一行另加 SLA 状态（共六个字段）；Applications 的应用为多选，其余三页为单选（第五轮评审，见下） |
| 应用多选（Applications） | 按钮显示「全部应用」、1–2 个应用名或「已选 n 个应用」。弹层（第六轮评审取代第五轮的「勾选即生效、『已接入』快捷选择、最后一个勾选项禁用」）：搜索；三态「全选 / 取消全选」行，右侧「已选 n / 总数」；按已接入 / 未接入分组的勾选清单（每项显示待整改数或「未接入」标签）；底部「取消」与「应用（n）」。勾选只改草稿，页面不变；点「应用」才生效；「取消」、Esc 或点击弹层外丢弃草稿。没有勾选时「应用」禁用并提示「至少选择一个应用」；应用全部等同不筛选。所应用的范围决定指标带、看板分节、应用列表与集中整改机会；URL 与接口参数 `application_id` 可重复 |
| 独立 | 每页各存一份，只作用于本页；从导航切换页面不带走筛选；60 秒刷新不改变各页筛选；URL 参数按页面分开 |
| 默认 | 时间为本月；问题状态 Findings 为「待整改」，其余页为「待整改和已完成」；其余字段为全部 |
| 钻取 | 跨页钻取把来源页的时间、应用、负责人、严重程度与钻取条件写入目标页 URL 作为初始值；之后两页各自变化。从 Applications 钻取到 Findings 时，只选了一个应用则带入该应用，否则为全部应用 |
| Overview | 作用于指标带、应用风险趋势、应用列表、AI 风险总结、热点问题、运行异常 |
| Findings | 作用于集中问题 / 隐患摘要与分组列表；时间按「所选期间内曾处于待整改」过滤（首次发现不晚于期末，且未完成或完成不早于期初）；问题状态取当前状态 |
| Applications | 作用于指标带、看板列出的 Application 分节、看板显示的严重程度与 lane（只选待整改或已完成时只显示对应 lane 并占满宽度；已完成 lane 取所选期间内完成的问题）、应用列表、集中整改机会 |
| Reports & Audit | 作用于周期对比、整改效率的本期 / 上期与 CSV / PDF 导出；问题状态为待整改时周期对比不含本期完成，为已完成时只含本期完成；应用负责人的应用与负责人选项只含本人负责的 Application（ADR 0027） |
| 无匹配 | 筛选后没有 Application：看板与应用列表显示「没有匹配的应用」，指标带显示 `—` |

### 页头与数据更新

* 四个业务页面与权限门户的页头右侧显示「数据更新 2026-11-18 16:00 HKT」，取代「快照」字样。
* 页面 API 每 60 秒自动刷新；刷新不改变筛选、Findings 分组展开状态与滚动位置。
* 刷新失败时标签改为警示色「更新失败 · 显示 16:00 的数据」，已显示的数字保留，不清空、不显示 0。

### 接入状态（ADR 0025）

| 页面 | 规则 |
|---|---|
| 全部 | 读取服务端 `onboarding_status` 与 `onboarded_at`，不从 Run 推导；已接入且为 0 显示 `0`，未接入显示「未接入」与 `—`，DQ 异常显示「⊘」与状态文案 |
| Overview | Application 列表保留 Scope 内全部 Application；指标带、应用风险趋势不含未接入 Application；AI 风险总结的隐患列出未接入 Application |
| Findings | 应用筛选列出 Scope 内全部 Application，未接入项标「未接入」；分组列表末尾列出未接入 Application；选中未接入 Application 时只显示其未接入行 |
| Applications | 应用筛选列出 Scope 内全部 Application，未接入置底；看板为所应用的每个 Application 一节，未接入的分节置底，只显示名称、「未接入」、负责人芯片与「该应用尚未接入扫描，没有问题数据。」，没有 lane 与整改包按钮（第六轮评审取代看板选择器）；Application 列表的未接入行逐列显示 `—`；所应用的 Application 都未接入时指标带全部显示 `—` |
| 权限门户 | Scope 勾选项显示「已接入 · 接入日期」或「未接入 · —」 |
| 运行异常 | 已接入 Application 发生扫描失败、超期未运行、解析失败或结果不完整时，在 Findings 分组头与 Application 列表行显示异常标签，接入状态不变 |

### Overview（`/`）

布局（≥ 1440px，12 栏，间距 16px）：

```
[总览]                                                      [数据更新 · HKT]
[时间][应用][负责人][严重程度][问题状态]                ← 12 · 页面筛选（本页独立）
[指标带]                                                                   ← 12
┌ 应用风险趋势 ·6 ────────────────────┐ ┌ 应用列表 ·6 ─────────────────────┐
│ 时间范围 · 指标 · 等级                │ │ 搜索 · 风险筛选 · 排序            │
│ 折线 + 右侧标签轨                     │ │ 分组表头（整改进度 / 待整改等级）  │
└─────────────────────────────────────┘ └──────────────────────────────────┘
┌ AI 风险总结 ·4 ┐ ┌ 热点问题 ·4 ┐ ┌ 运行异常 ·4 ┐   ← 每块：一句结论 + 列表 + 引用
```

同一行卡片等高、标题行同高、底边对齐；热点问题与运行异常各最多 6 条，「查看全部」位于卡片底部。
≤ 1360px 时趋势与列表上下排列；≤ 1100px 时三块洞察上下排列。

| 模块 | 内容 | 操作 | 六态 |
|---|---|---|---|
| 指标带 | 见「指标带」 | 见「指标带」 | 见「指标带」 |
| 应用风险趋势 | 每个已接入 Application 一条折线，纵轴为所选指标（待整改 / 新增 / 已逾期）在所选严重程度下的数量；右侧标签轨每个 Application 一枚标签（色样、名称、当前值），按当前值排序，以引线连到线尾 | 时间范围：近 4 周、近 8 周、近 6 个月、近 12 个月；指标；等级多选；悬停 / 聚焦标签或折线高亮该线、其余变淡，点击固定高亮；十字线提示框列出该期全部 Application；点击点进入 Findings（Application + 严重程度） | 未接入的 Application 不出现在序列中；期中接入的 Application 从接入那期开始绘制，不补 0；某期 DQ 异常时折线断开并标「⊘」 |
| 应用列表 | NO、色样、Application（含负责人）、整改进度（待整改 / 已完成 / 整改率）、待整改等级（严重 / 高危 / 中危）；已完成指所选时间范围内由有效扫描确认 Done 的数量 | 搜索 Application 或负责人；筛选：全部、有严重、有逾期、未接入；排序：风险优先、待整改最多、整改率最低、名称；悬停行高亮对应折线；行点击：平台管理员进入 Application Detail，IT 主管与安全管理员进入按该 Application 筛选的 Findings | 未接入行显示「未接入」，无色样，数字为 `—` |
| AI 风险总结 | 一句全公司结论；列表：本期变化、需关注应用、集中问题、下一步、隐患（未接入、长期未运行、结果不可用） | 每条附引用芯片（`F-000018`、`RUN-…`、Application），点击进入原始记录；「重新生成」按当前筛选重算 | 数据不完整时结论句说明「部分结果不可用」并列出原因，不给出数字结论 |
| 热点问题 | 一句结论；列表按维度（Rule、CVE、组件、类型）汇总：中文名、原始 key、受影响 Application 数与名称、待整改数、近 4 周数量与变化 | 维度切换；行点击进入 Findings（Rule / CVE 搜索 + 维度） | 空：「当前筛选下没有重复出现的问题」 |
| 运行异常 | 一句结论；列表：Application、异常类型（扫描失败、长时间未运行、解析失败、结果不完整）、Workflow、时间、原因 | 「运行详情」进入 `/findings/runs/:id`；长时间未运行没有 Run 时进入 Findings → 扫描运行并定位该 Application | 空：「最近 14 天没有运行异常」 |

折线分类色：6 色依次为 `#0875e1 / #159a72 / #6250d6 / #c2418a / #008300 / #0e8fa8`，第 7–12 个 Application 用同色虚线；
按 Application 登记顺序固定分配，筛选后不重新分配。

Overview 不渲染 Risk trend、Remediation rate 图卡、矩阵 / 堆叠柱视图、数量阈值、重要等级、Run health 表和 Pipeline 状态。

### Findings（`/findings`）

页面头右侧是数据更新与「问题列表 / 扫描运行」分段切换；问题列表视图自上而下（第五轮评审：只有一张筛选卡，原摘要与分组之间的列表卡删除，
分组列表上移约 150px，1280–1680px 视口首屏可见第一个分组）：

```
[安全问题]                                              [数据更新 · HKT][问题列表 | 扫描运行]
┌ 筛选卡（本页独立，默认待整改）─────────────────────────────────────────────────────────┐
│ [时间][应用][负责人][严重程度][问题状态][SLA 状态]                                       │
│ [搜索……………………（两列宽）][全部][严重和高危][已逾期][即将到期][最近完成]  清除筛选 更多筛选 批量调整 Priority 批量调整 SLA │
│ [扫描类型][工作流][发现时间]                                        ← 「更多筛选」展开时  │
└──────────────────────────────────────────────────────────────────────────────────┘
┌ 摘要 ───────────────────────────────────────────────────────────────────────────┐
│ 集中问题  27 类问题在多个应用重复出现，共 78 个待整改（占 88%），其中 48 个已逾期。      │
│ 78        [卡片][卡片][卡片][卡片][卡片][卡片] →  ← 一行，横向滚动；「其余 N 类」展开为网格 │
│ 个待整改    卡片（约 212px）：● 中文名 / Rule·CVE / 7 个应用 · 7 个待整改 · 5 逾期 / 应用  │
│ 隐患      2 个应用未接入，2 条流水线超期未运行，4 次扫描结果未计入，这些范围的风险…      │
│ 8         [未接入 2] Business Hub report · ResearchFlow  [超期未运行 2] …  [结果未计入 4] … │
│ 处无法确认                                                                          │
└──────────────────────────────────────────────────────────────────────────────────┘
▍问题列表  共 n 个问题 · m 个应用                         排序 ▾  全部展开  导出当前结果   ← 标题行，无卡片
┌ Application 分组 …（占页面其余部分）
```

| 模块 | 内容 | 操作 |
|---|---|---|
| 筛选卡 | 第一行六个字段：时间、应用、负责人、严重程度、问题状态（默认「待整改」）、SLA 状态（全部 / 已逾期 / 即将到期 / 正常）；第二行：搜索（问题、规则、CVE 或编号，占两列宽）、快捷视图（全部、严重和高危、已逾期、即将到期、最近完成）、清除筛选（有筛选时出现，同时恢复第一行）、「更多筛选」、「批量调整 Priority」（只对有 `set_priority` 的人显示：勾选一个或多个 Application，按严重级别选 P0–P3，不填原因；ADR 0034 D3）、「批量调整 SLA」（见下；只对有 `set_application_sla` 的角色显示）；「更多筛选」展开第三行：扫描类型、工作流、发现时间。第五轮评审取代第四轮的「页面筛选带 + 列表卡」，原列表卡的全部筛选功能保留 | 写入 URL；摘要与分组同时响应 |
| 摘要 · 集中问题 | 左侧行名列：「集中问题」、待整改合计（大号数字）、「个待整改」；右侧一句结论（类数、合计待整改、占比、已逾期）与一行可横向滚动的卡片，按待整改数排序。每张卡片（宽约 212px）：严重程度图形与中文名、原始 Rule / CVE（等宽）、「n 个应用 · n 个待整改 · n 逾期」（逾期用逾期色）、涉及的 Application（单行截断）；默认前 10 张，其余以「其余 N 类」展开为网格，「收起」恢复。悬停或键盘聚焦卡片时提示依次列出中文名、Rule / CVE、「n 个应用 · n 个待整改 · n 逾期」、「修复：…」（知识库修复方式）与「涉及应用：…」（全部）。第五轮评审取代第四轮的卡片内修复方式行 | 点击卡片按该 Rule / CVE 筛选列表并展开命中的分组；再次点击取消；选中卡片描边高亮 |
| 摘要 · 隐患 | 与集中问题共用行名列：「隐患」、无法确认的范围数、「处无法确认」；右侧一句结论与一行三类芯片：类别标签（未接入 / 超期未运行 / 结果未计入）加条目链接，负责人、未运行天数与失败原因放在提示中 | 点击未接入项滚动到该 Application 分组；点击运行项进入 Run Detail |
| 问题列表标题行 | 无卡片：「问题列表」区块标题、「共 n 个问题 · m 个应用」；右侧排序（风险优先、待整改最多、逾期最多、名称）、全部展开 / 收起、导出当前结果；没有批量栏（ADR 0034 D4） | 导出内容与当前筛选一致 |
| Application 分组 | 分组头：展开按钮、Application 名称、负责人芯片（头像按人员固定配色，最多 2 枚）、只读「SLA 已调整」标签（见下）、严重 / 高危 / 中危 / 低危计数（高 32px、数值 18px，0 显示 `0`）、待整改与已完成两个计数圆（不画整改率进度弧）、已逾期、即将到期、最近到期日、运行异常标签；有筛选时显示「匹配 n / 总数」；不显示 In progress；不再有「SLA 设置」按钮（第五轮评审）。组内表格与原列表同列，去掉 Application 与负责人两列；标题列中文模式显示知识库中文短名，`title` 显示扫描器原文；CVE 为 NVD 外链 | 默认展开风险最高的一组；每组默认显示最紧急的 5 条，「显示其余 n 个」原位展开；勾选只用于组头「下载整改包（n）」，没有批量编辑，工作字段只在问题详情逐条修改（ADR 0033 / 0034 D4） |
| 无匹配与未接入 | 有筛选时无命中的已接入 Application 合并为一行「另有 n 个应用没有匹配的问题」；未接入 Application 始终列在末尾，显示「未接入」、负责人与 `—` | 展开查看名称 |
| 扫描运行 | 不显示页面筛选。一张总表：Application × CI / UAT / CD 最近 Run（时间、状态、结果数或「⊘ 不计数」、四阶段）、异常标记 | 点击单元格进入 Run Detail |

负责人编辑（分组头）：

| 项 | 规则 |
|---|---|
| 入口 | 持有 `maintain_owners` 的人（平台管理员、管理员，不能授予应用负责人，ADR 0035 D2；只在其数据范围内）在负责人芯片旁看到编辑按钮，其他人只读；未接入 Application 同样可编辑。同一份负责人登记也可在 Application Detail 与管理后台（「应用」页签按应用的「负责人与重要程度」、「人员」页签按人）修改（ADR 0034 D6 / D7） |
| 对话框 | 标题「负责人 · {Application}」；当前负责人芯片（可移除）；「添加负责人」按姓名或邮箱搜索（`GET /api/people?q=`），只能选择目录中的人员；底部列出变更（+ / −）；「取消」「保存」 |
| 校验 | 1–2 人；满 2 人时搜索框禁用并提示「最多 2 位负责人」；0 人或无变更时「保存」禁用 |
| 提交 | `PUT /api/applications/{id}/owners` `{ row_version, owner_oids }`；409 在对话框内提示「负责人已被他人修改，请刷新后重试」；404 关闭对话框并提示无权限；422 显示字段错误 |
| 成功 | 提示「负责人已保存」；分组头与负责人筛选项更新；审计 `application.owners_changed` |

应用 SLA 设置（筛选卡「批量调整 SLA」，ADR 0024 D13；生效范围为待确认的默认值。第五轮评审取代第四轮的「分组头单个 + 列表卡批量」两个入口）：

| 项 | 规则 |
|---|---|
| 入口 | 只有一个：Dashboard Admin、IT 主管与安全管理员在 Findings 筛选卡第二行看到「批量调整 SLA」，一次改一个或多个 Application；只改一个 Application 即在对话框中只勾选一个。分组头不再有「SLA 设置」按钮，单个 Application 对话框删除。应用负责人只读；未接入 Application 不出现在勾选清单中 |
| 对话框 | 标题「批量调整 SLA」；应用范围：快捷选择「当前筛选 n」（默认，即本页筛选命中的已接入 Application）、「全部 n」、「已调整 n」（有调整时出现）、「全不选」，下方为已接入 Application 勾选清单，每行显示当前 SLA（公司默认，或各等级天数与起算日）与待整改数，标题旁显示已选数；四行（严重 / 高危 / 中危 / 低危）：公司默认值、「调整为」天数（1–365）、该等级受影响的 To do 数（所选 Application 汇总）；逾期起算日：「首次发现日」（默认）或「指定日期」；实时预览「保存后：n 个应用 · 已逾期 x → y，即将到期 x → y」；原因（必填）；「恢复默认」「取消」「保存（n 个应用）」；所选 Application 的设置相同时预填该设置，否则从公司默认开始 |
| 计算 | 到期日 = max(首次发现日, 指定起算日) + 本 Application 该等级天数；未指定起算日时即首次发现日 + 天数；单位与 PRD §10.3 一致（见未决） |
| 生效范围 | 所选 Application 当前 To do Finding 与之后的 Finding；Done Finding 保留已记录的按期 / 逾期结果，不改写历史 |
| 校验 | 至少选择一个 Application，否则「保存（n 个应用）」禁用并提示「至少选择一个应用」；天数为 1–365 的整数；指定日期不晚于今天之后 365 天；原因不能为空；与所选 Application 当前设置完全相同时「保存」禁用 |
| 提交 | `PUT /api/applications/sla-policy` `{ items: [{application_id, row_version}], days: {critical, high, medium, low}, clock_start: {mode: "first_seen" \| "date", date}, reason }`；同一事务内全部成功或全部失败；任一不可见 404、任一 `row_version` 过期 409 并在对话框内提示刷新、字段错误 422 |
| 成功 | 提示「已调整 n 个应用的 SLA」；分组头计数、已逾期、即将到期与组内到期日同步更新；每个 Application 各写一条追加式审计 `application.sla_policy_changed`（修改前后天数、起算日、原因、操作人），共享 request ID |
| 标识 | 设置偏离公司默认时分组头显示只读「SLA 已调整」标签，所有角色可见，提示中列出各等级天数、起算日、原因、操作人与时间；Finding 列表与详情的到期日旁显示同一标识 |
| 单个接口 | `PUT /api/applications/{id}/sla-policy` 与 `GET /api/applications/{id}/sla-policy/preview` 已无界面入口；保留或删除见未决（建议删除） |
| 口径一致 | 指标带、Overview、Reports & Audit、Applications、SLA sweep 与通知都使用调整后的到期日 |

### Applications（`/applications`）

| 顺序 | 模块 | 内容 | 操作 |
|---|---|---|---|
| 1 | 页面筛选 | 见「页面筛选」；应用字段为多选，勾选后点「应用」生效（第五、六轮评审）；Owner 的应用与负责人选项只含自己负责的 Application | 「应用」后指标带、看板、应用列表、集中整改机会同时响应 |
| 2 | 指标带 | 见「指标带」（10 格），统计所应用的全部 Application 的合计（第六轮评审） | 点击严重度、待整改或已逾期格筛选看板的全部分节；点击严重度格时展开每个分节的待整改 lane |
| 3 | 整改看板 | 头部：「整改看板」标题、「n 个应用」、全部展开 / 全部收起（多于一个已接入分节时）；一行严重程度芯片（带待整改数）与「只看逾期」，作用于所有分节。第六轮评审取代看板标题旁的 Application 选择器与看板级「下载整改包（n）」：所应用的每个 Application 一节，已接入的按风险从高到低，未接入的置底（见「接入状态」）。分节头：折叠开关、名称、负责人芯片、「待整改 n · 已逾期 n · 已完成 n」、本节「下载整改包」（勾选本节待整改卡片后可用，显示所选数；整改包从不跨 Application，ADR 0023）；展开后为该 Application 的 AI 风险总结一句话 + 引用与 To do lane（约 2/3 宽）、Done lane（所选期间内完成）；问题状态只选一种时只显示对应 lane。默认：所应用的 Application ≤ 3 个时全部分节展开，否则只展开第一节。两个 lane 默认折叠（第五轮评审取代「再显示 8 个 / 6 个」分页，第六轮按分节各自展开）：待整改只显示按紧急度排序后最紧急的一张，已完成只显示最近一张；lane 头右侧「展开 N 个 / 收起」，折叠时 lane 底部有「展开其余 N 个」行；lane 只有一张卡时不显示展开控件 | To do 卡片：勾选框、严重程度、CVE 外链、逾期 / 即将到期 / 处理中标签、中文说明（主文）、修复方式、原始包名或位置（次要，等宽）、到期日、「详情」「整改包」；Done 卡片：确认消失的 Run 与日期。禁止拖拽。重新应用页面筛选后清空勾选并恢复 lane 折叠；Application Detail 使用同一组件，只有一个始终展开的分节，没有分节折叠开关 |
| 4 | 应用列表 | 所应用的 Application：名称、负责人、最近扫描、CI / UAT / CD 摘要、待整改、各等级、已逾期、整改率、人均整改耗时；未接入行逐列 `—` | 行点击展开并滚动到该 Application 的看板分节（第六轮评审取代「切换看板与指标带到该 Application」）；「详情」进入 Application Detail |
| 5 | 集中整改机会 | 本页筛选范围内同一组件 / Rule / CVE 在多个 Application 或多处出现：一句建议（来自知识库修复方式）+ 影响范围 | 只给建议，不改数据 |

整改包对话框列出：Application、~~所选 Finding~~ 该 Application 全部待整改 Finding（ADR 0035 D5）、包内文件（README.md、findings.json、findings.csv、report-evidence/、remediation-guide.md、
AI_PROMPT.md、manifest.json）、生成时复核 Scope 的说明；`remediation-guide.md` 按语言写入中文说明、修复方式、验收标准和 CVE 链接。

### Reports & Audit（`/reports`）

页头右侧依次为「数据更新 … HKT」、「报告 / 审计」分段切换（与 Findings「问题列表 / 扫描运行」同一控件，URL `tab=reports|audit`）与报告视图的
CSV / PDF。两个视图使用同一个 12 列网格，每行 8 : 4 分栏，所有卡片左右边缘对齐、行内等高；不显示指标带（周期对比与整改效率已给出本期 / 上期），
也不再有独立的「生成报告」卡（ADR 0024 D10 第五轮评审，Proposed）。第六轮评审删除报告视图第二行的「已保存快照」（含覆盖周期条带）与「快照对比」：
报告视图只有一行，不保存、不重新下载、不比较报告快照；导出不再生成快照，只写审计。应用负责人可访问两个视图，范围限本人负责的 Application
（[ADR 0027](../adr/0027-owner-access-to-reports-and-audit.md)，Proposed）。

**ADR 0035 D4（2026-11-25）**：页面改名「报告」，删除「报告 / 审计」切换、审计视图（审计筛选、审计事件、审计活动）与 `GET /api/audit-events`；
本节下文的审计视图、事件类型与应用负责人审计范围不再适用，报告视图规则不变。

```
[报告与审计]                                        [数据更新 · HKT][报告 | 审计][CSV][PDF]
报告视图：
[时间][应用][负责人][严重程度][问题状态]                          ← 页面筛选（本页独立）
┌ 周期对比 ·8 ─────────────────────────────┐ ┌ 整改效率 ·4 ──────────────┐
│ 待整改构成：本期 / 上期堆叠条 + 四格等级   │ │ 整改率 + 进度条（上期刻度）  │
│ 数量变化：四行哑铃图                      │ │ 人均整改耗时                │
└──────────────────────────────────────────┘ └────────────────────────────┘
审计视图：
[时间][操作人][事件类型][内容搜索]                                  ← 审计自己的筛选
┌ 审计事件 ·8 ─────────────────────────────┐ ┌ 审计活动 ·4 ──────────────┐
└──────────────────────────────────────────┘ └────────────────────────────┘
```

| 模块 | 内容 | 操作与六态 |
|---|---|---|
| 页面筛选（报告） | 见「页面筛选」 | 周期对比、整改效率、CSV / PDF 同时响应；CSV / PDF 按本页筛选导出，文件写明范围，导出写审计并提示「导出内容与当前筛选一致，已写入审计」（第六轮评审取代「每次导出新增一条『导出』快照」）；所选范围内没有已接入 Application 时数字显示 `—`、导出写明「未接入」 |
| 周期对比（8） | 「待整改构成」：本期、上期两条按严重度分段的堆叠条（严重度色，上期同色相降低不透明度，段间 2px 表面色间隔，条内不写数字），下方四格严重 / 高危 / 中危 / 低危的本期数、上期数与变化；「数量变化」：待整改、已逾期、本期新增、本期完成四行哑铃图（上期空心点 → 本期实心点，四行共用一个刻度），每行显示上期数、本期数与变化，变化颜色按是否变坏 | 问题状态为「已完成」时隐藏构成与待整改 / 已逾期两行；为「待整改」时隐藏本期完成行；悬停分段与哑铃显示数值；哑铃以表格语义输出（`role="table"`） |
| 整改效率（4） | 整改率大数字、上期值与百分点变化、进度条（上期位置以刻度线标出）、本期完成 / 期初待整改 / 本期新增三格；人均整改耗时（天）、上期值与变化（中性色）、负责人数 / 合计天数 / 本期完成三格 | 没有已接入应用时显示 `—`；本期没有完成时人均整改耗时显示「本期没有完成的问题」；分母为 0 时整改率为 `—` |
| 审计筛选 | 时间（近 7 / 14 / 30 天）、操作人、事件类型、内容搜索（事件、对象或编号）；不显示页面筛选带 | 审计事件与审计活动同时响应 |
| 审计事件（8） | 表格：时间、操作人（头像 + 姓名 + 当时角色；系统服务用图标）、事件类型标签、内容、编号；默认 12 条，「再显示 12 条」；底部「共 n 条 · 只追加」 | 空：「没有匹配的审计事件」；只读，不提供修改、删除或重放 |
| 事件类型 | 登录与权限、问题处理、整改包、导出、提醒、门禁与重放（与页面设计说明 §10.4 的审计范围一致）；扫描导入结果是 Run 记录，不在审计视图显示。原型的归类：登录、登录失败、锁定、退出登录、会话过期、角色切换、角色与应用范围变更、添加用户、负责人与应用配置变更归「登录与权限」；应用 Priority 设置、工作说明、处理字段与应用 SLA 设置归「问题处理」（归类待确认，见未决） | 登录相关事件由 ADR 0026 / Spec 0012（Proposed）定义 |
| 审计活动（4） | 事件总数与时间范围；每日事件柱状图（今天用强调色，其余浅蓝；悬停显示当日各类型数量；下方「查看数据表」）；按类型的横向条（单一色相，按数量排序） | 图表都有等价数据表或提示 |
| 应用负责人（ADR 0027） | 导航为「应用」（默认首页）与「报告与审计」；报告视图的应用 / 负责人选项、全部数字与 CSV / PDF 只来自本人负责的 Application；审计视图只显示 `application_id` 属于本人范围的事件与本人执行的事件，不显示其他 Application 的事件、其他人没有 Application 的登录与权限事件；操作人选项来自同一范围；只能筛选、查看与导出 | 服务端按 Application Scope 过滤；请求范围外的 `application_id` 返回 404；没有 `application_id` 的历史事件不对负责人显示 |

### Finding Detail（`/findings/:id`）

主栏顺序：这是什么问题（中文说明）→ 风险 → 怎么修 → 怎样算修好（「后续有效扫描不再报告该位置即自动 Done」）→ 扫描器原始记录
（标题、Rule、CVE 外链、位置、脱敏证据）→ 生命周期 → 相关运行。侧栏为只读「整改状态」卡：「状态由扫描决定」提示与 Priority（按应用设置，ADR 0034 D3）；
没有工作字段与保存按钮（ADR 0035 D1）。不提供整改包入口。

### 知识库与生成规则

| 项 | 规则 |
|---|---|
| 位置 | `backend/sscc/knowledge/entries/*.json`，每条：`key`（Rule ID / CVE / 组件）、`kind`、`name`、`summary`、`risk`、`fix`、`fixed_version`、`references`，各文本含 `zh-CN` 与 `en` |
| 匹配顺序 | CVE → Rule ID → 组件 → Finding 类型通用模板；依赖类用模板插入组件名、当前版本、修复版本 |
| 回退 | 无匹配时 `explanation.source = "fallback"`，界面显示扫描器原文与「暂无说明」 |
| AI 风险总结 | 服务端按当前筛选计算事实（To do、新增、完成、逾期、热点、异常、未接入），套用模板句；每句返回 `citations: [{type: "finding" \| "run" \| "application", id}]`；不出现无引用的结论 |
| Findings 摘要 | 与 AI 风险总结使用同一生成器：集中问题取 Rule / CVE 在 ≥ 2 个 Application 出现的 To do；隐患取未接入、超期未运行、结果未计入；每项附引用 |
| 外链 | CVE 链接 `https://nvd.nist.gov/vuln/detail/{CVE}`；只接受 `^CVE-\d{4}-\d{4,}$`，其余不生成链接 |

### API

| 方法 / 路径 | 变化 |
|---|---|
| `GET /api/overview` | `kpis` 增加 `to_do`、`low`、`overdue_by_severity`、`done_in_period`、`remediation_rate {done, denominator, rate}`、`remediation_time_per_owner {total_days, owners, per_owner_days, done}`、`previous`（同口径上一等长周期）；`applications[]` 增加 `done_in_period`、`remediation_rate`、`onboarding_status`、`onboarded_at`、`series_slot`；新增 `hotspots`、`ai_summary`、`run_anomalies`、`data_updated_at`；删除 `run_health` |
| `GET /api/overview/risk-series` | 新增。参数：`range=4w\|8w\|6m\|12m`、`metric=to_do\|new\|overdue`、`severity`（CSV）与 Overview 页面筛选；响应 `{ periods: [{start, end}], series: [{application_id, series_slot, values: [{critical, high, medium, low} \| null]}] }`；`null` 表示该期未接入或不可用；未接入 Application 不出现在 `series` |
| `GET /api/findings`、`GET /api/findings/{id}` | 列表增加 `explanation_name`、`cve_ids`；详情增加 `explanation {source, kb_key, summary, risk, fix, acceptance, references[]}` |
| `GET /api/findings/groups` | 按 Application 分组，接受 Finding 筛选；`application` 含 `onboarding_status`、`onboarded_at`、Owners、各等级 To do、`done_in_period`、`overdue`、`due_soon`、`next_due`、运行异常、`sla_policy {days, clock_start, reason, changed_by, changed_at}`、`sla_adjusted` 与 `row_version`；返回 `matched` 与组内首批 Finding；Scope 内未接入 Application 也返回，业务字段为 `null` |
| `GET /api/findings/summary` | 新增，取代原 `GET /api/findings/analytics`。接受 Finding 筛选；返回 `concentrated[]` 与 `blind_spots {not_onboarded[], stale[], not_counted[]}`，叙述文本与 `citations` 按语言返回 |
| `PUT /api/applications/{id}/owners` | 契约不变（Spec 0010）；Findings 分组头为新增入口 |
| `PUT /api/applications/{id}/sla-policy` | 新增，Dashboard Admin、IT 主管、安全管理员（`set_application_sla`）。请求 `{ row_version, days: {critical, high, medium, low}, clock_start: {mode, date}, reason }`；在同一事务内重算该 Application To do Finding 的到期日并写 `application.sla_policy_changed`；越权 403、不可见 404、过期 `row_version` 409、字段错误 422。第五轮评审后无界面入口（界面只用批量接口），保留或删除见未决（建议删除） |
| `GET /api/applications/{id}/sla-policy/preview` | 新增。参数同上（不含原因）；返回各等级受影响的 To do 数与已逾期、即将到期的前后对比，不写数据。随单个接口一并决定去留 |
| `PUT /api/applications/sla-policy` | 新增，批量；角色同上；界面唯一的 SLA 写入接口（Findings 筛选卡「批量调整 SLA」，选一个即改一个）。请求 `{ items: [{application_id, row_version}], days, clock_start, reason }`；同一事务重算所有所选 Application 的 To do 到期日，每个 Application 写一条 `application.sla_policy_changed`（共享 request ID）；任一不可见 404、任一过期 409、字段错误 422、越权 403 |
| `GET /api/applications/sla-policy/preview` | 新增，批量预览。参数 `application_ids`（CSV）、天数与起算日；返回所选 Application 汇总的各等级受影响 To do 数与已逾期、即将到期的前后对比，不写数据 |
| `GET /api/findings`、`GET /api/findings/{id}` | 到期日按应用 SLA 设置计算；增加 `sla_adjusted` |
| 页面级接口（`GET /api/overview`、`/api/findings/summary`、`/api/findings/groups`、`/api/applications/remediation-dashboard`、`/api/reports`） | 接受同一组页面筛选参数 `period`、`from`、`to`、`application_id`、`owner`、`severity`、`state`；前端每页按本页筛选调用，服务端不保存跨页筛选。第五轮评审：`GET /api/applications/remediation-dashboard` 的 `application_id` 可重复（`application_id=a&application_id=b`，缺省为全部），其余页面接口仍为单值（见未决）；Findings 接口另接受 SLA 状态、搜索、快捷视图与更多筛选参数，契约不因筛选卡合并而变化。第六轮评审：应用多选的草稿只在前端，点「应用」后才改 URL 并请求 |
| `GET /api/applications/remediation-dashboard` | 第六轮评审：`kpis` 为所应用 Application 的合计（与 Overview 同口径，整改率分子分母累加）；返回看板分节（字段名由实现确定），每节含 Application（`onboarding_status`、Owners）、待整改 / 已逾期 / 已完成计数、AI 一句话与引用、两个 lane 的首张卡与总数，按风险排序、未接入置底；不再接受看板单独的 Application 选择参数。展开 lane 时按 Application 与 lane 取其余卡（沿用 `GET /api/applications/{id}/remediation-lanes/{lane}`） |
| `GET /api/reports` | 报告视图（第五轮评审，第六轮修订）：按页面筛选返回周期对比（本期 / 上期按严重度的待整改；待整改、已逾期、本期新增、本期完成）与整改效率（整改率分子分母、期初待整改、本期新增；人均整改耗时、负责人数、合计天数）的本期 / 上期值；没有已接入 Application 时指标为 `null`。第六轮评审删除已保存快照列表。应用负责人只按本人负责的 Application 计算，范围外的 `application_id` 返回 404（ADR 0027） |
| CSV / PDF 导出（PRD §11 报表导出接口） | 按报告视图筛选导出并写导出审计（导出人、时间、筛选条件、角色范围、行数）；第六轮评审取代第五轮的「导出时保存一条『导出』快照」，导出不再写快照。应用负责人只导出本人负责的 Application |
| `GET /api/audit-events` | 审计视图（第五轮评审）：参数为时间范围（7 / 14 / 30 天）、操作人、事件类型、内容搜索；每条返回时间、操作人、操作人当时角色、事件类型（六类之一）、内容与编号；另返回每日、按类型计数供「审计活动」；不返回扫描导入结果（在 Run 记录中查看）。第六轮评审（ADR 0027）：应用负责人只返回 `application_id` 属于本人范围的事件与本人执行的事件，操作人选项同范围；范围外的 `application_id` 返回 404 |
| `GET /api/applications/{id}/risk-summary` | 新增。单个 Application 的一句结论与引用；Owner Scope 校验，越权 404 |
| `GET /api/me`、`GET /api/applications` | Application 项包含 `onboarding_status`、`onboarded_at`，供权限门户与各页筛选项使用 |
| 所有返回叙述文本的接口 | 读取 `Accept-Language`；缓存键包含语言 |

### 视觉

* 保留现有 token 体系与原型的 Calm Control Room 风格；新代码仍只用 `tokens.css` 变量。
* token 变更（随 ADR 0024，批准后同步 `tokens.css` / design-system.md）：`--series-2: #159a72`、`--series-3: #6250d6`、
  `--series-4: #c2418a`、`--series-5: #008300`、`--series-6: #0e8fa8`、折线虚线样式（第 7–12 个 Application）、
  `--fs-kpi-lg: 28px`、`--fs-kpi-sm: 20px`、`--fs-sm: 13px`、`--font-sans` / `--font-display` 增加 CJK 回退。
* 删除：卡片说明小字、eyebrow、整改率进度环、热点气泡；指标带只有严重 / 高危 / 中危三格带严重度底色与顶边，其余格（含低危、待整改）无彩色底与边框。
* 侧栏与标题（ADR 0024 D15）：新增 `--brand #2361ad`、`--brand-strong #163e73`、`--brand-soft #eaf1fb`、`--side-ink #1a1f2b`、`--side-ink-2 #4a5568`、
  `--side-line #e4e8ee`、`--side-fill #f6f8fb`；页面 `h1`、卡片区块标题（前加 3px 品牌蓝竖线）与 Findings 摘要行名用品牌蓝；侧栏顶部为 CSOP 标志与黑色粗体「安全扫描工作台」（ADR 0028 取代品牌蓝盾牌标记与「SSCC」字），
  当前页为品牌浅蓝底、品牌蓝字；链接、按钮、严重度、状态与图表颜色不变。
* 签名元素：带引用的结论句——每个洞察模块以一句加粗结论开头，数字与对象内嵌链接，句末是可点的引用芯片；
  严重度计数在指标带与 Findings 分组头使用同一组件的两种尺寸。

## 验收标准

1. 首次打开为简体中文；切换英文后刷新仍为英文；`<html lang>` 随之变化；两种语言下四个页面与三个详情页没有未翻译的 key。
2. Overview 不出现 Risk trend、Remediation rate 图卡、矩阵或堆叠柱视图、数量阈值、重要等级列、Run health 表或 Pipeline 状态。
3. 应用风险趋势的四个时间范围、指标与等级多选都生效，点击结果与 Findings 钻取一致；每个已接入 Application 有一条着色折线和一枚标签，
   筛选后颜色不变；未接入 Application 不出现在序列中；悬停标签或列表行高亮对应折线。
4. 应用列表有分组表头、NO 列与色样，没有重要等级列；Low 不单列；未接入显示 `—` 与「未接入」；搜索、筛选、排序生效。
5. AI 风险总结、热点、运行异常、Findings 摘要两行都以一句结论开头；每条结论至少一个引用，引用可进入对应 Finding / Run / Application。
6. AI 风险总结、Findings 摘要与中文说明对同一输入输出相同；知识库未覆盖的 Finding 显示原文与「暂无说明」。
7. Findings 没有分析卡；列表按 Application 分组，分组头计数与组内 Finding 一致，不显示 In progress；点击集中问题后列表按该 Rule / CVE 筛选；
   未接入 Application 列在末尾并显示 `—`；Findings、Finding Detail、Run Detail 没有整改包入口。
8. 只有持有 `maintain_owners` 的人（默认平台管理员、管理员）能在 Findings 分组头编辑其数据范围内 Application 的负责人；0 人、超过 2 人不可保存；过期 `row_version` 返回 409 并提示；
   成功后写 `application.owners_changed`，被移除的负责人下一次请求失去该 Application 访问。
9. Applications 自上而下为页面筛选、指标带、整改看板、应用列表、集中整改机会；指标带数字等于所应用 Application 的合计（与看板列出的分节一致），重新应用筛选后同步变化（第六轮评审）；To do 卡片的 CVE 链接到 NVD 并在新窗口打开；可在一个分节内多选生成整改包，
   包内 `remediation-guide.md` 使用当前语言。
10. Overview、Applications 的指标带高度不超过原指标带，只有严重 / 高危 / 中危三格按等级分色并放在最前；Reports & Audit 没有指标带；人均整改耗时与人工按公式计算的结果一致，
    本期无 Done 显示 `—`。
11. 四个业务页面与权限门户显示「数据更新 … HKT」；60 秒自动刷新后筛选、展开状态与滚动位置不变；刷新失败保留数字并显示警示。
12. Findings 应用筛选、Applications 应用筛选与权限门户 Scope 列出 Scope 内全部 Application，并正确区分已接入与未接入。
13. DQ 异常在任何位置显示「⊘ 不计数」/「⊘ Not counted」，不显示 0。
14. 1440、1280、719、390 宽度下无页面级横向溢出；同一行卡片等高；键盘可操作；图表都有等价数据表；扫描器文本按纯文本渲染。
15. Findings 集中问题为卡片（宽约 212px）：每张显示中文名、原始 Rule / CVE、Application 数 · 待整改数 · 逾期数与涉及的 Application（单行），
    不显示修复方式；悬停或键盘聚焦卡片时提示列出中文名、Rule / CVE、计数、「修复：…」与全部涉及应用；一行横向滚动，默认 10 张，「其余 N 类」展开；
    点击卡片后列表按该 Rule / CVE 筛选，再次点击取消；隐患仍为一行芯片。
16. 人均整改耗时按人计算：双负责人的 Done Finding 两人各计一次；与人工按「各负责人耗时之和 ÷ 有 Done 的负责人人数」计算的结果一致。
17. Dashboard Admin、IT 主管与安全管理员能从 Findings 筛选卡的「批量调整 SLA」打开对话框（只勾选一个即改一个 Application）；分组头没有「SLA 设置」按钮，
    只在偏离默认时显示只读「SLA 已调整」；应用负责人看不到「批量调整 SLA」，调用 `PUT sla-policy` 返回 403；天数越界、原因为空返回 422；过期 `row_version` 返回 409。
18. 保存应用 SLA 设置后，该 Application 的 To do 到期日按 max(首次发现日, 起算日) + 天数重算，Done 的按期 / 逾期结果不变；
    分组头、指标带、Overview、Reports 与 Applications 的已逾期 / 即将到期一致；对话框预览与保存结果一致；
    审计 `application.sla_policy_changed` 含前后值与原因；偏离默认时显示「SLA 已调整」。批量调整时所选每个 Application 都按同一设置重算并
    各写一条审计，预览为所选 Application 的汇总，任一失败则全部不生效。
19. 四个业务页面各有一条字段相同的页面筛选；在一页修改筛选后切换到其他页面，其他页面的筛选不变；从 Overview 钻取到 Findings 时，Findings
    以来源页条件为初始值，之后修改 Findings 不影响 Overview。
20. Reports & Audit 报告视图没有指标带与独立的「生成报告」卡；CSV / PDF 在页头，导出内容与本页筛选一致并写明范围。
21. 侧栏顶部为 CSOP 标志，其下「安全扫描工作台」为 `--side-ink` 粗体并与标志左对齐，不显示「SSCC」（ADR 0028）；当前导航项、页面 `h1`、卡片区块标题与 Findings 摘要行名使用 `--brand*` / `--side-*` token；链接、按钮、严重度、状态与
    图表颜色与改动前相同。
22. Findings 页面顶部只有一张筛选卡：第一行为时间、应用、负责人、严重程度、问题状态、SLA 状态；第二行为搜索、快捷视图、清除筛选（有筛选时）、
    更多筛选、批量调整 Priority、批量调整 SLA；「更多筛选」展开扫描类型、工作流、发现时间；摘要与分组之间没有列表卡；问题列表标题行显示计数、排序、全部展开 / 收起与导出，
    勾选后不出现批量栏（ADR 0034 D4）；1280–1680px 视口首屏可见第一个 Application 分组。
23. Applications 的应用筛选可多选：按钮文案按全部 / 1–2 个 / 多个切换；勾选只改草稿，点「应用（n）」后才改变指标带、看板、应用列表与集中整改机会；
    「取消」、Esc 或点击弹层外丢弃草稿；三态「全选 / 取消全选」生效；没有勾选时「应用」禁用并提示「至少选择一个应用」；应用全部等同不筛选；
    URL 中 `application_id` 可重复；只选一个应用时钻取到 Findings 带入该应用，否则为全部。Overview、Findings、Reports 的应用字段仍为单选。
24. 整改看板按所应用的 Application 分节：没有看板自己的应用选择器；已接入分节按风险排序，未接入分节置底且没有 lane；所应用 ≤ 3 个时全部分节展开，否则只展开第一节；
    「全部展开 / 全部收起」生效；每节有自己的「下载整改包」，整改包只含本节 Application 的 Finding；每节两个 lane 默认各显示一张卡（待整改最紧急一张、已完成最近一张），
    「展开 N 个 / 收起」与「展开其余 N 个」只作用于本节；严重程度芯片与「只看逾期」作用于所有分节；点击指标带严重度格展开每个分节的待整改 lane；
    点击应用列表行展开并滚动到对应分节；Application Detail 的看板为一个始终展开的分节。
25. Reports & Audit 页头有「报告 / 审计」切换；两个视图卡片按 12 列 8 : 4 对齐、行内等高；报告视图只有周期对比与整改效率一行，没有已保存快照、覆盖周期或快照对比（第六轮评审），
    数字与人工计算一致；问题状态切换时周期对比按规则隐藏行；导出不生成快照，审计中出现对应的导出事件。
26. 审计视图不显示页面筛选带，有自己的时间（近 7 / 14 / 30 天）、操作人、事件类型、内容搜索；事件类型只有六类，扫描导入结果不出现；事件表默认 12 条、
    可再显示 12 条、底部显示「共 n 条 · 只追加」；审计活动的每日柱状图与按类型横向条与事件表的筛选结果一致，并可展开数据表。
27. 应用负责人的导航为「应用」（默认首页）与「报告与审计」（ADR 0027，Proposed）；报告视图的应用 / 负责人选项、数字与导出只含本人负责的 Application；
    审计视图只出现 `application_id` 属于本人范围的事件与本人执行的事件，看不到其他人的登录与权限事件；请求范围外的 `application_id`（报告、导出或审计）返回 404。
28. 第七轮评审（ADR 0028）：Overview 与 Applications 的严重 / 高危 / 中危三格合计占指标带一半，Overview 上其右边缘与「应用风险趋势」卡片右边缘的偏差 ≤ 1px；
    1366–1920px 视口、中英文下指标带没有被截断的标签、数值或环比；悬停严重度格保留严重度底色；「应用风险趋势」悬停浮窗在任意期间都完整位于图表内；
    安全问题「问题列表 / 扫描运行」与报告与审计「报告 / 审计」切换按钮高 34px、`--fs-md`；侧栏宽 240px，折叠时只显示圆形标志。

## 测试策略

* 前端：两种语言渲染快照与缺 key 断言；Overview 模块排除断言；趋势颜色跟随 Application（筛选前后 `series_slot` 不变）与钻取 URL；
  Findings 分组、摘要筛选、无整改包入口；负责人对话框校验与 409；指标带六态；看板 CVE 链接属性；集中问题卡片字段、提示内容、横向滚动与展开；页面筛选各页独立与钻取初始值；Applications 指标带为所应用 Application 的合计与标签后缀；
  批量调整 SLA 对话框（三角色可见、负责人不可见、分组头无 SLA 按钮、只选一个应用、校验、快捷选择、汇总预览、恢复默认、409）；Findings 单张筛选卡与列表标题行；
  Applications 应用多选（文案、草稿与「应用」、取消 / Esc / 点外丢弃、三态全选、空选禁用、可重复 URL 参数、钻取）；看板分节（排序、未接入置底、默认展开规则、
  全部展开 / 收起、行点击定位、分节整改包）、lane 折叠与展开、钻取展开全部待整改 lane；
  Reports & Audit 两视图切换、8 : 4 网格、周期对比隐藏规则、没有快照卡、导出只写审计；审计筛选、六类事件与活动图；应用负责人的导航、报告范围与审计范围。
* 后端：risk-series 与 Finding 生命周期一致性（任意时点 To do 数与 `status_history` 重放一致）；人均整改耗时（双负责人各计一次、
  一人修完全部、跨 Application 合计、无 Done、例外关闭）；Findings 摘要确定性与引用完整性；未接入 Application 在各接口的 `null` 业务字段；
  知识库匹配顺序与回退；Owner Scope 404；`PUT owners` 403 / 409 / 422；`PUT sla-policy`（批量；单个接口若保留同样覆盖）403 / 404 / 409 / 422、批量全部成功或全部失败、到期日重算（起算日前后两类
  Finding、Done 不改写）、审计前后值、预览与保存一致；`remediation-dashboard` 多个 `application_id` 与 Owner Scope 交集、合计指标与分节；报告周期对比 / 整改效率口径、
  导出审计；审计事件类型归类与过滤；应用负责人的 `GET /api/reports`、导出与 `GET /api/audit-events` 只含本人范围，范围外 `application_id` 404，看不到他人无 Application 的登录事件（ADR 0027）。
* 浏览器：四种角色 × 两种语言 × 四个宽度。

## 工单

| # | 工单 | 阻塞于 | 验证方式 |
|---|---|---|---|
| 1 | 最小闭环：i18n 基础（字典、切换、持久化、`<html lang>`）+ 共用指标带（扩展 `kpis`、人均整改耗时）+ 页面筛选组件（各页独立状态与 URL 参数）+ 数据更新与自动刷新 | Spec 0010 #2 | 前端双语测试 + API 契约 + 口径测试 |
| 2 | 应用风险趋势：`risk-series` API + 全量着色折线、标签轨、高亮与钻取 | 1 | 一致性测试 + 浏览器 |
| 3 | 应用列表分组表头、色样联动、筛选、排序 | 1、2 | 前端测试 + 浏览器 |
| 4 | 知识库与 Finding 中文说明（列表短名、详情四段、CVE 外链） | 1 | 匹配 / 回退测试 |
| 5 | 热点、AI 风险总结、运行异常（结论句 + 引用） | 2、4 | 确定性与引用测试 |
| 6 | Findings：筛选卡（页面筛选 + SLA 状态 + 列表筛选）、摘要（集中问题卡片与提示 + 隐患芯片）、问题列表标题行、按 Application 分组列表、分组头负责人编辑 | 1、4、5 | 前端测试 + RBAC 负测 + 浏览器 |
| 7 | Applications 页面筛选（应用多选，草稿 + 应用）、所应用 Application 合计的指标带、按 Application 分节的看板（lane 折叠、分节整改包）、AI 总结、整改包多选与双语指南 | 1、4、5、Spec 0010 #6 | Scope 负测 + ZIP 内容快照 |
| 8 | 接入状态显示（Findings 筛选、Applications 应用筛选与未接入分节、应用列表、权限门户） | 1、6、7 | 前端测试 + 浏览器 |
| 9 | 详情页、Reports & Audit 双语与页面筛选（报告 / 审计两视图、8 : 4 网格、周期对比、整改效率、审计事件与活动；删除报告指标带与生成报告卡）、视觉清理；token 迁移（含 D15 侧栏与标题色） | 1–8 | 全页浏览器核对 |
| 10 | 应用 SLA 设置：批量 `PUT sla-policy`、预览接口、到期日重算、审计、筛选卡「批量调整 SLA」入口、「SLA 已调整」只读标识；单个接口按未决结论保留或删除；PRD §10.3 与 sla-policy.md 同步 | ADR 0024 D13 批准、6 | 后端重算与审计测试 + RBAC 负测 + 浏览器 |
| 11 | 应用负责人访问 Reports & Audit（ADR 0027）：导航、报告与导出按 Owner Scope、审计按 `application_id` 与本人操作过滤、范围外 404；与 Application 相关的写操作补齐 `audit_events.application_id` | ADR 0027 批准、9 | RBAC 负测 + 浏览器 |

## 实施记录（2026-11-20）

工单 1–11 已实施（后端 `sscc/analytics/` `sscc/knowledge/` `sscc/applications/` `sscc/api/*`，前端 `frontend/src/`）。
页面在 1440 / 1280 / 719 / 390 px 与中英文下用浏览器核对。未决项按「建议」列落地，另有以下实现决定：

| 项 | 实现 |
|---|---|
| SLA 单位 | PRD §10.3 香港工作日：严重 1、高危 5、中危 15、低危 30；对话框、「SLA 已调整」提示与到期日都按工作日，不用原型的日历日 |
| SLA 接口 | 只有批量 `GET /api/applications/sla-policy/preview` 与 `PUT /api/applications/sla-policy`（全部成功或全部失败，逐 Application 乐观锁与审计）；单个 Application 的 SLA 接口不实现 |
| 人工字段 | 优先级、预计完成、工作说明、处理中统一走 `PATCH /api/findings/{id}`（`row_version`，未知字段 422）；批量走 `POST /api/findings/bulk`，每个 Finding 带勾选时的 `row_version`，任一过期 409 且全部不写入；不设单独的优先级 / 工作说明接口。ADR 0034 起（待实施）：Priority 改为按「应用 × 严重级别」推导、Finding 上只读，`POST /api/findings/bulk` 删除 |
| 人均整改耗时 | 按 Finding 确认 Done 时记录在响应周期上的 Owners 计算（`owner_oids`），之后不随负责人变更改写 |
| 「长时间未运行」 | 只用于某 Pipeline 的最近一次 Run（Scan Runs 总览、Run Detail）；Finding Detail「相关运行」与历史运行列表按每次 Run 自身结果显示 |
| Run Detail 数据数量 | 未计入的 Run 显示「原始 n 条 · 导入 ⊘ 不计数」，不显示导入条数 |
| Application Detail 看板 | 与原型一致：已完成 lane 取近 60 天；指标带「本期完成」仍按本月 |
| 审计 | 六类事件按原型归类；「应用」不作独立筛选字段，内容搜索可命中；行展开（前后值、Request ID）未实现，留作后续工单 |
| 看板分节 | 不分页；折叠分节只用头部计数，展开分节时取 AI 一句话与 lane 卡片 |
| 应用多选 | 只在 Applications；其余三页单选 |
| 自选时间 | 开始日晚于今天或晚于结束日返回 422；结束日晚于今天时截到今天；日期框最大值为今天 |
| 第七轮评审（ADR 0028） | 标志由公司提供的 JPG 去白底生成 `frontend/src/assets/csop-logo.png` / `csop-mark.png`；指标带用 CSS subgrid 共用三行，不支持的浏览器退回各格自排；浮窗用 `useLayoutEffect` 测量后定位；原型未同步 |
| 数据库 | 本地 SQLite `backend/sscc-v2.db`（`.gitignore`），线上 SQL 通过 `SSCC_DATABASE_URL` 配置后跑同一基线迁移 `20261120_0001_v2_baseline`（revision `v2_0001`，取代旧 0001–0005；旧库升级时报找不到 revision 而不会被误认为已是最新；生产前切换，不迁移旧数据） |

## 未决

| 问题 | 建议 | 谁定 |
|---|---|---|
| 应用列表的「已完成」口径：所选时间范围内完成，还是累计完成 | 所选时间范围内，与指标带「本期完成」一致 | 产品 |
| 人均整改耗时在负责人变更后归属谁 | 按 Finding 确认 Done 时该 Application 的 Owners 计算，之后不随负责人变更改写 | 产品 |
| 应用 SLA 设置的到期日单位 | 原型按日历日 7 / 30 / 60 / 90 计算，PRD §10.3 为 1 / 5 / 15 / 30 个香港工作日；正式实现沿用 PRD 单位，对话框单位与公司默认值跟随 PRD 最终口径 | 安全 / IT |
| 应用 SLA 设置的生效范围：对当前 To do 追溯生效、Done 不改写（角色已在第四轮评审确定为 Dashboard Admin、IT 主管、安全管理员） | 按此默认值实现 | 产品 + 安全 |
| 批量调整 SLA 是否需要二次确认（一次影响多个 Application） | 预览已汇总影响且原因必填，不另加确认框；若安全要求，再加「我确认影响 n 个应用」勾选 | 安全 |
| 链接色 `--accent-strong` 与标题品牌蓝 `--brand` 是否统一 | 本轮只改侧栏与标题（评审要求）；统一需另行决定 | 产品 + 设计 |
| 应用 SLA 设置与「降低不延长原 SLA」的关系 | ADR 0024 D13 批准后，应用 SLA 设置是唯一可延长到期日的受控入口；Priority 不改变到期日（ADR 0034 D3） | 产品 + 安全 |
| 知识库由谁维护、缺词多久补齐 | Security Admin 维护，随 PR 评审；新 Rule 上线 5 个工作日内补齐 | 安全运维 |
| Excel 清单中的其余 Application（New Bight system、CSOP Website 等）何时接入 | 原型中以演示数据展示；正式接入另走 Registry 与 Spec 0010 首期范围变更 | IT 主管 |
| 应用多选是否推广到 Overview、Findings、Reports & Audit（第五轮评审只改 Applications；页面设计说明 §4.3 已写「一个或多个 Application」） | 暂不推广，四页先按第五轮原型实现；评审要求统一时再改，同时把对应页面接口的 `application_id` 改为可重复 | 产品 |
| 单个 Application SLA 接口 `PUT /api/applications/{id}/sla-policy` 与其预览的去留（第五轮评审后无界面入口） | 删除，只保留批量接口与批量预览，减少接口面；rbac-matrix 与 PRD §11 同步删去 | 产品 + 安全 |
| 审计事件类型的归类：原型把应用 SLA 设置归「问题处理」，负责人与应用配置变更归「登录与权限」 | 按原型归类；如安全要求把配置类变更单列，再增加第七类 | 安全 |
| 审计筛选是否保留「应用」字段（ADR 0024 D14 第四轮与页面设计说明 §10.4 有，第五轮原型没有） | 保留为内容搜索可命中的对象；评审确认后再决定是否恢复为独立字段 | 安全 + 产品 |
| 审计事件行是否保留展开查看前后值与 Request ID（页面设计说明 §10.4 有，第五轮原型未画出） | 保留行展开，内容按角色可见范围显示 | 安全 |
| 应用全部 Application 时看板分节较多（第六轮评审）：是否分页或按需加载 | 不分页；折叠的分节只取头部计数，展开分节时再取 AI 一句话与 lane 首张卡 | 产品 + 前端 |
