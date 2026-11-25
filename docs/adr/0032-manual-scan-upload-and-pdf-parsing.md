# ADR 0032 — 手动上传扫描结果与 PDF 解析

* Status: Accepted（2026-11-24，需求方四轮 grill 后确认；实施见 [Spec 0016](../specs/0016-manual-scan-upload.md)，待批准）
  Superseded in part by [ADR 0034](0034-admin-owner-split-priority-by-application-and-simpler-upload.md)（2026-11-25）：D2 / D5 的 PDF 扩展为 PDF / Word、D3 上传信息（工具或厂商选填，删除测试范围与复测类型）、D7 序列键与复测类型、D8 按测试范围确定 Asset Scope、D10 新增应用入口
* Related: [ADR 0006](0006-html-reports-not-a-data-source.md)、[ADR 0008](0008-job-aware-artifact-contract.md)、
  [ADR 0018](0018-scan-provenance-and-coverage-aware-retest.md)、[ADR 0021](0021-source-independent-occurrence-fingerprint-and-series-state.md)、
  [ADR 0025](0025-scan-onboarding-status-and-page-data-boundaries.md)、[ADR 0030](0030-overview-hosts-remediation-board.md)、
  [ADR 0031](0031-three-roles-configurable-permissions-and-scope.md)、[input-contract.md](../input-contract.md)、[threat-model.md](../threat-model.md)
* Supersedes（部分）：
  * ADR 0006「HTML、`report.md` 等人读文件从不解析」中的 **PDF**：PDF 报告可以被解析成待确认草稿，经人逐条确认后入库（D5）；
    HTML / Markdown 仍不解析，PDF 本身仍不直接计数；
  * ADR 0025 D1「仅 Dashboard Admin 在接入检查全部通过后置为已接入」对**仅手动来源**的应用：首次确认入库即为「已接入（手动）」（D10）；
  * PRD §1.1「定时从 GitHub Actions 下载」作为唯一输入的表述；CONTEXT.md「Scan Run = 一次 GitHub Workflow Run」；CLAUDE.md 铁律 2 的「只认 SARIF / JSON 原件」。
  * 不变：SSCC 不执行扫描、不写 GitHub（铁律 1）；To do / Done 只由有效扫描事实决定（ADR 0020 / 0021）。
* 原型：已同步（[docs/design/prototype/index.html](../design/prototype/index.html)）。

## Context

部分漏洞检测结果不在 GitHub 上：第三方渗透测试报告（多为 PDF）、其他团队或工具的扫描结果，以及根本没有 GitHub 流水线的应用。
SSCC 目前只有 GitHub 采集与 CLI `import-local`（仍需伪装成 GitHub Run），没有上传接口；PDF 只作证据不解析。
SSCC 自身不调用任何外部模型（总览「AI 风险总结」由规则模板生成）。

## Decision

1. **入口与用途。** 安全问题 › 扫描运行页头「上传扫描结果」，需要 `upload_scan_results`（ADR 0031），只能选择该功能数据范围内的应用。
   每次上传先选「上传到哪个应用」；从扫描运行中某个应用的分组进入时预填。同一入口有两种用途：
   * **数据接入**：应用没有 GitHub 流水线时，手动上传就是它的接入方式（D10）；
   * **扫描结果补充**：已接入 GitHub 的应用补充 GitHub 上没有的检测（如第三方渗透测试），与 GitHub 结果计入同一看板与统计。
2. **三种方式。**
   * **文件**：SARIF 2.1.0 与已支持的 JSON（Trivy、Gitleaks、ZAP、Claude Code review、Codex Security），走与 GitHub Artifact 相同的 Parser 与数据质量闸门；
   * **PDF 报告**：系统解析出待确认草稿（D5）；
   * **手工录入**：逐条填写标题、严重度、Rule（CVE / CWE / 厂商问题编号，可空）、位置、描述、修复建议；可附 PDF、Excel 或截图作证据（不解析）。
   Excel 模板批量导入本期不做（PRD §14.2 D10）。
3. **上传信息。** 必填：应用、测试类型（渗透测试 / SAST / DAST / SCA / Secret / 其他）、工具或厂商、测试范围（已登记的仓库或环境，或自由填写的 URL / 范围）、
   测试完成日期、复测类型（首次 / 完整复测 / 部分复测；部分复测需选出本次复测的问题）。选填：版本或 commit、备注。
4. **确认入库。** 三种方式都先得到一份「待确认草稿」（文件为解析结果与计数，PDF 为抽取结果，手工录入为所填条目），由上传人逐条核对、可修改，点「确认入库」后才写入。
   草稿不进入任何统计、看板或提醒；上传人可放弃草稿（写审计）。确认入库的结构化记录是正式数据，原始文件按 SHA-256 内容寻址保存、只写一次。
5. **PDF 解析。** 已知报告模板用版本化的专用解析器（确定性，与其他 Parser 一样登记版本、可 Replay）；识别不了的模板调用**公司批准的 AI 服务**抽取，
   抽取结果同样只进草稿、必须人工确认。使用哪家 AI 服务、哪些厂商模板先做，记为 PRD §14.2 D8 / D9，实施前确定；AI 服务获批前，识别不了的 PDF 只存证并转为手工录入（PDF 与表单并排）。
   启用 AI 抽取前须在 threat-model 中评估（报告内容会发送给该服务）并由安全负责人确认。
6. **手动运行。** 每次上传是一条来源为「手动上传」的 Scan Run（编号 `M-000123`，无 GitHub Run ID），在扫描运行列表中按应用显示；
   运行详情显示上传信息、文件与 SHA-256、解析结果、草稿 / 已确认 / 已作废状态、四阶段状态（接收报告、格式解析、规则处理、结果写入；结果写入在确认后发生）与数据质量。
7. **手动检测序列与状态。** 手动上传归属一条手动 Scan Series，键为「应用 + 测试类型 + 工具或厂商 + 规范化测试范围」。
   * 首次：出现的问题为 To do；完整复测：同一序列中未再出现的问题在确认后得到有效 absent 快照；部分复测：只对所选问题判定出现 / 消失。
   * 仍按 ADR 0021：一个问题只有在所有 active、曾发现它的序列都有更新且有效的 absent 快照后才 Done——手动序列关不掉 GitHub 序列发现的问题，反之亦然。
   * 同一序列内快照按「测试完成日期 + 上传编号」排序，晚上传的旧报告不会覆盖新结论；任何人都不能手工把问题改为 Done。
8. **Asset Scope 与 Fingerprint。** 测试范围选择已登记仓库时 Asset Scope 为该仓库，选择已登记环境时为「应用 + 环境」，其余为「应用 + 手动范围」。
   手工录入与 PDF 抽取的 Fingerprint：Rule 按 CVE → CWE → 厂商问题编号 → 规范化标题取第一个；Finding 为规范化标题（Rule 已取标题时为固定值）；
   Location 为规范化 endpoint + method + parameter，或仓库相对文件路径 + symbol（行号只作证据，不进入 Fingerprint，与现有规则一致）。
   只有 Asset Scope 与三元组完全一致时才与 GitHub 扫描的问题合并，不做模糊合并。
9. **SLA 与统计。** 确认入库的手动数据计入正式指标、SLA 与提醒（应用为 `dry_run` 时除外）。问题的首次出现、SLA 起算与整改耗时以**确认入库时间**计，
   测试完成日期作为事实字段保留，避免几周前的报告一上传即逾期。
10. **仅手动来源的应用。** 持有 `maintain_application` 的人在总览「应用列表」标题行「新增应用」登记：名称、重要程度、负责人（需 `maintain_owners`）、通知对象；
    仓库与 Workflow 可不填。首次确认入库后由系统置为「已接入（手动）」并写审计；手动序列没有预期频率，不产生「长时间未运行」运行异常。
11. **作废而非删除。** 持有 `void_manual_upload` 的人可「作废本次上传」，原因必填。作废以追加记录排除该次上传的 Observation 与快照，
    重新投影状态；只由该次上传发现的问题从列表与统计中撤下并标记「来源已作废」；原件、草稿与审计保留。
12. **整改包。** 手动来源的问题在整改包中以确认后的结构化记录和原报告页码引用（PDF 第 n 页）代替 SARIF 片段；Secret 与未脱敏内容仍不进包。
13. **安全。** 单文件 ≤ 50 MB；PDF 在无网络、无脚本执行的进程中解析；ZIP 沿用现有安全解压限制；原件只以附件方式下载，不内联渲染；
    扫描器与报告文本仍按纯文本渲染；所有上传、确认、放弃、作废写审计并带 `application_id`。

## Consequences

* 新增上传 API、草稿存储、手动 Scan Run / Series、作废记录与 PDF 解析器框架；`scan_runs` 不再假设一定有 GitHub Run ID。细节见 Spec 0016。
* GitHub 仍只读，SSCC 仍不扫描；新增的是「人把已有结果交给系统」的第二条输入路径。
* 不同厂商的 PDF 质量差异大，解析器维护是持续成本；人工确认是硬性环节，系统不能保证抽取完整。
* AI 抽取会把报告内容发送到外部服务，获批前不启用。
* CLAUDE.md 铁律 2、PRD §1 / §7 / §11、input-contract、fingerprint-generation-rules、sla-policy、threat-model、CONTEXT.md 同步修改。
