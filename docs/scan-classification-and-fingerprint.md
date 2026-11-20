# CI / CD 扫描与漏洞状态判断（业务版）

* Status: Superseded before approval（状态由 [ADR 0021](adr/0021-source-independent-occurrence-fingerprint-and-series-state.md) / [Spec 0009](specs/0009-source-independent-fingerprint-and-series-state.md) 取代）
* 适合读者：Application Owner、管理者、审计及不熟悉软件开发流程的读者
* 技术实现：[ADR 0018](adr/0018-scan-provenance-and-coverage-aware-retest.md) · [Spec 0006](specs/0006-scan-provenance-and-fingerprint.md)
* 事实来源：[GitHub input contract](input-contract.md)（2026-11-03 核验快照）

> 本文只保留历史研究价值。当前 Fingerprint 是 Source-independent、位置级 `Rule + Finding + Location`；状态由
> 全部 active Scan Series Bindings 聚合，而不是单个 Run absence、PR 修复归因或 Coverage-aware retest。

## 1. 先记住：业务状态只有三个

图里出现的 Observation、Fingerprint、Preliminary、Official、head SHA 都**不是漏洞状态**。
给业务人员看的状态只有下面三个：

| 状态 | 白话解释 | 什么时候进入 |
|---|---|---|
| **To do（待处理）** | 已确认有一个需要跟进的正式漏洞，但还没有实际修复动作 | 正式扫描首次发现漏洞；或已完成的同一漏洞再次出现 |
| **In progress（处理中）** | 已有机器证据表明某个 PR 使 X 在候选代码中消失；也包括等待合并、部署和复测 | Comparable PR Scan Pair 通过确定性集合差分后自动关联 PR；之后在正式验证通过前一直保持此状态 |
| **Done（已结束）** | 这张问题卡不再需要继续整改 | 有效复测证明已修复；或者 False Positive / Risk Accepted 等例外已正式批准 |

`Verifying（等待验证）` 只是 In progress 里面的一个阶段，不在主看板上增加第四列。

Done 还必须显示结束原因：

* `Remediated`：确实修好了，计入整改完成量；
* `False positive / Risk accepted / Duplicate / Invalidated`：问题卡结束，但不算“修复完成”。

## 2. To do、In progress、Done 如何流转

先区分两件事：**扫描流水线**说明 CI / CD 在什么时候运行；**下面这张状态图**只说明一张已经进入
正式管理的问题卡 X 如何被修复。图中第二阶段的 PR 是“专门修复 X 的 PR”，不是所有普通功能 PR，
也不保证一定会合并。把这两个流程混成一张图，正是旧图难以理解的主要原因。

下图以原来的完整三阶段图为母版直接修改：第一阶段发现、第二阶段 PR 候选修复、第三阶段正式验证全部
保留；机器判定条件写在对应节点中，不再另画一张脱离整体链路的状态图。

```mermaid
%%{init: {"flowchart": {"defaultRenderer": "dagre", "curve": "linear", "nodeSpacing": 35, "rankSpacing": 55}}}%%
flowchart TD
    subgraph TOP[ ]
    direction LR
    subgraph STAGE1[第一阶段：正式版本发现漏洞]
        direction TD
        A[正式扫描<br/>CI 扫描 main<br/>或 CD 扫描已部署环境] --> AOK{正式扫描证据是否有效?<br/>Run 成功 + source 报告完整<br/>DQ passed / passed_with_warnings}
        AOK -->|否| ABAD[记录扫描异常<br/>不创建、不关闭、不改变漏洞状态]
        AOK -->|是| AX{完整报告中<br/>是否发现问题 X?}
        AX -->|没有| ANONE[不创建问题卡]
        AX -->|有| ASAME{用 identity key 查询<br/>fingerprint_version + Fingerprint X<br/>以前是否已有同一正式 Finding?}
        ASAME -->|没有| TODO[To do<br/>新建问题卡]
        ASAME -->|已有且未结束| AKEEP[追加 Observation 到原问题卡<br/>不重复建卡]
        ASAME -->|已有但已 Done| REOPEN[写入 reobserved 事件<br/>To do · 重新打开原问题卡]
        AKEEP --> CURSTATE{原问题卡当前状态?}
    end

    FNOTE[Fingerprint 只负责识别同一个问题<br/>不会因为某次报告未发现 X 而消失<br/>也不直接决定 To do / In progress / Done] -.身份规则.-> ASAME

    subgraph STAGE2[第二阶段：PR 候选修复]
        direction TD
        PSCAN[GitHub Connector 自动取得 PR 身份<br/>PR number + exact merge-base SHA + head SHA<br/>不读取标题、正文、branch 或 commit 中的 Finding ID] --> POK{base / head 是否构成可比较扫描对?<br/>同 Repository、scanner、Profile、ruleset、scope<br/>两边都是完整 source Artifact 且 DQ 通过}
        PRELIM[开发人员不需要填写 F-000123<br/>系统只比较机器扫描证据] -.全自动规则.-> PSCAN
        POK -->|否| PUNKNOWN[证据不足或覆盖不可比<br/>不自动关联 · 保持 To do]
        POK -->|是| PX{Fingerprint 集合差异是否证明<br/>base 中有 X 且 PR head 中没有 X?}
        PX -->|否| PFAIL[不能证明该 PR 修复 X<br/>不自动关联 · 保持 To do]
        PX -->|是| DRIFT{是否出现疑似同一问题<br/>只是位置 / 写法改变的新 Fingerprint?}
        DRIFT -->|是| PUNKNOWN
        DRIFT -->|否| WEVENT[自动建立 Deterministic Remediation Correlation<br/>关联 PR 为候选修复 Work Item<br/>写 work_item_linked 与 work_started_at]
        WEVENT --> PROGRESS[In progress<br/>机器证据证明该 PR 使 X 在候选代码中消失]
        PROGRESS --> PSTATUS{PR 结果}
        PSTATUS -->|未合并：仍在修改或等待审批| PROGRESS
        PSTATUS -->|未合并：PR 已关闭或放弃| OTHER{是否还有其他有效修复任务<br/>继续承接 X?}
        OTHER -->|有| PROGRESS
        OTHER -->|没有| BACK[记录放弃 / 被替代事件<br/>To do · 修复没有进入正式代码]
        PSTATUS -->|已合并| MERGED[记录 merge baseline<br/>merge commit / Source SHA]
    end
    BACK --> BACKWAIT[等待新的有效修复任务<br/>重新从 To do 开始]
    MERGED --> TOPEXIT[已合并<br/>进入第三阶段正式验证]
    end

    TOP --> BASE{正式验证基线是否成立?<br/>代码 / Secret / 依赖：修复已进入默认分支<br/>DAST：Release Manifest 证明修复版本已部署到同一环境<br/>AI：有关联修复证据及适用的合并 / 部署事实}
    BASE -->|否| BHOLD[基线无法证明<br/>保持 In progress]
    BASE -->|是| VSCAN

    subgraph STAGE3[第三阶段：正式版本验证]
        direction TD
        VSCAN[重新扫描正式版本<br/>基础漏洞：合并后的 main CI<br/>环境漏洞：修复部署后的 CD] --> VOK{是否属于有效且可比较的复测?}
        VCRITERIA[必须同时满足<br/>①发生在合并 / 部署基线之后<br/>②DQ passed 或 passed_with_warnings<br/>③使用 source Artifact，不是 copy / reference<br/>④Application、Repository、scanner namespace 相同<br/>⑤Scan Profile / ruleset / target scope 相同或明确为覆盖超集<br/>⑥Source SHA / image digest 确实包含修复<br/>⑦DAST 是同一 Environment] -.七项判定条件.-> VOK
        VOK -->|否| VHOLD[无法确认修复<br/>保持 In progress]
        VOK -->|是| VX{完整复测结果集合 R 中<br/>是否仍包含 Fingerprint X?}
        VX -->|X ∈ R：仍然出现| VFAIL[写入 retest_failed<br/>DAST 连续通过次数清零<br/>保持 In progress]
        VX -->|X ∉ R：本次未出现| VSIM{是否出现一个很像 X<br/>但位置或写法有变化的新 Fingerprint?}

        VSIM -->|有| REVIEW[Security/IT 人工复核]
        REVIEW -->|其实还是同一个问题| VFAIL
        REVIEW -->|确实是另一个新问题| NEWTODO[新问题另建 To do<br/>X 继续按未出现判断]
        NEWTODO --> COUNT
        VSIM -->|没有| COUNT{是否达到 Done 阈值?<br/>代码 / Secret / 依赖：1次有效缺失<br/>DAST：同环境连续2次有效缺失<br/>AI：Security/IT 确认或确定性扫描证据}

        COUNT -->|没有| VHOLD
        COUNT -->|达到| DEVENT[写入 retest_passed<br/>保存 Run ID、Artifact hash、Coverage Manifest<br/>写入 remediated_at 与规则版本]
        DEVENT --> DONE[Done · Remediated<br/>确认 X 已修复]
    end

    DONE --> FUTURE{以后有效正式扫描<br/>是否再次发现同一 X?}
    FUTURE -->|否| DCLOSE[保持 Done]
    FUTURE -->|是| DREOPEN[写入 reobserved 事件<br/>To do · 回到第一阶段重新处理]

    classDef state fill:#e8f3ff,stroke:#91caff,color:#1677ff,stroke-width:1px
    classDef decision fill:#ffffff,stroke:#4096ff,color:#1677ff,stroke-width:1.5px,stroke-dasharray:5 3
    classDef note fill:#f7fbff,stroke:#91caff,color:#1677ff,stroke-width:1px
    TODO --> PSCAN
    REOPEN --> PSCAN
    CURSTATE -->|To do| PSCAN
    CURSTATE -->|In progress| PSTATUS

    class TODO,REOPEN,AKEEP,WEVENT,PROGRESS,PUNKNOWN,PFAIL,BACK,BACKWAIT,MERGED,TOPEXIT,BHOLD,VHOLD,VFAIL,REVIEW,NEWTODO,DEVENT,DONE,DCLOSE,DREOPEN state
    class AOK,AX,ASAME,CURSTATE,POK,PX,DRIFT,PSTATUS,OTHER,BASE,VOK,VX,VSIM,COUNT,FUTURE decision
    class FNOTE,PRELIM,VCRITERIA note
    style TOP fill:transparent,stroke:transparent
```

### 为什么第二阶段看不到 X，第三阶段又可能看到 X

Fingerprint X 从来没有从系统里消失。第二阶段“PR 扫描没有发现 X”只表示：扫描 PR 候选代码时，
报告里暂时没有 X。原来的问题卡和 Fingerprint X 仍然保存在系统中，状态继续是 In progress。

第三阶段正式扫描又发现 X，通常有以下原因：

* PR 最后没有合并，修复根本没有进入 main；
* PR 测试的代码版本与最终合并后的代码版本不同；
* 代码虽然合并了，但环境中的修复版本还没有部署；
* PR 扫描失败、漏扫或检查范围不同，之前的“没有 X”并不能证明修好；
* 后续修改重新引入了同一个问题。

如果 PR 确实已经合并、正式版本与 PR 测试版本一致、扫描工具和范围也完全相同，那么 X 不应该无原因
再次出现；出现时应检查代码版本、部署版本、扫描规则和 Artifact，而不是自动认定已经修复。

### PR 为什么会未合并

PR 是“准备采用的修复方案”，不是“保证一定会进入正式代码”。未合并可能表示：

* 仍在修改、等待评审或等待审批；
* CI / 安全检查失败；
* 与 main 发生代码冲突；
* 审核人要求重新修改；
* 方案被替换、放弃，或 PR 被关闭但没有 Merge。

所以：PR 仍打开但未合并时保持 In progress；PR 已关闭且没有合并时，说明这份修复没有进入正式代码，
问题回到 To do，等待新的修复方案；只有已合并才进入第三阶段正式验证。CD 不负责决定或执行 PR 合并。

图里的“同一个问题”由系统根据问题类型、扫描规则、文件或接口位置等信息自动判断。系统内部使用
Fingerprint（问题身份证）完成这一步，但业务流程图不需要展示 Fingerprint。

旧图里的两句话翻译成大白话就是：

* **“Fingerprint 已有正式 Finding？”** = 系统拿这次问题的“身份证”去查：以前是否已经为同一个问题
  建过一张正式漏洞卡？建过就更新原来的卡，没建过才新建 To do，不能因为又扫描一次就重复建卡。
* **“Preliminary：PR 尚未合并时的候选发现，不进入正式 KPI”** = 代码还在修改和评审阶段，先提醒
  开发人员处理并保留记录，但暂时不加入管理层看到的“正式新增、未完成、逾期漏洞数量”。如果合并后
  正式扫描还发现它，再进入正式漏洞看板；如果合并前已经修好，就只留作历史记录。

主图的核心是：

1. main CI 或已部署环境的 CD 首次发现 X → **To do**。
2. 同一 Profile 的扫描证明 X 在 PR base 中存在、在 PR head 中消失 → 系统自动关联 PR，进入 **In progress**。
3. PR 扫描看不到 X，只能说明候选修复看起来有效，仍然是 **In progress**。
4. PR 未合并 → 不能进入正式验证，更不能 Done。
5. PR 已合并或修复已部署后，正式扫描也看不到 X，并满足次数规则 → **Done · Remediated**。
6. Done 后正式扫描再次发现 X → 原问题卡重新回到 **To do**。

获批的 False Positive、Risk Accepted、Duplicate、Invalidated 也可以让问题卡进入 Done，但结束原因不是
Remediated，不能计入“已修复”数量；例外到期或被撤销后重新回到 To do。

## 3. 三个状态真正的机器判定条件

### 3.1 底层原理：身份证只认问题，证据事件才改变状态

系统必须把“这是不是同一个问题”和“这个问题修到哪一步”分开处理：

```text
问题身份 = (fingerprint_version, fingerprint)
当前状态 = 按时间顺序重放这张 Finding 的有效事件与证据
```

* **Fingerprint 是漏洞的稳定身份证**：只负责把多次扫描中的同一个问题认出来，不表示 To do、
  In progress 或 Done，也不会因为某次扫描没发现它而被删除。
* **Observation 是一次扫描证据**：记录哪次扫描、哪版代码、哪个环境看到了这个 Fingerprint；只追加，
  不覆盖以前的记录。
* **Finding 是问题卡**：相同 Fingerprint 的 Observation 汇总到同一张 Finding；三个业务状态属于 Finding。
* **状态事件是流转依据**：`work_item_linked`、`merge_baseline`、`release_manifest`、`retest_passed`、
  `retest_failed`、`reobserved` 等事件必须带来源、时间、操作者或系统版本，并写入追加式审计记录。

因此，Fingerprint 相同只能证明“又看到了同一个问题”，不能证明“有人已经开始修”；Fingerprint 在一次
报告中没有出现，也不能单独证明“已经修好”。

### 3.2 To do 的判定

以下任一条件成立，Finding 为 **To do**：

1. 一次正式 source 扫描成功、数据质量通过并产生问题 X；系统用 Fingerprint X 查不到已有正式 Finding，
   因而新建问题卡；
2. X 以前已经 Done，但在 Done 之后的正式有效扫描中再次出现，原问题卡以 `reobserved` 事件重新打开；
3. 原修复任务已关闭未合并、被放弃或被替代，而且没有其他有效修复任务继续承接。

仅有 PR 阶段候选提示不会创建正式 To do；扫描失败、报告缺失和 copy 报告也不会创建或关闭 Finding。

### 3.3 To do → In progress：什么才算“已经在修改”

机器不读取 PR 标题、正文、branch 或 commit 中的 `F-000123`，也不要求 Owner 粘贴链接。它比较同一个
PR 修改前后的扫描结果：

```text
B = PR 的 exact merge-base（修改前）
H = PR 的 exact head（修改后）
FB = 同一 Scan Profile 对 B 扫出的完整 Fingerprint 集合
FH = 同一 Scan Profile 对 H 扫出的完整 Fingerprint 集合
```

只有下面条件全部满足，才判定 PR P 是 X 的候选修复：

1. GitHub Actions 明确给出 P 的 PR number、Repository、B 和 H，不能靠 branch 名或时间猜；
2. B 与 H 都有完整的 source Artifact，DQ 都通过；
3. 两边使用相同或明确兼容的 scanner、ruleset、Scan Profile 和 target scope；
4. Fingerprint X 在 `FB` 中存在，在 `FH` 中不存在；
5. 没有证据表明 X 只是换了位置或写法，变成另一个新 Fingerprint；
6. 这组 `PR + Finding + head SHA + Profile` 没有处理过，重试不会重复关联。

这可以证明：在相同检查条件下，只有这个 PR 的 `B → H` 代码差异使 X 从扫描结果中消失。条件成立后，
系统在同一事务中完成：

```text
insert deterministic_remediation_correlation(X, PR, B, H, coverage_evidence)
append event(trigger = work_item_linked, source = github_scan_delta, actor = system)
work_started_at = PR 在 GitHub 的创建时间       # 只写一次
remediation_state = in_progress
```

因此，In progress 的含义变成：**机器证据已经证明某个 PR 使 X 在候选代码中消失，但修复尚未经过正式
版本验证。**等待评审、合并、部署和正式复测期间都保持 In progress。

如果 X 在 base 和 head 都存在、head 扫描失败、两边覆盖不同、缺少 exact base SHA 或疑似 Fingerprint
漂移，系统只能保持 To do，不能猜测。DAST / AI 没有 PR 级可比较证据时也不能硬绑某个 PR；详见
[ADR 0019](adr/0019-automatic-github-remediation-linking.md) 与
[Spec 0007](specs/0007-automatic-github-remediation-linking.md)。

### 3.4 In progress → Done：必须形成完整证据链

**Done · Remediated** 不能由一次人工点击或“这次没看到 X”直接触发。必须依次满足下面三层条件：

#### 条件 A：修复已经进入要验证的正式基线

* 代码、Secret、依赖漏洞：修复 commit 已合入登记的默认分支，保存 merge commit / Source SHA；
* 网站动态漏洞（DAST）：Release Manifest 证明包含修复的 Source SHA / image digest 已部署到发现问题的同一环境；
* 仅 PR 扫描通过但 PR 未合并，不构成正式基线；仅代码已合并但未部署，也不能作为 UAT 漏洞的验证基线。

基线成立时系统内部可进入 `Verifying`，业务看板仍显示 In progress。

#### 条件 B：后续扫描是“有效且可比较的复测”

复测必须在基线之后，并同时满足：

* Run 数据质量为 `passed` 或 `passed_with_warnings`；
* 使用真正执行扫描的 source Artifact，不是 copy、reference、Missing、Skipped 或 Not Applicable；
* Application、Repository 与 scanner namespace 相同；
* Scan Profile / ruleset / target scope 与首次发现时相同，或 Registry 明确声明后一次覆盖是超集；
* DAST 还必须是同一个 Environment；
* Source SHA / image digest 能证明扫描对象包含修复，而不是只凭“扫描时间更晚”猜测；
* 对应 scanner 确实运行并产出了契约规定的完整 Artifact。

任何一项无法证明，结果都是“未知”，保持 In progress；不能把未运行或漏扫当成“没有漏洞”。

#### 条件 C：在可比较复测的完整结果集合中判断 X

设 `X` 是 Finding 保存的 Fingerprint，`R` 是这次有效复测产生的全部 Fingerprint 集合：

```text
X in R      => 同一个问题仍存在；记录 retest_failed，保持 In progress
X not in R  => 本次有效复测未再发现 X；按漏洞类型累计通过次数
R 不可比较 => 不能评价 X；状态和通过次数都不变
```

完成阈值为：

| Finding 类型 | 自动进入 Done · Remediated 的阈值 |
|---|---|
| SAST / Secret / Dependency | 正式基线之后，1 次有效可比较复测不再出现 X |
| DAST | 修复部署到同一环境后，连续 2 次有效可比较复测不再出现 X；中间再次出现会把计数清零 |
| AI Review | Security/IT 记录人工验证通过，或有覆盖同一问题的确定性 scanner 证据 |

达到阈值后，系统追加 `retest_passed` 状态事件，写入 `remediated_at`、Run ID、Artifact hash、Coverage
Manifest ID 与自动化规则版本，并把 Finding 设为 **Done · Remediated**。如果出现“位置或写法变了、
Fingerprint 也变了，但疑似仍是同一根因”的新问题，暂停自动 Done，由 Security/IT 决定关联原 Finding
还是新建 Finding，不能让改行号或改写法绕过验证。

### 3.5 三状态决策表

| 当前状态 | 可审计触发 | 必要判定 | 下一状态 |
|---|---|---|---|
| 无正式问题卡 | `ingested` | 正式 source 扫描成功，DQ 通过，首次出现 Fingerprint X | To do |
| Done | `reobserved` | Done 之后的正式有效扫描再次出现同一 X | To do（Reopened） |
| To do | `work_item_linked` | exact base/head 扫描可比较，且 X 在 base 存在、在 PR head 消失；系统自动关联 PR | In progress |
| In progress | `merge_baseline` / `release_manifest` | 修复已进入默认分支或部署到适用环境 | In progress（内部 Verifying） |
| In progress | `retest_failed` | 有效可比较复测中仍有 X | In progress |
| In progress | `retest_passed` | 有效可比较复测没有 X，且达到该类型的次数规则 | Done · Remediated |
| To do / In progress | `exception_decided` | False Positive、Risk Accepted、Duplicate 或 Invalidated 获正式批准 | Done · 对应例外结果 |
| Done · Risk accepted | `exception_expired` | 风险接受到期或被撤销 | To do |

例外结束与修复完成必须分开统计；只有 `remediation_outcome=remediated` 才能计为“已修复”。

### 3.6 可直接实现的状态机伪代码

```text
on_official_observation(observation):
    x = fingerprint_v2(observation)
    finding = find_by_identity(observation.fingerprint_version, x)
    if finding does not exist:
        create_finding(identity=x, state=to_do)
    else:
        attach_immutable_observation(finding, observation)
        if finding.state == done and observation.occurred_after(finding.remediated_at):
            append_event(reobserved)
            transition(finding, to_do)

on_pr_scan_pair(pr, base_run, head_run):
    require(exact_merge_base(pr, base_run.source_sha))
    require(head_run.source_sha == pr.head_sha)
    require(comparable_and_complete(base_run, head_run))
    for x in base_run.fingerprint_set - head_run.fingerprint_set:
        finding = find_open_finding(base_run.repository, x)
        if finding and not suspected_fingerprint_drift(finding, head_run):
            append_correlation(finding, pr, base_run, head_run)
            append_event(work_item_linked, source=pr, actor=system)
            set_once(finding.work_started_at, pr.created_at)
            transition(finding, in_progress)

on_retest(finding, run):
    if not has_verified_baseline(finding, run):
        return no_state_change("fix is not in the scanned/deployed baseline")
    if not comparable_and_complete(run, finding.discovery_coverage):
        return no_state_change("coverage is unknown or incomparable")
    if finding.fingerprint in run.fingerprint_set:
        reset_qualifying_pass_count(finding)
        append_event(retest_failed, source=run)
        return transition(finding, in_progress)
    increment_qualifying_pass_count(finding)
    if completion_threshold_met(finding.type):
        append_event(retest_passed, source=run)
        return transition(finding, done, outcome=remediated)
```

### 3.7 当前代码与目标规则的边界（技术评审必须看）

| 能力 | 当前代码 | 本文目标规则 |
|---|---|---|
| To do → In progress | 人工执行 `Start remediation`；当前状态机本身不要求先有 Work Item | Comparable PR Scan Pair 证明 X 在 base 存在、在 head 消失后，自动关联 PR 并进入 In progress；不读取人工 Finding 标签 |
| 进入复测 | 人工提交修复证据，再点 `Request retest` | merge baseline / Release Manifest 自动进入内部 Verifying |
| Done | 当前要求 Ready for Retest、修复证据、通过的 scanner retest 或 Security/IT 人工验证，再由有权限人员关闭 | Coverage 可比较的复测按类型阈值自动 Done；例外仍走审批 |
| 判断“没再出现” | 当前自动复测主要按 Application / Repository / Scanner，DAST 再看 Environment | 还必须比较 Scan Profile、ruleset、target scope、Source SHA / image digest 和 Artifact provenance |

也就是说，上表“当前代码”是现在可执行的旧状态机；事件驱动流转已经写入
[Spec 0005](specs/0005-event-driven-remediation-analytics.md)，Coverage-aware 复测仍在
[Spec 0006](specs/0006-scan-provenance-and-fingerprint.md) 与自动 PR 关联
[Spec 0007](specs/0007-automatic-github-remediation-linking.md) 都仍在 Draft 阶段。相关实现、迁移和验收完成前，
页面不能宣称状态已经由这些目标规则自动判定；Coverage 不明确时尤其不得自动 Done。

## 4. 什么叫“有效复测”

“后来没有看到这个漏洞”不一定代表修好了。必须先证明后一次扫描真的检查了同样的内容。

例如：体检 A 检查了血压，体检 B 只检查视力。体检 B 没有报告高血压，不能证明高血压好了。

一次复测要同时满足：

1. 扫描本身成功，报告完整，没有 Missing Artifact 或数据质量错误；
2. 扫描发生在修复代码合并或修复版本部署之后；
3. 检查的是同一个系统、仓库、扫描工具和检查范围；
4. 网站动态漏洞还必须检查同一个环境，例如都是 UAT；
5. 这不是从其他流水线复制来的旧报告。

通过次数规则：

| 漏洞来源 | Done 条件 |
|---|---|
| 代码、Secret、依赖漏洞 | 修复合并后，一次有效复测不再出现 |
| 网站动态扫描（DAST） | 修复部署后，同一环境连续两次有效复测不再出现 |
| AI Review | 由 Security/IT 人工确认，或由确定性扫描证据证明已修复 |

扫描没有运行、扫描失败、报告缺失、检查范围不同，都只能保持 **In progress**，不能自动 Done。

## 5. 图里的技术词是什么意思

### Observation：某一次扫描的“发现记录”

Observation 可以理解成一张体检记录或一张照片。

例子：

* 星期一扫描发现“登录接口存在 SQL 注入”——这是第一条 Observation；
* 星期三扫描又发现同一个问题——这是第二条 Observation；
* 系统把两条记录放进同一张 Finding 问题卡。

所以：

* **Observation = 某次扫描看到了什么；**
* **Finding = 大家真正要跟进和修复的那一张漏洞卡。**

同一个漏洞可以有很多条 Observation，但通常只对应一个 Finding。

### Fingerprint：判断“是不是同一个漏洞”的身份证

Fingerprint 是系统根据漏洞类型、规则、文件、接口位置等信息生成的识别码。

它的作用只有一个：判断两次扫描看到的是否是同一个问题。

* Fingerprint 相同：通常放进同一张 Finding；
* Fingerprint 不同：创建另一张 Finding；
* 行号变化、在哪条流水线发现、哪天发现，不应该让同一个漏洞变成新漏洞。

### PR：准备合并的一次代码修改

PR（Pull Request）可以理解为：“我改好了一批代码，请大家检查，准备合并到正式主分支。”

提交 PR 后，CI 会先做一次快速的基础扫描，让开发人员尽早看到问题。

### head SHA / Source SHA：这份代码的唯一版本号

SHA 可以理解成某一版代码的唯一身份证号码。

例如：

* PR 刚提交时，代码版本号是 `A123`；
* 开发人员又提交一次修改后，变成 `B456`；
* `A123` 的扫描结果不能拿来证明 `B456` 或最终发布版本是安全的。

文档里写 `head SHA` 或 `Source SHA`，只是为了确保“扫描的代码”和“最后发布的代码”是完全同一版。
页面给普通用户展示时应写 **Code version（代码版本）**，不要求用户理解 Git 内部术语。

### Basic Scan：快速基础检查

Basic Scan 是 CI 中的高频检查，主要看：

* 代码中的常见安全问题；
* 泄露的密码、Token 或 Secret；
* 第三方依赖中的已知漏洞。

它像常规体检：速度快，每次 PR 都可以跑。

### Deep Scan：部署后的深入检查

Deep Scan 是 CD 或发布后流程中的深度检查，主要看：

* 系统部署到 UAT 后，网页和接口实际运行时的问题；
* Basic Scan 不容易发现的业务逻辑或攻击路径；
* ZAP、Claude Review 等更慢、更依赖环境的检查。

因此，CD Deep Scan 可能发现 CI Basic Scan 完全没有发现的新漏洞。这种漏洞直接创建一张新的
**To do** 问题卡，不是系统错误。

### PR 阶段提示 / 正式漏洞记录

* **PR 阶段提示**（系统内部名称 Preliminary）：PR 还没有合并时发现的问题，用于提前提醒开发人员；
  系统会保存记录，但暂时不把它算进正式新增漏洞、未完成漏洞、逾期漏洞等管理数字。
* **正式漏洞记录**（系统内部名称 Official）：合并后的正式代码或发布环境中确认的问题，进入
  To do / In progress / Done 管理流程和正式管理报表。

如果 PR 阶段发现问题，后来正式扫描也发现同一个 Fingerprint，系统把早先的候选记录挂到同一张
正式 Finding 上，不会创建两张漏洞卡。

如果开发人员在 PR 合并前已经修好，合并后的正式扫描不再发现该问题，它就只保留为一次历史提示，
不会成为正式漏洞，也不会影响正式 KPI。

### Source report / Copy：原始报告与复印件

* Source report：扫描工具本次真正产生的原始报告；
* Copy：CD 或 Daily 为了审计而复制的报告。

复印一份体检报告不等于又做了一次体检。因此 Copy 只保存，不再次生成 Observation 或 Finding。

## 6. 目前实际的 CI / CD 扫描链路

| 顺序 | 当前实际动作 | 应如何理解 |
|---|---|---|
| 1. 提交或更新 PR | CI 对 PR 代码做 Basic Scan | 扫的是准备合并的候选代码；PR 不一定最终合并 |
| 2. PR 已合并 | `push main` 再触发一次 CI Basic Scan | 扫的是已经进入 main 的正式代码；这次扫描是合理的新基线 |
| 3. 人工启动 CD | CD 当前又 dispatch 一次 `main` CI，并复制其静态报告 | 这里存在同一正式代码重复执行 Basic Scan 的风险 |
| 4. CD 部署 UAT | 对 UAT 运行 ZAP，并在 PRD 路径运行 Claude Review | 这是 Deep Scan，可能发现 CI Basic 完全发现不了的新问题 |
| 5. 发布后 Daily | 有最近 PRD 发布时再调用 CD 的 UAT 路径并做复核 | 用于发布后环境复查；没有发布时是 Not Applicable |

所以，同一批代码可能经历“PR CI → 合并后 main CI → CD 再 dispatch CI”。前两次分别检查候选代码与
正式代码，有不同作用；第三次如果 Source SHA 和检查范围与 main CI 完全相同，就是应当消除的重复执行。

目标流程是：CD 找到并引用同一 Code version 的现有 main CI 原始报告，然后只新增 Deep Scan；如果原
报告缺失或过期，才明确执行一次补充 Basic Scan，并记录原因。

这里必须区分：

* **扫描重复执行**：浪费时间和计算资源，需要修改 CD 编排；
* **漏洞重复计数**：SSCC 已把 CD 的 CI Copy 设为只保存、不解析，当前定向测试没有发现重复计数。

## 7. 五个完整例子

### 例 1：CI 和 CD 都看到同一个代码漏洞

1. PR 的 CI 先看到漏洞 X：保存候选记录；
2. 合并后的正式 CI 仍看到 X：创建一张 To do Finding；
3. CD 引用这份 CI 报告：不创建第二张卡，也不增加一条复制报告的 Observation；
4. 最终只有一张 X 的 Finding。

### 例 2：只有 CD Deep Scan 发现漏洞

1. CI Basic 没有发现 Y；
2. 部署到 UAT 后，CD Deep Scan 发现 Y；
3. 系统创建一张新的 To do Finding；
4. 这表示 Deep Scan 覆盖更广，不表示 Fingerprint 或分类出错。

### 例 3：代码漏洞修复完成

1. X 当前是 To do；
2. PR CI 的可比较 base/head 扫描证明 X 只在 base 出现，系统自动关联该 PR：进入 In progress；
3. 修复合并到主分支；
4. 同样范围的 CI Basic Scan 成功运行，并且不再发现 X；
5. X 进入 Done · Remediated。

### 例 4：PR 扫描看不到 X，但 PR 没有合并

1. X 当前是 To do；PR 的可比较 base/head 扫描证明 X 在 head 中消失，系统自动关联并进入 In progress；
2. 这个结果只说明候选代码看起来修好了；
3. PR 后来被关闭，没有合并到 main；
4. main 仍然是旧代码，所以正式 CI 或 CD 再次发现 X；
5. Fingerprint X 从未被删除，问题也从未真正完成，应回到 To do 寻找新的修复方案。

### 例 5：网站动态漏洞修复完成

1. CD 的 UAT Deep Scan 发现 Y：进入 To do；
2. 修复版本部署到 UAT；Release Manifest 和第一次同环境有效复测证明 Y 消失，系统建立确定性 release correlation，进入 In progress；
3. 这同时是第一次有效缺失：仍保持 In progress；
4. 第二次 UAT 有效复测仍没有 Y：进入 Done · Remediated；
5. 以后 Y 又出现：重新回到 To do。

## 8. 给技术人员的实现边界

业务主图只判断三个状态。系统内部仍需要下面两类技术信息，但不应把它们当作业务状态展示：

* Fingerprint：判断两条发现记录是不是同一个漏洞；
* Scan Profile / Coverage：判断后一次扫描能不能作为有效复测。

具体字段、Fingerprint v2、迁移、自动 PR 关联和测试要求见
[ADR 0018](adr/0018-scan-provenance-and-coverage-aware-retest.md)、
[Spec 0006](specs/0006-scan-provenance-and-fingerprint.md)、
[ADR 0019](adr/0019-automatic-github-remediation-linking.md) 与
[Spec 0007](specs/0007-automatic-github-remediation-linking.md)。

