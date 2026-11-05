# DataFabric 2：CI、CD、Daily UAT 三条 Pipeline 分析

核验时间：2026-11-03；整理时间：2026-11-05（HKT）。目标仓库是私有仓库，文中的 GitHub 链接需有 `csop-ai/datafabric2` 访问权限。本文依据 `main` 分支上的三份 workflow 源码、关联脚本、Actions run/job 记录与产物核验记录；统计数字是核验时点快照，不应当作实时计数。

## 结论先行

这三条 workflow 不是同一件事重复做三遍，而是覆盖软件交付的三个不同时间点：

| Pipeline | 一句话职责 | 主要问题 |
|---|---|---|
| CI Security Build Pipeline | 每次代码变化时做静态安全体检并固化报告 | **这批代码本身有没有已知风险？** |
| CD Security Scan Release Pipeline | 把一次候选发布经过 CI、UAT 部署、动态扫描、AI/人工门禁后再推广到目标环境 | **这次 release 是否可以安全地发布？** |
| Daily UAT Security Scan and pentest pipeline | 在 PRD 发布后的下一个每日窗口重新验证 UAT 候选链路并做渗透复核 | **刚发布过的系统是否还通过发布后复核？** |

它们的主链路可以简化为：

```text
push / pull request ──> CI：Gitleaks + Semgrep + Trivy ──> 静态安全报告
                               ^
                               │ CD 主动调用并等待
                               │
手动 release ─────────> CD：CI -> UAT 部署 -> ZAP ->（PRD 时）Claude review
                                            -> 人工审批 -> PRD 部署
                                                        │
                                                        v
次日 00:00 HKT ───────> Daily UAT：过去 24h 有 PRD 成功发布才执行
                                      -> 调 CD target=UAT -> Claude review
```

来源：[CI workflow 源码][ci-source]、[CD workflow 源码][cd-source]、[Daily workflow 源码][daily-source]、[三条 workflow 的核验底稿][input-contract]。

## 1. CI Security Build Pipeline

Workflow ID `310525146`，文件 `.github/workflows/ci-security-build.yml`。

### 它主要做什么

- 在 `main` 的 `push`、面向 `main` 的 `pull_request`、人工触发时运行；纯 Markdown 变化被排除。CD 也会主动 dispatch 它并等待完成。
- 只有一个主要 job：`Code Scan (SAST + Secrets + Dependency)`。
- 用 Gitleaks 查 secret 泄漏，用 Semgrep OSS 做 SAST，用 Trivy filesystem scan 查高危/严重依赖或文件系统漏洞。
- 三个 scanner step 都允许继续执行；无论某个扫描步骤是否报错，打包和上传都用 `if: always()`，尽量保留 SARIF、摘要和 manifest 供后续判断。也就是说，**扫描器报问题不应导致证据本身丢失**。
- 主要产物 `ci-security-reports-package` 内含 Gitleaks、Semgrep、Trivy 的 SARIF，以及 HTML summary 和 manifest；CD 会复制这份静态扫描证据，但不应重复计算同一批 finding。

来源：[CI workflow 源码][ci-source]、[CI Actions runs][ci-actions]、[已核验 CI run 41041834745][ci-run-1]、[产物契约][input-contract-artifacts]。

### 为什么需要它

CI 把安全检查放在代码最靠前的位置，反馈成本最低。开发者在 PR 或合并到 `main` 时就能看到：代码里是否出现 secret、危险代码模式、存在高危已知漏洞的依赖。CD 再调用同一条 CI，而不是复制三套扫描命令，可以保证“开发阶段看到的规则”和“发布阶段使用的静态门禁证据”来自同一个实现和同一个版本。

CI 与 CD 分开还有权限和速度上的价值：CI 高频、只读代码且无需部署权限；CD 低频、需要环境/审批权限。把它们混成一条，会让每次 PR 都接触部署能力，或者让普通代码反馈被冗长的部署步骤拖慢。

### 没有 CI 会怎样

- secret、SAST 和依赖风险只能等到发布甚至上线后才发现，修复成本和泄露窗口增大；
- PR 缺少一致、自动、可追溯的静态安全反馈，依赖开发者手工运行工具，规则和工具版本容易漂移；
- CD 没有统一的静态报告可复用，容易出现“发布脚本另扫一遍但规则不同”或根本没扫；
- 没有标准化 SARIF/manifest，后续难以做趋势、去重、责任分派和审计。

## 2. CD Security Scan Release Pipeline

Workflow ID `363877354`，文件 `.github/workflows/cd-security-scan-release.yml`。

### 它主要做什么

这条 workflow 是**发布编排器和发布门禁**，不是单纯把镜像拷到服务器：

1. 只允许人工 `workflow_dispatch`，输入包括 `target_environment`（UAT/PRD）、`service_name`、`release_tag` 和 break-glass 字段；run name 明确带 `target=UAT|PRD`，可审计是谁、哪次 run、发布到哪里。
2. dispatch CI 并等待，复制 CI 的静态扫描报告；如 finding 需要决定，会进入 SAST 审阅门禁。
3. 构建并部署到 UAT。
4. 对 UAT URL 做 ZAP baseline DAST，验证真实运行服务的 HTTP 层风险；这一步补足 CI 静态扫描看不到的路由、header、认证边界和运行配置问题。
5. PRD 路径会做 Claude Code penetration review，之后等待批准，再部署 PRD；workflow 也为无法走主路径的 service 提供 GitHub-only DAST + Claude review fallback，并汇总报告。

注意：`target=PRD` 时，DAST 仍先扫描 **UAT**，通过后才允许 PRD 部署；它验证的是“即将推广的候选版本/链路”，不是直接对生产站点主动扫描。

主要产物包括 CI 报告副本 `ci-static-security-reports`、ZAP 的 `dynamic-security-report`、Claude review 的 `penetration-test-report`，以及 fallback 分支的逐服务副本。哪些产物是必需的取决于对应 job 是否真的运行，不能仅凭“workflow success”或“没有 artifact”判断。

来源：[CD workflow 源码][cd-source]、[CD Actions runs][cd-actions]、[等待 SAST 审批的 run 41027794387][cd-run-waiting]、[CD 产物契约][input-contract-artifacts]、[Claude review 脚本][claude-script]。

### 为什么需要它

CI 只能回答代码层问题，不能证明“构建出来、带着当前环境配置运行的系统”是安全的。CD 把候选版本、静态证据、UAT 实际部署、DAST、AI 辅助复核和人工审批串在同一条带 run ID 的链路上，使“测过的版本”和“发布的版本”保持一致，也让审批发生在真正的 PRD 变更之前。

人工触发也是有意的：发布需要明确 release tag、服务、目标环境和责任人，不应仅因为合并代码就自动上生产。PRD 长时间处于 `waiting/pending` 可能代表正在等门禁审批，不等于执行故障。

### 没有 CD 会怎样

- 构建、UAT、扫描、审批、PRD 推广变成若干手工动作，容易顺序错误、漏步骤或把未经验证的版本部署出去；
- 只有静态检查，没有真实 UAT 站点的 DAST，环境配置、HTTP header、认证/授权和运行时暴露问题可能完全看不到；
- 扫描的 commit/release 与最后部署的 release 缺乏强关联，审计时无法证明“上线的就是测过的”；
- PRD 缺少明确的人工作业门禁和 break-glass 记录，紧急发布容易变成无痕绕过；
- 各 service 自己拼发布流程，会出现工具、规则、产物命名和审批标准不一致。

## 3. Daily UAT Security Scan and pentest pipeline

Workflow ID `364966805`，文件 `.github/workflows/daily-uat-security-scan.yml`。

### 它主要做什么

- 每天 `16:00 UTC`，即香港时间次日 `00:00` 触发，也支持人工触发。
- 第一个 job 先查过去 24 小时是否存在成功的 CD `target=PRD` run。
- **如果没有 PRD 发布**，其余 job 全部 skip，workflow 结论仍可能是 `success`，但没有 artifact；这个状态表示按时检查了条件、无需执行，业务含义是 **Not Applicable**，绝不能解释为“扫描通过且 0 个问题”。[run 41479426984][daily-run-gated] 是已核验样例。
- **如果有 PRD 发布**，它会 dispatch CD `target=UAT`，复制静态和动态报告，再在 self-hosted runner 上执行 Claude Code penetration review，产出 `daily-uat-penetration-test-report`。[run 35888240334][daily-run-executed-1] 和 [run 36160296703][daily-run-executed-2] 是已核验的实际执行样例。

来源：[Daily workflow 源码][daily-source]、[Daily Actions runs][daily-actions]、[条件跳过 run 41479426984][daily-run-gated]、[Daily 产物契约][input-contract-artifacts]。

### 为什么需要它

CD 是“发布当时”的同步门禁，Daily UAT 是“发布后每日窗口”的异步复核。它在 PRD 发布后的固定时间再次走 UAT 安全路径，可捕捉发布窗口之后才暴露的回归、环境变化或需要较长执行时间的渗透复核；同时用“过去 24 小时有 PRD 发布”作为 gate，避免没有任何新版本时每天重复昂贵的 CD、DAST 和 Claude 检查。

它与 CD 分开也便于正确运营：CD 的健康度是“本次发布是否通过门禁”，Daily 的健康度是“定时器是否按时触发；有发布时是否完成复核”。若混在一起，夜间 schedule、人工审批和发布权限会互相干扰，也很难区分“没有发布所以不适用”和“应该扫描但失败”。

### 没有 Daily UAT 会怎样

- 只有发布前的一次性快照，缺少发布后的固定窗口复核，晚出现的回归或环境漂移可能一直留到下一次 release；
- 无法验证定时安全控制本身是否仍在工作；
- 较慢或需要 self-hosted runner 的 Claude 渗透复核只能堵在主发布路径里，增加发布等待时间，或者被人为跳过；
- 缺少一条独立的“最近生产发布已接受发布后复核”的审计证据。

## 为什么不是“一条 workflow 全做完”

拆成三条的核心不是 YAML 好看，而是控制面不同：

| 维度 | CI | CD | Daily UAT |
|---|---|---|---|
| 触发频率 | 每次代码变化，高频 | 每次 release，低频且人工 | 每日定时，但有发布才做重活 |
| 权限 | 代码读取/上传报告 | 部署环境、审批、可能的 break-glass | 定时器、自托管 runner、读取/调用 release workflow |
| 主要对象 | source commit / PR | release candidate / environment promotion | 最近 PRD release 的发布后复核 |
| 失败含义 | 代码或 scanner 有问题 | 发布门禁或部署失败/等待审批 | 有发布时复核失败；无发布时 Not Applicable |
| 时延容忍 | 应快速反馈开发者 | 可等待人工批准 | 可在夜间执行较慢检查 |

分开后可以独立设置最小权限、审批 environment、并发策略、超时和告警，也能在不重复计算 finding 的前提下复用上游报告。代价是编排更复杂：CD/Daily 必须正确关联被调用 run 和产物，运营侧也必须理解 `success`、`waiting`、`skipped/Not Applicable` 的不同语义。

## 核验时看到的运行情况

统计数据来自截至 2026-11-03 的只读核验快照：

- CI：自 2026-07-10 起 175 runs，其中 `push/main` 128（16 failure）、`workflow_dispatch` 32、`pull_request` 15；
- CD：自 2026-09-22 起 29 runs，22 success、5 failure、2 in progress；部分 PRD run 的长时间等待来自人工审批；
- Daily UAT：自 2026-09-23 起 20 runs，均由 schedule 触发且 conclusion 为 success，但多数被 gate 跳过，不能据此宣称扫描结果全部干净。

来源：[CI Actions runs][ci-actions]、[CD Actions runs][cd-actions]、[Daily Actions runs][daily-actions]、[核验底稿 §2][input-contract-workflows]。

2026-11-05 再次通过 Actions 页面核对时还看到：

- [Daily run 43][daily-run-latest] 外层状态为 `Success`，但仅资格检查 job 成功；页面明确写明过去 24 小时没有成功的 PRD release，所以 UAT build、deployment、scan 和 penetration review 全部跳过。
- [CD run 29][cd-run-waiting] 自 2026-10-30 起停在 `security-review` 环境审批：其上游 CI 报告被 CD 重新归类为 `critical=1, high=6, medium=0`。
- 因 CD 使用按分支串行的 concurrency group，run 29 未结束时，[UAT run 30][cd-run-queued] 会显示 `waiting for another serialized run to finish`。这属于门禁与并发策略共同造成的排队，不是 runner 已经开始执行后卡死。

## 解读这些 Pipeline 时要避免的四个误区

1. **Workflow 绿灯不等于零漏洞。** CI scanner step 使用 `continue-on-error` 是为了保住报告；要看 SARIF/JSON 内容和后续门禁，而不是只看最外层 conclusion。
2. **Daily success 不一定真的扫描过。** 没有过去 24 小时 PRD 发布时，它是 Not Applicable。
3. **UAT DAST 不等于生产站点扫描。** 设计是先在 UAT 验证候选 release，再推广 PRD；生产侧独有的网络/WAF/配置风险还需要额外监控或独立控制覆盖。
4. **Claude review 是补充，不是替代。** 它扩充攻击路径和业务逻辑复核，但确定性 scanner、人工批准、修复责任和复测仍然需要保留。

另一个运营风险是 artifact 只保留 7 天；若没有在保留期内导出原始 SARIF/JSON，之后只能看到 run metadata，不能重新解析或复核当时的 finding。来源：[核验底稿 §3][input-contract-artifacts]。

## 一手来源

- [datafabric2 Actions 总页][actions]
- [CI workflow 源码][ci-source] / [CI Actions runs][ci-actions]
- [CD workflow 源码][cd-source] / [CD Actions runs][cd-actions]
- [Daily UAT workflow 源码][daily-source] / [Daily UAT Actions runs][daily-actions]
- [Claude penetration review 脚本][claude-script]
- [静态安全摘要生成脚本][summary-script]
- [目标仓库 API/workflow/run/artifact 核验底稿][input-contract]

[actions]: https://github.com/csop-ai/datafabric2/actions
[ci-source]: https://github.com/csop-ai/datafabric2/blob/main/.github/workflows/ci-security-build.yml
[cd-source]: https://github.com/csop-ai/datafabric2/blob/main/.github/workflows/cd-security-scan-release.yml
[daily-source]: https://github.com/csop-ai/datafabric2/blob/main/.github/workflows/daily-uat-security-scan.yml
[ci-actions]: https://github.com/csop-ai/datafabric2/actions/workflows/ci-security-build.yml
[cd-actions]: https://github.com/csop-ai/datafabric2/actions/workflows/cd-security-scan-release.yml
[daily-actions]: https://github.com/csop-ai/datafabric2/actions/workflows/daily-uat-security-scan.yml
[ci-run-1]: https://github.com/csop-ai/datafabric2/actions/runs/41041834745
[cd-run-waiting]: https://github.com/csop-ai/datafabric2/actions/runs/41027794387
[daily-run-gated]: https://github.com/csop-ai/datafabric2/actions/runs/41479426984
[daily-run-latest]: https://github.com/csop-ai/datafabric2/actions/runs/41865010358
[daily-run-executed-1]: https://github.com/csop-ai/datafabric2/actions/runs/35888240334
[daily-run-executed-2]: https://github.com/csop-ai/datafabric2/actions/runs/36160296703
[cd-run-queued]: https://github.com/csop-ai/datafabric2/actions/runs/41575226609
[claude-script]: https://github.com/csop-ai/datafabric2/blob/main/.github/scripts/run_claude_pentest_review.py
[summary-script]: https://github.com/csop-ai/datafabric2/blob/main/.github/scripts/generate_security_summary.py
[input-contract]: ../input-contract.md
[input-contract-workflows]: ../input-contract.md#2-workflows
[input-contract-artifacts]: ../input-contract.md#3-artifacts-and-contract
