# DataFabric 2：CI、CD、Daily UAT 三条 Pipeline 分析

核验时间：2026-11-03；整理时间：2026-11-05（HKT）。目标仓库是私有仓库，文中的 GitHub 链接需有 `csop-ai/datafabric2` 访问权限。本文依据 `main` 分支上的三份 workflow 源码、关联脚本、Actions run/job 记录与产物核验记录；统计数字是核验时点快照，不应当作实时计数。

逐块解析使用的源码快照为：CI [`8bb4c30`][ci-source-snapshot]，CD 与 Daily [`291b469`][cd-source-snapshot] / [`291b469`][daily-source-snapshot]。正文中的 `main` 链接用于查看最新版；若两者以后不同，应以 commit permalink 还原本文结论。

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

## 先学会读这三份 YAML

三份文件都使用 GitHub Actions 的同一套语法。先把最常出现的字段读懂，后面的 2,000 多行 CD 就不会像一堵墙：

| 字段 | 在这里的含义 |
|---|---|
| `name` | workflow 或 job 在 Actions 页面显示的名称。 |
| `run-name` | 单次 run 的动态标题；CD 把目标环境、触发人、run number 写进去，Daily 把香港零点写进去。 |
| `on` | 触发器。CI 接受 push、PR、手动；CD 只接受手动；Daily 接受 cron 和手动。 |
| `workflow_dispatch.inputs` | 点「Run workflow」时显示的表单，也是其他 workflow 调用它时必须传的参数。 |
| `permissions` | 本次 `GITHUB_TOKEN` 的权限。顶层给默认值，job 内可以进一步覆盖。 |
| `env` | workflow 级环境变量。`${{ vars.X }}` 是仓库/环境变量，`${{ secrets.X }}` 是 secret，`${{ github.X }}` 是本次 run 上下文。 |
| `concurrency` | 同一并发组最多让一个 run 执行；`cancel-in-progress: false` 表示后来的 run 排队而不是取消旧 run。 |
| `jobs` | 独立调度单元。YAML 中书写顺序不等于执行顺序。 |
| `runs-on` | runner 类型。`ubuntu-latest` 是 GitHub 托管 runner；`[self-hosted, AWS+UAT_GR_01]` 要求同时带这些 label 的自托管 runner。 |
| `needs` | job 的依赖边；默认只有依赖成功才运行。`needs.foo.outputs.bar` 读取上游输出。 |
| `if` | job/step 的运行条件。`always()` 让条件在依赖失败或 skipped 时仍被求值，**并不等于无条件成功**。 |
| `environment` | GitHub Environment。若环境配置 required reviewers，job 会停下来等待审批；环境也可以隔离 secrets。 |
| `outputs` / `$GITHUB_OUTPUT` | 把 step 的计算结果传给后续 job。 |
| `steps` | 同一 job 内按顺序执行。`uses` 调现成 action，`run` 执行 shell，`with` 传参数。 |
| `continue-on-error: true` | 当前 step 失败后继续后续 step；因此要检查报告和门禁，不能只看外层绿色。 |
| `if: always()` | 即使前一步失败也打包报告、上传 artifact 或写 summary，避免证据丢失。 |
| `strategy.matrix` | 对矩阵中的每个 service 启动一份 job；这里主要是 `svr`、`web` 两项。 |
| artifact | job 间或 workflow 间传递的压缩报告。它不是 deployment，也不会自动永久保存。 |
| `$GITHUB_STEP_SUMMARY` | 写到 Actions run 页面的人类可读摘要，不是机器可解析报告的替代品。 |

GitHub 官方语义见 [Workflow syntax][gh-workflow-syntax]、[Contexts][gh-contexts]、[Concurrency][gh-concurrency]、[Environments][gh-environments]、[Artifacts][gh-artifacts]。三份文件的 action 都固定到完整 commit SHA，行尾注释再标 `v4`/`v5`/`v7`；这样比只写浮动 tag 更能防止上游 action 被无声替换。

## CI YAML：逐块解释

源码：[`.github/workflows/ci-security-build.yml`][ci-source]。当前文件只有一个 job，结构是「触发 → 三类静态扫描 → 无论结果如何打包证据 → 生成摘要」。

### `name` 与 `on`

```yaml
name: CI Security Build Pipeline
on:
  pull_request:
    branches: ["main"]
    paths-ignore: ["**/*.md"]
  push:
    branches: ["main"]
    paths-ignore: ["**/*.md"]
  workflow_dispatch:
```

- 面向 `main` 的 PR 会跑；push 到 `main` 也会跑；另外允许人工或 API dispatch。
- 只有 Markdown 文件变化时不跑，避免纯文档改动消耗 scanner 时间。
- CD 正是通过 `workflow_dispatch` 主动发起这条 CI；因此手动入口不是多余配置。[源码][ci-source]

### `permissions`

顶层只有 `contents: read`。唯一的 `code_scan` job 覆盖为：

- `actions: read`：读取 Actions 相关数据；
- `contents: read`：checkout 仓库；
- `security-events: write`：在启用 GHAS 时上传 SARIF 到 Code Scanning。

这条 CI 没有部署权限，也不能改仓库内容。`Upload Trivy SARIF` 只有 `vars.ENABLE_GHAS_CODE_SCANNING == 'true'` 才运行，因此「生成 SARIF」与「上传 GitHub Code Scanning」是两件事。[源码][ci-source]

### `jobs.code_scan`

`runs-on: ubuntu-latest`，job 显示名是 `Code Scan (SAST + Secrets + Dependency)`。每一步的作用如下：

| step | 作用与关键细节 |
|---|---|
| `Checkout` | 把当前 commit 检出到 runner；action 固定到 `actions/checkout` 的 SHA。 |
| `Gitleaks (secret scan)` | 下载固定版本 `8.24.2`，检查仓库历史/内容里的 secret；`--redact` 避免把 secret 原文写进报告；输出 `gitleaks-results.sarif`。`continue-on-error` 保证后续报告仍能生成。 |
| `Set up Python` | 安装 Python 3.12，供 Semgrep 和仓库内报告脚本使用。 |
| `Install Semgrep` | 用 pip 安装 Semgrep；这里没有固定 Semgrep 版本，所以每次可能拿到当时的最新版。 |
| `Semgrep SAST scan` | `--config auto` 自动选规则；输出 `semgrep-results.sarif`；同样允许 scanner 非零退出后继续。 |
| `Install Trivy CLI` | 下载固定版本 `0.69.3` 并安装到 `/usr/local/bin/trivy`。 |
| `Trivy FS scan` | 扫整个工作区的依赖/文件系统漏洞，只取 `HIGH,CRITICAL`，忽略尚无修复的项；有发现时 `--exit-code 1`，但 step 允许继续。 |
| `Upload Trivy SARIF` | 仅在 GHAS 变量打开时把 Trivy SARIF 写入 GitHub Code Scanning。注意这里只上传 Trivy，不上传 Gitleaks/Semgrep。 |
| `Generate static security HTML summary` | 运行仓库脚本，把 SARIF 汇总成人看的 `static-security-summary.html`；`always()` 使其在 scanner 报错后仍尝试运行。 |
| `Package all static security reports` | 收集存在的三个 SARIF 和 HTML，生成带时间、commit、文件清单的 `manifest.txt`，再压成 `ci-security-reports.zip`。缺一个报告只打印 `Missing report`，不会在此处立即失败。 |
| `Upload static security reports package` | 上传名为 `ci-security-reports-package` 的 artifact；若 zip 不存在则失败。CD 之后按 CI run ID 下载它。 |
| `Summarize static security findings` | 再读三个 SARIF，跳过已接受的 suppression，把 SARIF level 粗映射到 high/medium/low/info，写入 run summary。 |

最后一个摘要脚本的严重度是**展示口径**：`error → high`、`warning → medium`、`note/info → info`；它不是完整 CVSS 归一化。CD 还会用自己的逻辑重新判 Critical/High/Medium，所以 CI summary 与 CD gate count 的口径并非逐字相同。[源码][ci-source]

### CI 的输出和绿灯如何解释

- 核心机器产物：`ci-security-reports-package`。
- 包内应有 `gitleaks-results.sarif`、`semgrep-results.sarif`、`trivy-results.sarif`、`static-security-summary.html`、`manifest.txt`。
- scanner step 使用 `continue-on-error`，所以「CI workflow success」主要表示流水线和证据打包成功，**不能单独证明 finding=0**。
- 安装 Semgrep、安装 Trivy、生成摘要、打包或 artifact 上传等步骤没有全部设为容错；这些基础设施错误仍可让 workflow 失败。[源码][ci-source]

## CD YAML：逐块解释

源码：[`.github/workflows/cd-security-scan-release.yml`][cd-source]。核验时它约 2,866 行、22 个 job；最新页面显示的短提交是 `291b469`。它实际上同时包含四种职责：调用 CI、构建镜像、用 GitOps 部署/验证、做安全门禁与审批。

### 顶层 `name`、`run-name` 与 `workflow_dispatch.inputs`

CD 只接受 `workflow_dispatch`，不会因为 push 自动发布。`run-name` 把 `target`、`actor` 和 run number 放进标题，Daily 正是靠标题里的 `target=PRD` 找过去 24 小时的成功生产发布。[CD 源码][cd-source] [GitHub dispatch 文档][gh-dispatch]

| input | 默认值 | 用途 |
|---|---:|---|
| `target_environment` | `UAT` | 二选一。UAT 只走 UAT 路径；PRD 也必须先完成 UAT 构建、部署和安全检查，再进入生产路径。 |
| `service_name` | `datafabric2` | `svr` 或 `web`；默认/`all`/几个兼容别名都表示两个服务。 |
| `release_tag` | 空 | 显式镜像 tag；空值时从 UAT kustomization 的 `svr newTag` 读取 `x.y.z` 并把 patch 加一。 |
| `security_break_glass` | `false` | 紧急情况下一次性越过 DAST hard gate。 |
| `security_break_glass_reason` | 空 | break-glass 打开时必须填写理由。 |
| `security_break_glass_audit_tag` | `AUTO` | `AUTO` 时生成 `INC-YYYYMMDD-RUN_NUMBER`；Daily 虽然传 `DAILY-<runId>`，但它调用的是 UAT 路径，不会用来绕过 PRD hard gate。 |

### `concurrency`

```yaml
group: secure-gitops-release-${{ github.ref }}
cancel-in-progress: ${{ github.event_name == 'push' }}
```

这份文件当前只有 `workflow_dispatch` 触发，所以表达式结果为 `false`：同一 ref 的 CD 会串行排队，不会取消正在进行的发布。若一个 PRD run 正等待 environment 审批，后续 UAT/Daily 调起的 CD 也可能一直排队。[CD 源码][cd-source] [Concurrency 文档][gh-concurrency]

### 顶层 `permissions`

- `contents: read`：默认只读代码；
- `actions: write`：创建 CI/CD dispatch、跨 run 下载 artifact，以及清理中间 artifact。

需要改 GitOps 清单的 `deploy_uat_gitops`、`deploy_prd_gitops` 单独升到 `contents: write`；需要 ECR/OIDC 的 UAT build 单独声明 `id-token: write`。这是 job 级最小权限的思路，而不是整条发布链长期拿写权限。[CD 源码][cd-source]

### 顶层 `env`

| 变量 | 作用 |
|---|---|
| `AWS_REGION` | 优先仓库变量，缺少时回退同名 secret。 |
| `GITOPS_REPO` | GitOps 仓库；缺省为当前仓库。 |
| `UAT_DAST_RUNNER_LABEL` / `UAT_DAST_RUNNER` | runner 相关兼容配置；当前 `runs-on` 实际直接写了 `AWS+UAT_GR_01`。 |
| `UAT_BASE_URL` | 真实 UAT DAST 目标；为空时矩阵会判断没有 UAT scan target。 |
| `ENABLE_UAT_SECURITY_GATE` | 是否启用真实 UAT 安全门禁。 |
| `ENABLE_GITHUB_ONLY_DAST` | 真实 UAT DAST 不可用时，是否启用本地容器 fallback；默认 `true`。 |
| `PRD_AWS_ACCOUNT_ID` | 生产 AWS account 校验值。 |
| `AI_PEN_TEST_HIGH_THRESHOLD` / `...MEDIUM...` | DAST marker 脚本的阈值参数；默认 high 0、medium 5。 |
| `BLOCK_ON_HIGH_FINDINGS` / `...MEDIUM...` | 是否把相应严重度变成 PRD hard block；默认都为 `true`。 |
| 三个 `SECURITY_BREAK_GLASS*` | 从 dispatch input 转成 shell 可读环境变量，供最终 hard gate 校验和审计。 |

`vars` 是非敏感配置，`secrets` 会被日志遮罩且只在授权 job 中取用；两者不能因为名字相似而互换。[Contexts 文档][gh-contexts]

### CD 的真正执行图

YAML 书写顺序不是执行顺序；`needs` 才是图。主干可简化为：

```text
ci_security
   └─ 有 C/H/M? ─> sast_security_review (environment: security-review)
                    └─> prepare_matrix ─> build_and_push (UAT ECR)
                                         └─> deploy_uat_gitops (environment: uat)
                                             └─> wait_uat_kubernetes
                                                 ├─> ai_pen_test (真实 UAT ZAP)
                                                 └─> independent_pentest (仅 target=PRD)

真实 UAT DAST 不可用且 target=PRD
   └─> ai_pen_test_github_only (svr/web 矩阵)
       ├─> fallback_pentest_summary
       └─> fallback_claude_review ─> fallback_claude_summary

发现需要人工判断
   ├─> pentest_security_review (environment: security-review)
   └─> dast_security_review    (environment: security-review)

target=PRD 且门禁满足
   └─> manual_release_gate ─> build_and_push_prd ─> code_scan_status
                              └────────────────────> prd_approval_context
                                                      └─> deploy_prd_gitops (environment: prd)
                                                          └─> wait_prd_kubernetes
                                                              └─> security_handover

所有分支 ─> pipeline_result_summary
```

### 22 个 job 分块说明

#### 1. `ci_security` — 调 CI 并把报告带入 release

- 用 `actions/github-script` 调 `ci-security-build.yml@main`。
- 最多约 5 分钟找新建 run；找到后每 10 秒查询一次，最多 120 次，约 20 分钟。
- CI 不成功就让当前 job 失败。
- 按精确 `run-id` 下载 `ci-security-reports-package`，解压所有 zip，遍历 SARIF。
- suppression 被接受的结果不计；包含 `CRITICAL` 的证据计 critical，SARIF `error` 或含 `HIGH` 计 high，`warning` 或含 `MEDIUM` 计 medium。
- 输出 `gate_required` 和三个 count，再把 CI artifact 重传为当前 release 的 `ci-static-security-reports`。

这里「下载 → 重新上传」让 release run 自己持有静态证据，审计时不用依赖另一个 CI run 的 artifact 页面。[CD 源码][cd-source]

#### 2. `sast_security_review` — 静态 finding 审批

仅当 CI 成功且 C/H/M 任一非零时运行，绑定 `environment: security-review`。若该 environment 配置 required reviewers，job 会在真正执行 step 前等待审批；批准后只记录「已审阅」，不会自动修改 finding。没有 C/H/M 时它 skipped，后续 `prepare_matrix` 用 `always()` 明确把这种 skip 当成正常分支。[CD 源码][cd-source] [Environments 文档][gh-environments]

#### 3. `prepare_matrix` — 决定版本和服务集合

- checkout、Python 3.12、安装 PyYAML；
- 显式 `release_tag` 优先；否则从 `deploy/k8s_config_uat/kustomization.yaml` 解析 `svr` 当前 semver 并加 patch；
- 建立 `svr` 与 `web` 两项元数据：Dockerfile、UAT/PRD ECR、kustomization、ArgoCD app、UAT URL、build args；
- 根据 `service_name` 过滤；未知 service 会得到空矩阵而非在这里硬失败；
- 输出 `service_matrix`、`fallback_matrix`、是否有 service/UAT URL/UAT deploy target，以及 `image_tag`。

`has_uat_targets` 只代表有 URL 可做 DAST；`has_uat_deploy_targets` 代表有 kustomization + ArgoCD metadata 可部署。两者故意分开。[CD 源码][cd-source]

#### 4. `build_and_push` — 构建 UAT 镜像

虽然写在 YAML 后半段，它只依赖 `prepare_matrix`，所以会在矩阵完成后尽早运行。它登录 UAT ECR，按 service 构建 `svr`/`web`，web 还验证 `/datafabric/`、API/Trino URL 和无 localhost，然后推三个 tag：版本号、`latest`、`sha-<7位>`。[CD 源码][cd-source]

#### 5. `deploy_uat_gitops` — 写 UAT GitOps 清单

依赖矩阵与 UAT 镜像构建成功，绑定 `environment: uat`，临时得到 `contents: write`。它分别 checkout 工作仓库和 GitOps 仓库，运行 `update_gitops_image.py` 更新两个服务镜像，commit 后执行 fetch/rebase/push，最多重试三次，并输出 GitOps revision。这里的「部署」本质是修改 GitOps source；真正同步由 ArgoCD 完成。[CD 源码][cd-source]

#### 6. `wait_uat_kubernetes` — 验证 UAT 真正 rollout

从 secrets 写临时 AWS profile，切到 UAT kubeconfig；在 15 分钟内轮询 deployment 镜像是否等于期望 tag，再对 `svr`、`scheduler`、`web` 执行 `kubectl rollout status`。因此 Git push 成功但 ArgoCD/Kubernetes 未收敛，发布仍失败。[CD 源码][cd-source]

#### 7. `ai_pen_test` — 真实 UAT URL 的 ZAP DAST

仅在有 UAT URL、rollout 成功且 `ENABLE_UAT_SECURITY_GATE=true` 时运行，runner 是内网自托管 `AWS+UAT_GR_01`。它：

1. 验证 Docker 可用；
2. 对去重后的 UAT URL 运行 `zaproxy:stable` baseline，最多 spider 5 分钟，`-I` 让 WARN 不直接令命令失败；
3. 生成 JSON/HTML，定制 HTML 标题；
4. 用 `ai_pen_test_gate.py` 或内置 parser 生成 marker；
5. 汇总 `has_high/medium/low`，这里只 warning，不在 scanner job 内直接阻断；
6. 上传统一 artifact `dynamic-security-report`。

真正是否阻断由后面的 review/hard gate 决定。[CD 源码][cd-source]

#### 8. `independent_pentest` — Claude Code 防御性复核

仅 `target=PRD`、真实 UAT 路径可用、rollout 成功、UAT gate 打开时运行。它在自托管 runner 安装固定版本 Claude Code，运行仓库脚本，要求 JSON `status=completed`，输出 critical/high/medium 标志，并上传 `penetration-test-report`。它是 read-only defensive review，不执行生产部署，也不替代 ZAP 或人工审批。[CD 源码][cd-source]

#### 9–12. fallback DAST 与聚合

- `ai_pen_test_github_only`：仅 PRD；当真实 UAT gate 关闭、没有 UAT URL，或真实 UAT DAST 失败时，在 GitHub runner 为 `svr`/`web` 分别构建本地镜像、启动容器、对 localhost 做 ZAP。矩阵 `fail-fast: false`、最多并行 2，某一服务失败不会主动取消另一服务。
- `fallback_claude_review`：在自托管 runner 逐服务下载 fallback DAST，矩阵最多并行 1，执行 Claude review，产出逐服务 artifact。
- `fallback_pentest_summary`：合并所有 DAST marker，输出统一 high/medium/low，并上传最终 `dynamic-security-report`；随后删除逐服务 DAST 中间 artifact。
- `fallback_claude_summary`：合并各服务 Claude counts，生成统一 HTML，上传最终 `penetration-test-report`；随后删除逐服务 Claude 中间 artifact。

fallback 的目标是候选镜像的本地容器，不是 UAT 网络环境，因此它能覆盖应用 HTTP baseline，却不能证明 UAT ingress、WAF、TLS、真实认证链路都正确。[CD 源码][cd-source]

#### 13–14. `pentest_security_review` 与 `dast_security_review`

两者都绑定 `security-review` environment，并且只在确有相应 C/H/M finding 时出现：前者审 Claude finding，后者审 ZAP 的 high/medium。它们把「scanner 有发现」转换成可审计的人工决定；批准后允许 hard gate 继续，拒绝或未批准则 PRD 主链不能完成。[CD 源码][cd-source]

#### 15. `manual_release_gate` — 统一 PRD 安全决策

名字里有 `manual`，但这个 job 自己没有 `environment`；真正人工等待来自前两个 `security-review` job，之后这里汇总真实 UAT 或 fallback 分支：

- high/medium 是否按仓库变量构成 hard block；
- 对应 `dast_security_review` 是否已批准；
- 是否启用 break-glass；
- break-glass 是否来自一次 `workflow_dispatch`、有 reason、有 audit tag；
- 最终输出 `decision`、`pentest_result`、`source`、high/medium/low。

低危仅 warning。若 DAST review 已批准，decision 可从 block 改为 allow。break-glass 只绕安全 hard gate，不会伪造 scanner report，也不会跳过后续 PRD environment 审批。[CD 源码][cd-source]

#### 16. `build_and_push_prd` — 重新构建并推生产镜像

只在 PRD 且统一门禁成功后运行。它先验证 AWS profile 确实属于预期 PRD account，再调用仓库 `scripts/build.sh` 按 PRD 参数构建，验证 web 生产 endpoint，调用 `tag_image.sh` 推版本 tag，再推 `sha-<7位>`。[CD 源码][cd-source]

#### 17. `code_scan_status` — 给最终审批补充代码扫描状态

在 PRD image 构建后查「源 commit」对应的 CI run 和 `Code Scan` job。由于 GitOps bot commit 不会重新触发 CI，它最多向父 commit 回溯 20 层，但只跳过严格匹配 `chore(uat|prd): deploy ...` 且仅改 kustomization 的 commit；普通代码 commit 没有 CI 时不会借用更旧结果。输出 PASS/FAIL/PENDING/SKIP、原因和链接，供 PRD approval 标题使用。[CD 源码][cd-source]

#### 18. `prd_approval_context` — 生成审批人真正需要看的摘要

它把 DAST 来源和 H/M/L 位、Claude C/H/M 位、代码扫描状态、版本号、PRD image 状态压成短标题，例如 `DAST PASS (...) | Claude Code PASS (...) | Code scan PASS`，同时把详细原因写到 summary。[CD 源码][cd-source]

#### 19. `deploy_prd_gitops` — 真正的生产 environment 审批与 GitOps 修改

job 名动态包含上面的安全摘要，并绑定 `environment: prd`。若 PRD environment 有 required reviewers，审批发生在 job 开始之前。批准后更新 PRD kustomization，commit/rebase/push，ArgoCD 再自动同步。这里是生产变更真正发生的地方。[CD 源码][cd-source] [Environments 文档][gh-environments]

#### 20. `wait_prd_kubernetes` — 验证生产 rollout

与 UAT 验证同构，但使用 `eks_prd` profile、生产 deployment 和 PRD ECR；既检查 deployment 当前 image，也等待 rollout 完成。仅仅 GitOps commit 成功不算 release 完成。[CD 源码][cd-source]

#### 21. `security_handover` — 完成标记

只有门禁、PRD image、GitOps deploy、Kubernetes rollout 全部成功才运行，写一条安全交接完成消息。它没有额外部署动作，是主链完成的显式审计节点。[CD 源码][cd-source]

#### 22. `pipeline_result_summary` — 无论成败都汇总，并对 PRD 收口

`if: always()` 让它收集所有 stage 的 success/failure/skipped、DAST 来源和 finding 标志，并解释部分 skip 原因。若目标是 PRD，而 PRD deploy、rollout、handover 任何一项不是 success，它主动 `exit 1`；因此前面某些条件被 skip 时，外层 PRD 也不会被误报为完整成功。[CD 源码][cd-source]

### UAT 与 PRD 两种输入的实际区别

| `target_environment` | 必走 | 条件路径 | 不会做 |
|---|---|---|---|
| `UAT` | CI、SAST review（若有 finding）、矩阵、UAT image、UAT GitOps、rollout；若配置了 gate+URL 则做真实 UAT ZAP | ZAP 取决于 `ENABLE_UAT_SECURITY_GATE` 和 URL | Claude PRD review、fallback PRD profile、PRD build/deploy/approval |
| `PRD` | 先走同一套 UAT candidate 路径，再完成安全决策、PRD image、PRD environment 审批、GitOps、rollout | 真实 UAT DAST/Claude 或 fallback DAST/Claude 二选一；有 finding 时出现 security-review | 不会绕过 UAT 直接写 PRD |

### CD 最终产物

- `ci-static-security-reports`：从 CI 精确 run 复制进来的静态证据；
- `dynamic-security-report`：真实 UAT ZAP 或 fallback 聚合后的 JSON/HTML/marker/Markdown；
- `penetration-test-report`：真实 UAT 或 fallback 聚合后的 Claude JSON/Markdown/HTML；
- run summary：面向审批人的状态、链接、decision 与各 stage result。

不是每次 run 都应有全部三个 artifact：例如 UAT 输入不会跑 PRD-only Claude 分支；禁用 DAST 时也不会产生动态报告。artifact 是否缺失必须结合 job result 与条件解释。[CD 源码][cd-source] [Artifacts 文档][gh-artifacts]

## Daily UAT YAML：逐块解释

源码：[`.github/workflows/daily-uat-security-scan.yml`][daily-source]。它不是第四套 scanner，而是一个**有条件的夜间编排器**：先判断最近是否真的发布过 PRD，再调用 CD 的 UAT 模式，然后复制报告并额外做 Claude review。

### 顶层块

```yaml
on:
  schedule:
    - cron: "0 16 * * *"
  workflow_dispatch:
concurrency:
  group: daily-uat-security-scan
  cancel-in-progress: false
permissions:
  actions: write
  contents: read
```

- GitHub cron 使用 UTC；`16:00 UTC` 在全年 UTC+8 的香港是次日 `00:00`。
- 也可人工触发，便于验证或补跑。
- 所有 Daily run 共用一个 concurrency group；旧 run 不取消，新 run 排队。
- `actions: write` 用于 dispatch CD；`contents: read` 用于 checkout review 脚本。[Daily 源码][daily-source] [Scheduled events 文档][gh-schedule]

### 1. `check_recent_prd_release`

- 列出 CD workflow 的 `workflow_dispatch` 且 status=success 的 runs；
- 以当前时间向前 24 小时为窗口；
- 从 `name + display_title` 中找包含 `target=PRD` 的第一条；
- 输出 `should_run` 与 `release_run_url`。

找到时 summary 写「daily scan will run」；找不到时写「没有启动 UAT build/deploy/scan/review」。因此 eligibility job 成功而其他 job skipped 是明确设计，不是漏执行。[Daily 源码][daily-source]

### 2. `run_uat_security_pipeline`

只有 `should_run == true` 才运行。它 dispatch 同一份 CD workflow，固定参数是：

- `target_environment: UAT`；
- `service_name: datafabric2`；
- `release_tag: ""`，所以 CD 会自动 bump patch；
- break-glass false；audit tag 写 Daily run ID。

它最多约 10 分钟寻找下游 run（60 × 10 秒），再最多约 60 分钟等待完成（240 × 15 秒）。下游 CD 不是 success 就让 Daily 失败；成功后输出精确 downstream run ID/URL。注意：Daily 自己不执行 Gitleaks、ZAP 或 kubectl，真正工作仍由 CD 完成。[Daily 源码][daily-source]

### 3. `publish_scan_reports`

依赖 CD 成功，用下游 run ID 下载：

- `ci-static-security-reports`，解 zip 并要求存在 `static-security-summary.html`，重传为 `daily-uat-static-security-report`；
- `dynamic-security-report`，重传为 `daily-uat-dynamic-security-report`。

重传让 Daily run 自己拥有当天的静态/动态证据；缺任一必要报告就失败，而不是上传空 artifact。[Daily 源码][daily-source]

### 4. `claude_pentest_review`

同样依赖 CD 成功，在自托管 UAT runner：

1. checkout 仓库；
2. 从下游 CD 下载 `dynamic-security-report`；
3. 安装 Node 26.12.1 和固定 Claude Code 版本；
4. 把 DAST artifact 作为 `--artifact-dir` 输入执行 defensive review；
5. 要求 JSON `status=completed`；
6. 生成 consolidated HTML；
7. 上传 `daily-uat-penetration-test-report`。

这个 job 与 `publish_scan_reports` 没有彼此依赖，两者在 CD 成功后可以并行；一个失败不会自动取消另一个，但 Daily 总体会反映失败。[Daily 源码][daily-source]

### Daily 的 skip 语义

若过去 24 小时没有成功 PRD：

```text
check_recent_prd_release = success, should_run=false
run_uat_security_pipeline = skipped
publish_scan_reports      = skipped（默认 needs 语义）
claude_pentest_review     = skipped（默认 needs 语义）
workflow 外层可能仍显示 success
```

这表示 **Not Applicable / 当天无新生产发布**，不是「扫描了且 0 finding」。若有符合条件的 PRD release，则三个报告 artifact 都应按实际 job 路径核验。[Daily 源码][daily-source]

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
- 本文逐块解析的固定快照：[CI `8bb4c30`][ci-source-snapshot] / [CD `291b469`][cd-source-snapshot] / [Daily `291b469`][daily-source-snapshot]
- [Claude penetration review 脚本][claude-script]
- [静态安全摘要生成脚本][summary-script]
- [目标仓库 API/workflow/run/artifact 核验底稿][input-contract]
- [GitHub Actions workflow syntax][gh-workflow-syntax] / [Contexts][gh-contexts]
- [GitHub Actions concurrency][gh-concurrency] / [Environments][gh-environments] / [Artifacts][gh-artifacts]
- [GitHub REST: Create a workflow dispatch event][gh-dispatch] / [Scheduled events][gh-schedule]

[actions]: https://github.com/csop-ai/datafabric2/actions
[ci-source]: https://github.com/csop-ai/datafabric2/blob/main/.github/workflows/ci-security-build.yml
[cd-source]: https://github.com/csop-ai/datafabric2/blob/main/.github/workflows/cd-security-scan-release.yml
[daily-source]: https://github.com/csop-ai/datafabric2/blob/main/.github/workflows/daily-uat-security-scan.yml
[ci-source-snapshot]: https://github.com/csop-ai/datafabric2/blob/8bb4c30dcab8169741db5424de690e6a567f7f3a/.github/workflows/ci-security-build.yml
[cd-source-snapshot]: https://github.com/csop-ai/datafabric2/blob/291b46982c56008b36b7404b9a191c32d0a924ca/.github/workflows/cd-security-scan-release.yml
[daily-source-snapshot]: https://github.com/csop-ai/datafabric2/blob/291b46982c56008b36b7404b9a191c32d0a924ca/.github/workflows/daily-uat-security-scan.yml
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
[gh-workflow-syntax]: https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax
[gh-contexts]: https://docs.github.com/en/actions/reference/workflows-and-actions/contexts
[gh-concurrency]: https://docs.github.com/en/actions/how-tos/write-workflows/choose-when-workflows-run/control-workflow-concurrency
[gh-environments]: https://docs.github.com/en/actions/how-tos/deploy/configure-and-manage-deployments/manage-environments
[gh-artifacts]: https://docs.github.com/en/actions/how-tos/writing-workflows/choosing-what-your-workflow-does/storing-and-sharing-data-from-a-workflow
[gh-dispatch]: https://docs.github.com/en/rest/actions/workflows#create-a-workflow-dispatch-event
[gh-schedule]: https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule
