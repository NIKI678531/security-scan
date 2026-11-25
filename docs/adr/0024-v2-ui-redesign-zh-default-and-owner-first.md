# ADR 0024 — v2 界面重设计：简体中文默认、Overview 应用风险趋势与 Owner 整改优先

* Status: Accepted（2026-11-20，随 [Spec 0011](../specs/0011-v2-ui-redesign-and-i18n.md) 批准；提出于 2026-11-18；2026-11-19 修订 D2、D6、D7、D8，新增 D10–D12；同日第三轮评审修订 D6、D11，新增 D13；同日第四轮评审修订 D6、D7、D10、D13，新增 D14–D15；2026-11-20 第五轮评审修订 D6、D7、D10、D13、D14；同日第六轮评审修订 D7、D10、D14）
* Superseded in part（2026-11-24）：D7 整改看板所在页面与 D10 Applications 指标带、D14「Applications 的 Application 字段多选、其余页单选」由
  [ADR 0030](0030-overview-hosts-remediation-board.md) 取代（看板与多选移到总览，Applications 页删除）；D13 中应用 SLA 设置的角色列表由
  [ADR 0031](0031-three-roles-configurable-permissions-and-scope.md) 的 `set_application_sla` 功能权限取代。其余决定不变
* Related: [ADR 0011](0011-design-system.md)、[ADR 0014](0014-application-ownership-replaces-assignment.md)、
  [ADR 0022](0022-v2-page-boundaries-and-access.md)、[ADR 0023](0023-application-remediation-actions.md)、
  [ADR 0025](0025-scan-onboarding-status-and-page-data-boundaries.md)、[ADR 0027](0027-owner-access-to-reports-and-audit.md)、
  [Spec 0010](../specs/0010-v2-functional-scope-and-page-access.md)
* Supersedes（批准后生效）：ADR 0022 Decision 2 中 Overview 独立「趋势」模块的形态；PRD §6.1 Application List 的
  「重要等级」列与按重要程度排序；PRD §6.1 / §16.4、Spec 0010、[页面设计说明](../design/sscc-v2-page-design-spec.md) §4.6
  中「整改耗时」取中位数（P90、样本数）的口径；design-system.md「界面语言英文」；`tokens.css` 中 `--series-2` / `--series-3` 的取值；
  D13 批准后：PRD §10.3 与 [sla-policy.md](../sla-policy.md) §2–§3 中「降低不延长原 SLA」「只有扫描事实启动、结束时钟」的条款，
  仅在应用 SLA 设置时让位；D14：ADR 0022 Decision 2、PRD §5.1 / §6.1、Spec 0010 与页面设计说明 §2.3 / §4.3 中
  「全局筛选」「钻取保留筛选」的口径（改为每页独立的页面筛选）；第五轮评审：Spec 0010 §Findings「列表内的搜索、SLA、扫描类型、
  Workflow、发现时间」的位置（并入页面顶部的一张筛选卡）与页面设计说明 §5.2–§5.3 的列表工具栏、§10.2–§10.4 的报告 / 审计布局、
  审计筛选与事件分类；第六轮评审：报告快照库移出范围——Spec 0010 §Reports & Audit「每次生成保存数据快照…可按日期查找、重新下载」
  与验收 16 的快照 / 重新下载部分、PRD §5.1 N4 / §6.7 / §14.3 R7 的「快照」、页面设计说明 §10.3 的 Snapshot library 与
  Snapshot comparison（连同第五轮新增的覆盖周期与快照对比）；页面设计说明 §7.2 / §7.3 / §7.5 中「指标带只统计整改看板所选 Application」与
  看板嵌在 Application 列表展开行中的布局（改为按所应用 Application 分节的独立看板）。
  应用负责人访问 Reports & Audit 的变更由 [ADR 0027](0027-owner-access-to-reports-and-audit.md) 记录
* 原型：[docs/design/prototype/index.html](../design/prototype/index.html)

## Context

v2 原型（index111）按 Spec 0010 把 Overview、Findings、Applications 的模块都摆上了页面，但评审发现：

* Overview 的 Risk trend 只给全公司一条曲线，看不出是哪个 Application 在变坏；Application risk matrix 用「重要程度 × 暴露」
  定位，又依赖一个尚未维护的重要程度字段。
* 热点、AI 总结、运行异常三块形态各异，管理者要逐块阅读才能得出结论。
* Applications 把整改看板放在第五屏，Owner 打开页面先看到的是 KPI 和管理矩阵；Finding 只显示扫描器原文
  （如 `pillow@10.2.0 (requirements.txt)`），Owner 需要自己查 CVE 才知道要做什么。
* 使用者以中文为主，界面全英文。
* 现有图表分类色 `#0875e1 / #1d9447 / #e76b00` 未通过色盲区分校验，且 series-3 与 High 严重度色相同，违反「severity 色只表达严重度」。
* 原型在 Findings 批量栏放了整改包入口，与 ADR 0023 冲突。

2026-11-19 第二轮评审：

* 风险矩阵的三种视图里只有折线被使用；折线只给前 3 个 Application 着色，其余灰线无法辨认是哪个 Application。
* Findings 顶部三张分析图与下方列表重复，问题仍是一张平铺长表，看不出每个 Application 的负担和负责人。
* 指标带各格权重相同，严重度不突出；三个页面的指标带位置和格子不一致；Overview 各卡片高度参差。
* 整改耗时的中位数 / P90 口径不易解释，管理者要的是「每个负责人平均花在整改上的时间」。
* 页头的「快照」与扫描快照、报告「已保存快照」同名；Findings 与权限门户不显示数据更新时间。

2026-11-19 第三轮评审：

* Findings 的两行摘要占了半屏，分组列表被压到第二屏；摘要只需约 20% 的页面高度。
* 管理者需要在 Findings 分组头直接调整某个 Application 的逾期规则：按严重程度批量修改到期天数，并指定逾期从哪一天开始计算。
* 人均整改耗时确认严格按人计算：同一 Application 的两位负责人各自计入，不论实际由谁修复。

2026-11-19 第四轮评审：

* 集中问题压成芯片后看不到修复方式和涉及的 Application，要求恢复卡片布局（左侧行名列，右侧结论句 + 横向滚动的卡片）。
* 应用 SLA 设置要开放给 IT 主管与安全管理员，并在 Findings 列表顶端提供一次调整多个 Application 的入口。
* 指标带同时突出五格，严重度仍不够醒目：只突出严重、高危、中危三格，其余格放在后面、不突出。
* Reports & Audit 的指标带与周期对比重复；Applications 的指标带统计全部应用，与下方整改看板所选的 Application 对不上。
* 「全局筛选」让一个页面的选择影响其他页面；要求四个业务页都有与 Overview 相同的筛选带，各页独立。
* 侧栏与各级标题的颜色改用 DESIGN (2)（CSOP 内部设计系统）的品牌蓝，其余颜色不变。

2026-11-20 第五轮评审：

* Findings 的集中问题卡片因「修复：…」一行偏宽偏高；修复方式与涉及的全部 Application 放在提示中即可。
* Findings 有页面筛选带和列表卡两张筛选卡，1280–1680px 视口首屏看不到第一个分组；要求合并为页面顶部的一张筛选卡。
* 分组头的「SLA 设置」与列表卡的「批量调整 SLA」重复；SLA 只保留一个入口。
* Applications 的整改看板一次铺开多张卡片（「再显示 8 个 / 6 个」），页面过长；要求 lane 默认折叠。Applications 需要同时查看多个 Application。
* Reports & Audit 按[页面设计说明](../design/sscc-v2-page-design-spec.md) §10 分为报告 / 审计两个视图；卡片边缘要对齐，周期对比、整改效率、
  快照与审计活动要用图形表达。
* 原型同时加入登录页、侧栏当前登录人与「退出登录」、权限门户「添加用户」：登录页与测试账号（ADR 0026 / Spec 0012，Proposed）：
  CSOP 企业账号（@csopasset.com）登录；测试阶段一个测试账号；之后由权限门户开通权限。不在本 ADR 决定。

2026-11-20 第六轮评审：

* Reports & Audit 的「已保存快照」（含覆盖周期条带）与「快照对比」两卡删除；报告视图只保留周期对比与整改效率；CSV / PDF 导出
  不再生成快照，仍写审计。
* 报告与审计开放给应用负责人，只含本人负责的 Application（[ADR 0027](0027-owner-access-to-reports-and-audit.md)，Proposed）。
* Applications 的应用多选改为先勾选草稿、再点「应用」生效；第五轮的「已接入」快捷选择与「最后一项不可取消」取消。
* 整改看板自己的应用选择器与页面筛选的应用多选重复：看板改为按页面筛选应用的 Application 分节列出，指标带改为这些 Application 的合计。
* 登录页按 ResearchFlow 的居中卡片布局修订（ADR 0026 / Spec 0012 第六轮，Proposed），不在本 ADR 决定。Findings 本轮不变。

## Decision

1. **界面默认简体中文，可切换英文。** 语言选择保存在浏览器本地并同步 `<html lang>`；服务端生成的叙述文本按请求语言返回。
   扫描器原文、Rule ID、CVE、路径、Run ID 和人名不翻译。界面中文术语对照写入 CONTEXT.md 与 `vocab.ts`。
2. **Overview 以「应用风险趋势 + Application 列表」取代 Risk trend。** 应用风险趋势只有折线一种视图，按时间范围展示每个已接入
   Application 的所选指标；可按时间范围、指标与严重程度筛选。矩阵、堆叠柱视图与数量阈值删除；不再单设全公司趋势图卡。
   独立的 Remediation rate 图卡删除，整改率保留在指标带和 Application 列表中。
3. **Overview 的 Application 列表删除重要等级列。** 采用分组表头：整改进度（待整改 / 已完成 / 整改率）与待整改等级（严重 / 高危 / 中危）。
   Low 不单列，只计入待整改总数；未接入扫描的 Application 显示「未接入」，数字位置显示 `—`，不显示 0。
4. **热点问题、AI 风险总结、运行异常统一为「一句结论 + 列表」。** 结论句中的数字、Application 和问题都可点击；每条结论附引用的
   Finding / Run ID，可直接进入原始记录核对。AI 风险总结额外说明全公司隐患：未接入扫描、长期未运行或结果不可用的范围。
5. **AI 风险总结与 Finding 中文说明由规则模板 + 内置知识库确定性生成，不调用外部 LLM。** 知识库按 Rule、CVE、组件维护
   中英文说明、风险、修复方式与参考链接，随代码评审发布；同一输入产生同一输出，记录生成时间、筛选条件与引用 ID。
   知识库未覆盖时回退到扫描器原文并标注「暂无说明」，不得编造。
6. **Findings 自上而下为筛选卡（D14）、「集中问题 / 隐患」摘要、问题列表标题行与按 Application 分组的 Finding 列表。** 分析卡（分诊矩阵、工作量矩阵、风险构成）删除。
   第五轮评审取代第四轮的「页面筛选带 → 摘要 → 列表卡 → 分组」：只保留页面顶部一张筛选卡，摘要与分组之间不再有列表卡，分组列表上移约 150px，
   1280–1680px 视口首屏可见第一个分组。
   * 摘要两行共用左侧行名列（行名、大号数字、单位），右侧为一句结论与该行内容。第四轮评审取代第三轮的「约占视窗高度 20%、
     第二行为紧凑芯片」：集中问题恢复为卡片，摘要高度以卡片一行为准。
   * 集中问题：同一 Rule / CVE 出现在 ≥ 2 个 Application 的问题，按待整改数排序；一行可横向滚动的卡片，每张显示严重程度图形与中文名、
     原始 Rule / CVE、「n 个应用 · n 个待整改 · n 逾期」和涉及的 Application（单行截断）；默认前 10 张，其余以「其余 N 类」展开为网格；
     点击卡片即按该 Rule / CVE 筛选列表，再次点击取消。第五轮评审取代第四轮的卡片内「修复：…」行：卡片不再显示修复方式，宽约 212px
     （原 252px）、少一行；悬停或键盘聚焦卡片时的提示依次列出中文名、Rule / CVE、「n 个应用 · n 个待整改 · n 逾期」、「修复：…」与
     「涉及应用：…」（全部）。
   * 隐患：未接入、超期未运行、结果未计入三类覆盖盲区，口径同 D4；仍为一行紧凑芯片：类别标签加条目链接，原因放在提示中；
     点击未接入项定位到该 Application 分组，点击运行项进入 Run Detail。
   * 两行均由 D5 的生成器产生并附引用，跟随筛选卡的时间、应用、负责人与严重程度。
   * 筛选卡（第五轮评审取代第四轮的「列表卡两行」）：第一行六个字段——时间、应用、负责人、严重程度、问题状态、SLA 状态（SLA 状态由原列表卡移入）；
     第二行为搜索（占两列宽）、快捷视图（全部 / 严重和高危 / 已逾期 / 即将到期 / 最近完成）、清除筛选（有筛选时出现）、「更多筛选」与
     「批量调整 SLA」（D13）；「更多筛选」展开第三行：扫描类型、工作流、发现时间。原列表卡的筛选功能全部保留。
   * 问题列表标题行（无卡片）：「问题列表」标题与「共 n 个问题 · n 个应用」，右侧为排序、全部展开 / 收起与导出当前结果；勾选 Finding 后
     批量栏出现在标题行下方。
   * 分组头：Application 名称、负责人芯片、严重 / 高危 / 中危 / 低危计数（放大显示，0 仍显示 `0`）、待整改与已完成两个计数圆、
     已逾期、即将到期、最近到期日和运行异常标签；不显示 In progress，「处理中」仍只是 Finding 行内的工作信号。
   * 组内列与原列表相同，去掉 Application 与负责人两列；默认显示最紧急的 5 条，可原位展开其余。
   * 未接入 Application 始终列在分组末尾，显示「未接入」与 `—`（ADR 0025）。
   * 分组头的负责人芯片对 Dashboard Admin 提供编辑入口，调用 `PUT /api/applications/{id}/owners`：每个 Application 1–2 人，
     带 `row_version`，写 `application.owners_changed`；其他角色只读（ADR 0014）。
   * 分组头只在 SLA 偏离公司默认时显示只读「SLA 已调整」标签，见 D13；第五轮评审删除分组头的「SLA 设置」按钮。
   * 整改包入口不在 Findings（重申 ADR 0023）。
7. **Applications 自上而下为页面筛选带（D14）、指标带、整改看板、Application 列表、集中整改机会。** 指标带统计页面筛选所应用的全部
   Application 的合计（D10；第六轮评审取代「只统计看板当前选中的 Application」）。看板只有 To do / Done 两个 lane，每个 Application 的
   头部是该 Application 的一句 AI 风险总结；To do 卡片以中文说明为主文，原始包名和位置为次要信息，CVE 编号链接到 NVD（新窗口、
   `rel="noopener noreferrer"`）；卡片可多选生成整改包，授权边界仍是单个 Application（ADR 0023）。
   * 看板按 Application 分节（第六轮评审取代看板标题旁的 Application 选择器）：列出页面筛选所应用的每个 Application，已接入的按风险从高到低，
     未接入的置底并显示「未接入」与负责人芯片、没有 lane。每节头部为折叠开关、名称、负责人芯片、「待整改 n · 已逾期 n · 已完成 n」与本节自己的
     「下载整改包」（整改包从不跨 Application，ADR 0023）；展开后为该 Application 的 AI 一句话与 To do / Done 两个 lane。
   * 看板头部为标题、「n 个应用」与全部展开 / 全部收起；严重程度芯片与「只看逾期」作用于所有分节。默认：所应用的 Application ≤ 3 个时全部
     分节展开，否则只展开第一节。点击 Application 列表的行展开并滚动到该 Application 的分节。Application Detail 使用同一组件，只有一个始终
     展开的分节。
   * 两个 lane 默认折叠（第五轮评审取代「再显示 8 个 / 6 个」分页；第六轮按分节各自展开）：待整改 lane 只显示按紧急度排序后最紧急的一张，
     已完成 lane 只显示最近完成的一张；lane 头右侧为「展开 N 个 / 收起」，折叠时 lane 底部另有「展开其余 N 个」行。点击指标带严重度格钻取到看板时
     展开每个分节的待整改 lane（第六轮评审取代「切换看板 Application 或点击应用列表行时两个 lane 恢复折叠」）。
   * 页面筛选的「应用」字段为多选（第五轮评审；第六轮改为草稿 + 「应用」，见 D14），所应用的范围决定指标带、看板分节、应用列表与集中整改机会。
8. **图表分类色为 6 个非严重度色相 × 实线 / 虚线。** 依次为 `#0875e1 / #159a72 / #6250d6 / #c2418a / #008300 / #0e8fa8`，按此顺序通过
   dataviz 相邻对校验（亮度带、色度、CVD 最差 ΔE 12.9、正常视觉最差 ΔE 19.5、对比度）；第 7–12 个 Application 使用同色虚线。
   * 所有已接入 Application 都着色；颜色按 Application 登记顺序固定，跟随 Application，不随排名或筛选重新分配。
   * 识别不只靠颜色：折线右侧标签轨为每个 Application 放一枚标签（色样、名称、当前值），按当前值排序并以引线连到线尾；
     悬停或聚焦标签 / 折线时高亮该线、其余变淡，点击可固定高亮多条。
   * Overview Application 列表行首显示同色色样，悬停行即高亮对应折线；未接入行无色样。
   * 已知冲突：`#0875e1` 与低危 `#1682ed` 的 ΔE 仅 3.8。缓解：图内不绘制任何严重度色，标签轨与提示框承担识别；评审中出现混淆再调整。
9. **中文排版。** 正文字号下限 13px（`--fs-sm` 由 12.5px 调为 13px），CJK 回退字体加入 PingFang SC、Microsoft YaHei UI、Noto Sans SC；
   中文不使用负字距。
10. **Overview 与 Applications 共用一条指标带；Reports & Audit 不显示指标带。** 高度不超过原指标带，每格仍为标签 / 数值 / 环比三行。
    * 主格只有严重 / 高危 / 中危三格，放在最前，各占 1.4 份宽（Applications 为 1.3 份），数值 28px；`--sev-*-bg` 底、严重度色 3px 顶边、
      `--sev-*-ink` 数值；第三行为环比与该等级已逾期数。
    * 次格依次为低危、待整改、（仅 Applications：即将到期）、已逾期、本期完成、整改率、人均整改耗时，各占 0.8 份宽，数值 20px，白底、正文色；
      低危只在标签前保留严重度图形，不再有底色与顶边；待整改格不再有严重度构成条。主格与次格之间用 `--hairline-strong` 分隔。
    * Applications 的指标带统计页面筛选所应用的全部 Application 的合计，即下方看板列出的同一组 Application（第六轮评审取代第四轮的
      「只统计整改看板当前选中的 Application，用看板选择器或点击应用列表行切换」）：标签为「整改概览」（应用负责人为「我的整改概览」），
      只应用一个 Application 时加「 · {Application}」，应用部分 Application 时加「 · 已选 n 个应用」，全部时不加；整改率按分子分母累加、
      人均整改耗时按 D11 在这组 Application 内计算；所应用的 Application 都未接入时全部显示 `—`；不再有「负责应用」格（第四轮评审取代第三轮的 11 格）。
      点击严重度、待整改或已逾期格筛选下方看板的全部分节。
    * Reports & Audit 删除指标带（第五轮评审不变）：报告视图的「周期对比」与「整改效率」两卡已给出本期 / 上期数字。
      页面结构（第五轮评审，对齐页面设计说明 §10 的报告 / 审计两个视图；第六轮评审修订）：
      * 页头右侧依次为「数据更新 … HKT」、「报告 / 审计」分段切换（与 Findings「问题列表 / 扫描运行」同一控件）与报告视图的 CSV / PDF。
      * 两个视图使用同一个 12 列网格，每行 8 : 4 分栏；所有卡片左右边缘对齐，行内等高。
      * 报告视图（页面筛选带不变）只有一行：「周期对比」(8) +「整改效率」(4)。第六轮评审删除第五轮的第二行「已保存快照」（含「覆盖周期」条带）与
        「快照对比」，页面设计说明 §10.3 原有的 Snapshot library 与 Snapshot comparison 一并移出范围：报告不再保存快照、不提供按日期重新下载或
        两快照比较，周期之间的比较由「周期对比」的本期 / 上期给出。
      * 周期对比：「待整改构成」为本期、上期两条按严重度分段的堆叠条（上期同色相、降低不透明度，段间 2px 表面色间隔），下方四格为严重 / 高危 /
        中危 / 低危的本期数、上期数与变化；「数量变化」为待整改、已逾期、本期新增、本期完成四行哑铃图（上期空心点 → 本期实心点，共用一个刻度），
        每行显示上期数、本期数与变化，变化颜色按是否变坏。问题状态为「已完成」时隐藏构成与待整改 / 已逾期两行，为「待整改」时隐藏本期完成行。
      * 整改效率：整改率大数字、上期值与百分点变化、进度条（上期位置以刻度线标出）、本期完成 / 期初待整改 / 本期新增三格；人均整改耗时（天）、
        上期值与变化（中性色，D11）、负责人数 / 合计天数 / 本期完成三格。所选范围内没有已接入 Application 时显示 `—`；本期没有完成时显示「本期没有完成的问题」。
      * CSV / PDF 按报告视图筛选导出并写审计，提示「导出内容与当前筛选一致，已写入审计」；第六轮评审取代第五轮的「每次导出新增一条『导出』快照」。
      * 审计视图（不显示页面筛选带）：自己的筛选带（时间：近 7 / 14 / 30 天；操作人；事件类型；内容搜索），第一行「审计事件」(8) +「审计活动」(4)。
      * 审计事件表：时间、操作人（头像 + 姓名 + 当时角色；系统服务用图标）、事件类型标签、内容、编号；默认 12 条，「再显示 12 条」；底部「共 n 条 · 只追加」。
      * 事件类型为登录与权限、问题处理、整改包、导出、提醒、门禁与重放六类，与页面设计说明 §10.4 的审计范围一致（取代原型此前的「数据导入 /
        问题处理 / 权限与负责人 / 导出 / 重放与门禁」）；扫描导入结果是 Run 记录，审计视图不再显示。
      * 审计活动：事件总数与时间范围；每日事件柱状图（今天用强调色，其余浅蓝；悬停显示当日各类型数量；下方「查看数据表」）；按类型的横向条
        （单一色相，按数量排序）。
      * 应用负责人（第六轮评审，[ADR 0027](0027-owner-access-to-reports-and-audit.md)，Proposed）看到同样的两个视图：报告视图的应用 / 负责人选项、
        数字与导出只来自本人负责的 Application；审计视图只显示 `application_id` 属于本人范围的事件与本人执行的事件，操作人选项来自同一范围。
    * ≤ 1360px 时主格一行、次格一行；≤ 719px 时主格三列、次格两列。
11. **整改耗时改为人均整改耗时。** 单个 Finding 的整改耗时仍为本轮首次发现到有效扫描确认 Done 的天数，只计本期 Done，例外关闭不计；
    每位负责人的整改耗时 = 其负责 Application 本期 Done Finding 的整改耗时之和，双负责人的 Finding 两人各计一次；
    人均整改耗时 = 各负责人整改耗时之和 ÷ 本期有 Done Finding 的负责人人数。没有 Done 时显示 `—`；环比用中性色，不标好坏。
    口径严格按人（2026-11-19 确认）：Done Finding 计入其 Application 的每一位负责人，不区分实际由谁修复；一位负责人修完全部问题时，
    另一位负责人在该 Application 上的耗时同样短；每个人的合计覆盖其负责的全部 Application。本指标因此有意不采用 Spec 0005 与
    CONTEXT.md「Done findings under ownership」的「双 Owner 不重复计数」；该去重规则仍适用于组合计数（Done 数、To do 数等）。
12. **页头显示「数据更新 … HKT」。** Overview、Findings、Applications、Reports & Audit 与权限门户都显示最近数据更新时间，取代「快照」字样；
    页面 API 每 60 秒自动刷新，不改变筛选、分组展开状态与滚动位置；刷新失败时保留已显示数字并显示「更新失败」警示。
13. **应用 SLA 设置（Proposed，以下默认值待确认）。** 按 Application 调整逾期规则，只有一个入口：Findings 筛选卡第二行的「批量调整 SLA」，
    一次改一个或多个 Application；只改一个 Application 即在批量对话框中只勾选一个。第五轮评审取代第四轮的「两个入口」：分组头不再有
    「SLA 设置」按钮，单个 Application 对话框删除。
    * Dashboard Admin、IT 主管与安全管理员可修改（能力 `set_application_sla`）；应用负责人只读（第四轮评审取代「只有 Dashboard Admin」）。
    * 修改内容：严重 / 高危 / 中危 / 低危各自的到期天数（1–365），以及逾期起算日——「首次发现日」（默认）或
      「指定日期」。指定日期时，首次发现早于该日的 Finding 从该日起算，到期日 = max(首次发现日, 指定日期) + 天数；之后发现的
      Finding 仍从各自首次发现日起算。
    * 生效范围：所选 Application 当前的 To do Finding 与之后的 Finding；Done Finding 保留已记录的按期 / 逾期结果，不改写历史。
    * 对话框逐行显示公司默认值与调整后的天数、各等级受影响的 To do 数和实时预览（已逾期 x → y、即将到期 x → y）；原因必填；
      提供「恢复默认」。追加式审计 `application.sla_policy_changed`，记录修改前后的天数、起算日与原因。
    * 对话框顶部为应用范围：快捷选择「当前筛选」（默认，即 Findings 页面筛选命中的 Application）、「全部」、「已调整」、「全不选」，
      下面是每行带当前 SLA 与待整改数的 Application 勾选清单（只列已接入 Application，未接入的不提供 SLA 入口）；所选 Application 的设置相同时预填该设置，否则从
      公司默认开始；预览汇总所选 Application 的已逾期 / 即将到期变化；保存按钮显示 Application 数，未选择时禁用。
      提交 `PUT /api/applications/sla-policy` `{ items: [{application_id, row_version}], days, clock_start, reason }`：同一事务内全部成功或
      全部失败，任一 Application 不可见 404、`row_version` 过期 409；每个 Application 各写一条 `application.sla_policy_changed`，共享 request ID。
    * 单个 Application 接口 `PUT /api/applications/{id}/sla-policy`（及其预览）已无界面入口；保留或删除由 Spec 0011 未决项决定，建议删除以减少接口面。
    * 分组头在设置偏离公司默认时显示只读「SLA 已调整」标签，所有角色可见，提示中列出各等级天数、起算日、原因、操作人与时间。
    * 指标带、Overview、Reports & Audit、Applications 与通知都使用调整后的到期日，各页面口径一致。
    * 本决定与 PRD §10.3、sla-policy.md §2–§3 冲突：现行规则下降低优先级不延长 SLA，且只有扫描事实启动或结束时钟。
      批准后，这两处条款对「应用 SLA 设置」让位；Business Priority 变更规则本身不变。
14. **每个业务页面有自己的筛选带，各页独立（取代「全局筛选」）。** Overview、Findings（问题列表视图）、Applications、Reports & Audit
    （报告视图）的页头下方都是同一组字段与样式：时间（本月、近 14 天、本周、自选）、应用、负责人、严重程度、问题状态。
    * 第五轮评审：Findings 的页面筛选与列表筛选合并为一张筛选卡，第一行在五个字段后加 SLA 状态（D6）；Applications 的「应用」字段改为多选，
      按钮显示「全部应用」/ 1–2 个应用名 /「已选 n 个应用」。Overview、Findings、Reports & Audit 的应用字段仍为单选（是否统一为多选见 Spec 0011 未决）。
    * Applications 应用多选的弹层（第六轮评审取代第五轮的「勾选即生效、『已接入』快捷选择、最后一个勾选项禁用」）：搜索；三态「全选 / 取消全选」行与
      「已选 n / 总数」；按已接入 / 未接入分组的勾选清单（每项显示待整改数或「未接入」标签）；底部「取消」与「应用（n）」。勾选只改草稿，点「应用」
      才作用于页面；「取消」、Esc 或点击弹层外丢弃草稿。没有勾选时「应用」禁用并提示「至少选择一个应用」；应用全部等同不筛选。
    * 每页的值只作用于本页，互不同步；从导航切换页面不带走筛选。Findings 的问题状态默认「待整改」，其余页默认「待整改和已完成」；时间默认本月。
    * 钻取（如 Overview 指标带进入 Findings、Applications 指标带进入 Findings）时，把来源页的时间、应用、负责人、严重程度与钻取条件
      写入目标页的 URL 作为初始值；之后两页各自变化。从 Applications 钻取到 Findings 时，只选了一个应用则带入该应用，否则为全部应用（第五轮评审）。
    * 作用范围：Overview——指标带、应用风险趋势、应用列表、AI 风险总结、热点问题、运行异常；Findings——集中问题 / 隐患摘要与分组列表，
      时间按「所选期间内曾处于待整改」过滤；Applications——指标带（所应用 Application 的合计）、看板列出的 Application 分节、看板显示的严重程度与 lane（只选待整改或
      已完成时只显示对应 lane；已完成 lane 取所选期间内完成的问题）、应用列表、集中整改机会；Reports & Audit——周期对比、整改效率的
      本期 / 上期与 CSV / PDF 导出（第六轮评审删除已保存快照）。应用负责人的选项与数字只含本人负责的 Application（ADR 0027）。
    * Findings 的扫描运行视图与 Reports & Audit 的审计视图不显示筛选带；审计有自己的筛选带：时间（近 7 / 14 / 30 天）、操作人、事件类型、内容搜索
      （第五轮评审取代「日期、操作人、事件与应用筛选」；是否保留应用字段见 Spec 0011 未决）；应用负责人的事件与操作人选项限本人范围（ADR 0027）。
    * Reports & Audit 的「生成报告」卡并入筛选带：CSV / PDF 移到报告视图页头右侧，导出内容与报告视图筛选一致。
15. **侧栏与标题颜色采用 DESIGN (2)（CSOP 内部设计系统的品牌蓝）。** 只改侧栏与标题；链接、按钮、严重度、状态与图表颜色不变。
    * 新增 token：`--brand #2361ad`（白底 6.20:1）、`--brand-strong #163e73`、`--brand-soft #eaf1fb`、`--side-ink #1a1f2b`（16.47:1）、
      `--side-ink-2 #4a5568`（7.53:1）、`--side-line #e4e8ee`、`--side-fill #f6f8fb`。
    * 侧栏：品牌标记底色与「SSCC」字用 `--brand`；导航文字 `--side-ink`、图标 `--side-ink-2`、悬停底 `--side-fill`；当前页底
      `--brand-soft`，文字与图标 `--brand`；查看身份 / 语言区块底 `--side-fill`，标签与说明 `--side-ink-2`；侧栏分隔线 `--side-line`。
    * 标题：页面 `h1`、卡片区块标题与 Findings 摘要的行名用 `--brand`；区块标题前加 3px × 0.9em 的 `--brand` 竖线（DESIGN (2) 的
      SectionHeading）。对话框标题、Application 分组名与 lane 标题保持正文色，避免与可点击的链接混淆。
    * 已知差异：链接仍为 `--accent-strong #0067ce`，与标题蓝相近但不同；评审要求统一时另行决定。

## Consequences

* D13 批准后需同步修改：PRD §10.3（增加应用 SLA 设置与逾期起算日，说明与「降低不延长原 SLA」的关系）、sla-policy.md §2
  （到期日计算加入应用设置与起算日）与 §3（注明应用 SLA 设置是唯一可延长到期日的受控入口）、rbac-matrix（`set_application_sla`，已先行写入，
  第四轮改为 Dashboard Admin、IT 主管、安全管理员三角色）、`sla.py` 的到期日重算与审计。批准前 PRD §10.3 与 sla-policy.md 不改；
  PRD §6.2 已先行注明入口与角色（标注 Proposed）。
* 原型以日历日 7 / 30 / 60 / 90 计算到期日，PRD §10.3 为 1 / 5 / 15 / 30 个香港工作日；正式实现沿用 PRD 的单位，SLA 设置对话框的
  单位跟随 PRD 最终口径（见 Spec 0011 未决项）。
* PRD §6.1、§6.2、§6.5、§11，design-system.md §1、§3、§4、§7，CONTEXT.md 与 `vocab.ts` 在 Spec 0011 批准后同步修改；
  整改耗时口径已先行写入 PRD、Spec 0010 与页面设计说明。第四轮评审的 D6、D10、D13–D15 已按评审要求先行写入 PRD §5.1 / §6 / §11、
  Spec 0010、Spec 0011、页面设计说明、design-system.md、CONTEXT.md、rbac-matrix 与 UAT 脚本（均标注 ADR 0024，Proposed）。
  第五轮评审的 D6、D7、D10、D13、D14 同样先行写入上述文档（标注 ADR 0024 第五轮，Proposed）；第六轮评审的 D7、D10、D14 也已先行写入
  （标注 ADR 0024 第六轮，Proposed），并删除第五轮写入的快照库、覆盖周期与快照对比内容。
* D14：各页面接口按本页筛选传参（`GET /api/overview`、`GET /api/findings/summary`、`GET /api/findings/groups`、
  `GET /api/applications/remediation-dashboard`、`GET /api/reports`），服务端不保存跨页筛选状态；URL 参数按页面分开。
  第五轮评审：Applications 页面接口的应用参数改为可重复（`application_id=a&application_id=b`），缺省即全部；其余页面接口仍为单值，
  是否统一见 Spec 0011 未决。Findings 的 SLA 状态、搜索、快捷视图与更多筛选仍写入 Findings 的 URL 参数，位置变化不改变契约。
  第六轮评审：应用多选的草稿只在前端，点「应用」后才改变 URL 与请求。
* D7 / D10（第六轮评审）：Applications 的指标带按所应用 Application 的合计计算；看板接口需按这组 Application 返回分节（每节的计数、
  AI 一句话与两个 lane 的首张卡），展开分节或 lane 时按 Application 与 lane 取其余卡；整改包接口仍以单个 Application 为授权边界（ADR 0023）。
  看板不再有独立的 Application 选择参数。
* D13（第五轮评审）：界面只调用批量接口 `PUT /api/applications/sla-policy` 与批量预览；单个 Application 的 `PUT /api/applications/{id}/sla-policy`
  与其预览没有界面入口，保留或删除由 Spec 0011 未决项决定（建议删除）。审计事件、`row_version`、三角色权限与 rbac-matrix 的
  `set_application_sla` 不变，入口只剩 Findings 筛选卡的「批量调整 SLA」。
* D10（第五轮评审，第六轮修订）：Reports & Audit 以 `tab=reports|audit` 区分两个视图；`GET /api/reports` 返回周期对比（按严重度的本期 / 上期待整改，
  待整改、已逾期、本期新增、本期完成）与整改效率（整改率分子分母、期初待整改、本期新增；人均整改耗时、负责人数、合计天数）的本期 / 上期值。
  第六轮评审删除已保存快照列表、快照冻结与「导出」快照：不需要报告快照的存储与重新下载接口；CSV / PDF 导出只写导出审计（导出人、时间、
  筛选条件、角色范围）。`GET /api/audit-events` 为每条事件返回六类事件类型之一与操作人当时的角色，接受时间范围、操作人、事件类型与
  内容搜索，并提供「审计活动」所需的每日、按类型计数；扫描导入结果在 Run 记录中查看，审计视图不显示。登录、登录失败、锁定、
  退出登录、会话过期与添加用户事件归「登录与权限」，事件本身由 ADR 0026 / Spec 0012（Proposed）定义。应用负责人访问这两个接口与导出时
  按其 Application Scope 过滤，范围外的 `application_id` 返回 404（ADR 0027）。
* `GET /api/overview` 增加核心指标的分子分母与环比、Application 列表的 Done 与整改率、热点、AI 风险总结、运行异常；
  应用风险趋势使用独立的时间序列接口；Findings 增加摘要接口并使用按 Application 分组的列表接口。Finding 详情增加中文说明字段。
  具体契约见 Spec 0011。
* 指标与列表的整改耗时字段改为人均口径，需要按负责人聚合 Done Finding（双负责人各计一次）；负责人变更后的归属见 Spec 0011 未决项。
* `tokens.css` 增加 `--fs-kpi-lg`、`--fs-kpi-sm`、`--series-4` 至 `--series-6`、折线虚线样式与 D15 的 `--brand*` / `--side-*`
  （design-system.md 已先行记录 D15；其余 Spec 0011 批准后同步）。
* rbac-matrix 的 `maintain_application` 增加 Findings 分组头入口；Owner 维护仍只有 Dashboard Admin 可写；新增 `set_application_sla`（Dashboard Admin、IT 主管、安全管理员）。
* 知识库成为需要维护的资产：新 Rule / CVE 上线时，缺词率进入日常运维指标；回退文案保证页面不出现空白或伪造结论。
* 重要程度字段仍保留在 Application 配置中（Dashboard Admin 维护），但不再驱动 Overview 列表排序。
* 两套语言都要测试：前端测试分别以 `zh-CN` 和 `en` 渲染四个页面，断言没有未翻译的 key。
