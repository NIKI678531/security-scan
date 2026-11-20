# GitHub input contract — `csop-ai/datafabric2`

Status: **VERIFIED 2026-11-03 (Phase 0)** against the private repository through the GitHub API (read-only), the
three workflow files on `main` and the report-generator scripts in `.github/scripts/`. Items still marked
☐ are open. Real artifacts were downloaded only to a local, non-synced working folder for verification and are
**not** committed (they contain real findings); the fixtures in `backend/tests/fixtures` and
`backend/sscc/samples.py` reproduce their *structure* with synthetic content.

Verification evidence: workflow files at `main`, runs listed below, artifacts `ci-security-reports-package`
(runs 41041834745, 41041642705, 41027810155) and `ci-static-security-reports` (run 41027794387).

## 1. Repository

| Field | Value | Status |
|---|---|---|
| Organisation / repository | `csop-ai/datafabric2` (private) | verified |
| GitHub repository ID | `1279783363` | verified |
| Default branch | `main` | verified |
| GitHub App installation ID | — | ☐ known once the read-only SSCC GitHub App is installed |
| Application ID in SSCC | `datafabric2` | decided |
| Environments | `UAT` only — every DAST scan (CD `target=UAT` and `target=PRD`) runs against UAT before deployment | verified |

## 2. Workflows

SSCC matches runs by **workflow ID**. Registry document: `backend/registry/datafabric2.json`.

### 2.1 `CI Security Build Pipeline` — ID `310525146`, `.github/workflows/ci-security-build.yml`

| Field | Observed | Status |
|---|---|---|
| Triggers | `push` and `pull_request` to `main` (`paths-ignore: **/*.md`), `workflow_dispatch`; also dispatched by the CD pipeline | verified |
| Jobs | one job: *Code Scan (SAST + Secrets + Dependency)* | verified |
| Tools | Gitleaks 8.24.2 (`--redact`, SARIF; SARIF reports driver version `v8.0.0`), Semgrep OSS 1.183.0 (`--config auto`, 1 074 rules), Trivy 0.69.3 (`fs`, `--severity HIGH,CRITICAL --ignore-unfixed`) | verified |
| Scanner steps | `continue-on-error: true`; packaging and upload `if: always()` → reports are uploaded even when a scan step fails | verified |
| History | 175 runs since 2026-07-10: push/main 128 (16 failure), workflow_dispatch 32, pull_request 15 (`codex/*`, `feat/*`) | verified |
| PR runs | preliminary observations (plan §7.4) | decided |
| Expected cadence | 168 h (push-driven; quiet weeks are possible) | decided — review after UAT |

### 2.2 `CD Security Scan Release Pipeline` — ID `363877354`, `.github/workflows/cd-security-scan-release.yml`

| Field | Observed | Status |
|---|---|---|
| Triggers | `workflow_dispatch` only. Inputs: `target_environment` UAT/PRD, `service_name`, `release_tag`, break-glass fields | verified |
| Run name | `CD Security Scan Release Pipeline \| target=<UAT\|PRD> \| actor=… \| run=…` → stored as `display_title`; `target=PRD` success = production deployment ("last deploy") | verified |
| Flow | dispatches CI and waits → copies its reports → (SAST review gate when findings need approval) → build/deploy UAT → ZAP baseline against UAT → (PRD) Claude Code review → approval → PRD deploy. Fallback path: GitHub-only DAST + Claude review per service | verified |
| Long waits | PRD runs wait for approval (e.g. run 41027794387 waiting at *Review SAST Critical High Medium Findings*); SSCC polls every 15 min until completed | verified |
| History | 29 runs since 2026-09-22 (22 success, 5 failure, 2 in progress). Older runs used a Nuclei validation job that no longer exists | verified |
| Expected cadence | 336 h (release-driven) | decided — review after UAT |

### 2.3 `Daily UAT Security Scan and pentest pipeline` — ID `364966805`, `.github/workflows/daily-uat-security-scan.yml`

| Field | Observed | Status |
|---|---|---|
| Triggers | `schedule: 0 16 * * *` (00:00 HKT) + `workflow_dispatch` | verified |
| Gate | job 1 looks for a successful CD `target=PRD` run in the previous 24 h. **None → all other jobs are skipped, no artifacts, conclusion `success`** → SSCC records **Not Applicable** (not Missing Artifact, not zero) | verified (e.g. run 41479426984) |
| When it runs | dispatches CD `target=UAT`, copies its static and dynamic reports, runs a Claude Code review on a self-hosted runner | verified (runs 35888240334, 36160296703) |
| History | 20 runs since 2026-09-23, all `schedule`, all `success` (most gated) | verified |
| Expected cadence | 24 h — gated (Not Applicable) runs count as "schedule fired" for freshness | decided |

### 2.4 Basic / Deep 执行关系与重复扫描风险

2026-11-03 核验快照显示，CI 同时接受 PR、`push main` 与 `workflow_dispatch`，而 CD 的 `ci_security`
会 dispatch `ci-security-build.yml@main`。所以同一代码进入 release 时可能经历 PR Basic、合并后 main Basic，
以及 CD 再次 dispatch 的 Basic。前两者分别代表候选反馈与正式 main 基线；若第三次与 main CI 的
`source_sha + scan profile` 相同，则是冗余计算，不应作为新的 CD Finding 集合。

SSCC 当前已通过 Artifact contract 阻止结果重复计数：CI source Artifact 被解析；CD 的
`ci-static-security-reports` 与 Daily 的转存 Artifact 是 copy，只存档不解析。目标规则与 Fingerprint / Coverage
边界见 [CI / CD 扫描分层、指纹与状态判定标准](scan-classification-and-fingerprint.md)。在取得两个具体重复
Run ID 前，本文只能证明 workflow 存在重复执行路径，不能声称某一个 PR 已由同一 event 实际触发两次。

ADR 0021 后，Pipeline / Workflow / scanner Source 不进入 Fingerprint；同一 Asset Scope 内规范化
`Rule + Finding + Location` 完全相同的独立 source scan 只增加 Observation，不增加 Finding。copy / reference
仍不解析。状态则按各 Scan Series 的有效快照聚合，不能用一个 Pipeline 的空结果关闭另一个已绑定 Series
仍在报告的 Finding。

## 3. Artifacts and contract

**Retention is 7 days** (`expires_at = created_at + 7 d`). Artifacts older than that are gone; SSCC must store
them in Blob on first ingestion. Historical backfill of *results* is therefore limited to the last 7 days; run
metadata goes back to 2026-07-10.

| Workflow | Artifact | Contents | Contract rule |
|---|---|---|---|
| CI | `ci-security-reports-package` (~210 KB) | **nested zip**: `ci-security-reports.zip` → `ci-security-reports/{gitleaks,semgrep,trivy}-results.sarif`, `static-security-summary.html`, `manifest.txt` | required |
| CD | `ci-static-security-reports` | byte-for-byte the dispatched CI run's package | **copy** (archived, not parsed) |
| CD | `dynamic-security-report` | ZAP baseline `-J` traditional JSON `datafabric2-uat-dast-report-<n>.json` (one per UAT URL) + `.html`, `.md`, and `.marker.json` gate markers; fallback path: `zap-report-*`, `*-pentest-report-*` | required when *UAT Dynamic Security Baseline (ZAP)* or *Pre-UAT DAST Baseline Summary* ran |
| CD | `penetration-test-report` | `claude-pentest-review.json` + `.md` + `penetration-test-summary.html` (fallback: consolidated `claude-fallback-artifacts/`) | required when *UAT Penetration Review (Claude Code)* or *Claude Code Penetration Review Summary* ran |
| CD | `<service>-fallback-dast-report`, `<service>-fallback-claude-reviewed` | per-service inputs of the consolidated reports above | **copy** |
| Daily | `daily-uat-static-security-report`, `daily-uat-dynamic-security-report` | copies of the dispatched CD run's reports | **copy** |
| Daily | `daily-uat-penetration-test-report` | `claude-pentest-review.json` + `.md` + `penetration-test-summary.html` | required when *Run Claude Code penetration review* ran |

Rules are evaluated against the run's **job outcomes** (`GET …/runs/{id}/jobs`): an artifact is missing only if
the job that produces it actually ran. Copies prevent the same scan from being counted twice (CI results are
ingested from the CI run itself). Unregistered artifacts are still parsed and flagged `artifact.unregistered`.

### Derived / companion files (never parsed as findings)

- `*.marker.json` — DAST gate counts `{high, medium, low, info, has_high, …}`; SSCC recomputes them from the ZAP
  alerts and fails the run (`summary.mismatch`) if they differ.
- `post-uat-pentest-report.json` — consolidated ZAP + Claude summary.
- `*.html`, `*.md`, `manifest.txt` — human-readable only (ADR-0006).

## 4. Format facts that shaped the parsers

1. **The "13 results, HTML shows 0" case is reproduced on real data.** Semgrep returned 13 results with **no
   `result.level`**; severity exists only in `rule.defaultConfiguration.level` (8 warning, 3 error, 2 note →
   8 Medium, 3 High, 2 Low). **All 13 carry `suppressions: [{"kind": "inSource"}]`** (`nosemgrep`), and
   `generate_security_summary.py` skips suppressed results — that is why the HTML showed 0. SSCC tracks them as
   findings, marks the observation *Suppressed in source* and raises `results.suppressed_in_source`.
   ☐ **Policy decision (Security/IT):** keep tracking in-source suppressions as findings until a False Positive
   is approved (current default), or import them with a different initial status.
2. Semgrep OSS writes `fingerprints.matchBasedId/v1 = "requires login"` for **every** result. Placeholder
   fingerprints are ignored; identity falls back to rule + file + symbol + snippet hash (otherwise unrelated
   results in the same file would merge).
3. Semgrep reported 54 `toolExecutionNotifications` (52 *Syntax error*, 2 *Internal matching error*) → warning
   `tool.execution_notifications` (files may not have been analysed).
4. Trivy SARIF: 7 results, `level: error`, rule `security-severity` present, uppercase severity tags; package,
   installed and fixed version parsed from the message; manifest `…/requirements.txt`.
5. Gitleaks runs with `--redact`; SSCC still stores only a keyed hash and a mask.
6. AI Review in `datafabric2` is **Claude Code** (`run_claude_pentest_review.py`, CLI 2.1.280, JSON schema):
   `status` (`completed`/`skipped`/`error`), `counts`, ≤ 25 `findings` with `severity`, `confidence`, `title`,
   `category`, `affected_components`, `evidence[]`, `impact`, `recommendation`, `validation_status`,
   `related_scanner_findings`. Non-completed reviews raise `ai.not_completed` (never "zero AI findings");
   `counts` must match the findings; per-run IDs (`CC-001`) are not used for identity. The Codex Security
   parser remains available for applications that use the `security-scan` skill.

## 5. Run semantics

| Question | Answer | Status |
|---|---|---|
| Conclusions observed | `success`, `failure`; CD also `waiting`/`pending` while awaiting approval | verified |
| Gate failure still uploads? | CI: yes (`if: always()`). CD: artifacts uploaded by each job as it completes | verified |
| Re-runs (`run_attempt` > 1) | none observed; SSCC re-ingests on a higher attempt | ☐ observe during UAT |
| Earliest run metadata | CI 2026-07-10, CD 2026-09-22, Daily 2026-09-23 | verified |
| Earliest artifacts available | 7 days back from today | verified |
| Delay until artifacts are listable | artifacts v4 are listable as soon as the uploading job finishes | verified (API) |
| Branch → environment | default branch `main` → official; other branches (PRs) → preliminary; DAST → UAT | verified |

## 6. Verification checklist (sign-off)

- [x] Workflow IDs, file names, triggers recorded for all three workflows
- [x] Artifact table complete; retention known (7 days → ingest within hours, reconcile every 15 min)
- [x] Schema/tool versions recorded; parser adapters exist for each (SARIF, ZAP JSON, Claude review)
- [x] Failed-gate and gated-skip behaviour known for each workflow
- [x] Real CI packages imported through the SSCC pipeline twice: 20 raw = 20 imported each, idempotent
- [ ] GitHub App installed (read-only: Metadata, Actions, Checks, Pull requests); installation ID recorded.
      Contents access is **not** needed (SSCC reads no source).
- [ ] Owners, escalation contact and Entra groups filled in `backend/registry/datafabric2.json`
- [ ] Policy decision on in-source suppressions (§4.1)
- [ ] ZAP and Claude review samples captured from the next PRD release (all older ones have expired)

Signed: Security/IT ____________ Platform/IT ____________ `datafabric2` Owner ____________
