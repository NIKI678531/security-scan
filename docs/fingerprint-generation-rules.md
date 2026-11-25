# Fingerprint 生成与审查规则

* Status: Approved target（2026-11-13；待 Spec 0009 实现）
* Decision: [ADR 0021](adr/0021-source-independent-occurrence-fingerprint-and-series-state.md)
* Implementation: [Spec 0009](specs/0009-source-independent-fingerprint-and-series-state.md)
* Current code gap: `backend/sscc/ingestion/fingerprint.py` 仍是旧 v1，实施时直接替换并重建合成数据
* 手动上传（手工录入 / PDF / Word 抽取）：[ADR 0032](adr/0032-manual-scan-upload-and-pdf-parsing.md) D8 · [ADR 0034](adr/0034-admin-owner-split-priority-by-application-and-simpler-upload.md) D9–D11 · [Spec 0016](specs/0016-manual-scan-upload.md)（2026-11-24 决定；2026-11-25 按 ADR 0034 改为按位置确定 Asset Scope、序列键去掉工具或厂商与测试范围；未实施），见 §2、§4.6

## 1. 身份原则

Fingerprint 表示“某个资产上、某个具体位置的一个漏洞”。只使用：

| Rule | Finding | Location |
|---|---|---|
| 漏洞规则或标准分类 | 漏洞本身的稳定内容特征 | 漏洞发生的规范化位置 |

`Source`、scanner、Pipeline、Workflow、Run、Artifact、commit、时间、Severity 和修复信息都不进入 Fingerprint。
它们保存在 Observation / Scan Series 中，用于来源、数据质量和状态判定。

系统不建立父级漏洞标识。不同规范化 Location 就是不同 Fingerprint、不同 Finding，各自独立 To do / Done。
完全相同的三元组跨 Run、Pipeline 或 scanner 出现时，在同一资产范围内归入同一 Finding。

## 2. 精确公式

```text
identity = ["v1", canonical_rule, canonical_finding, canonical_location]
material = compact_json(identity)
fingerprint = sha256(utf8(material)).hexdigest()
```

`compact_json` 是固定顺序、UTF-8、无额外空格的 JSON 数组。Fingerprint 为 64 位小写十六进制。

Fingerprint 本身不含资产，但数据库唯一键必须包含资产范围：

```text
finding_unique_key = (asset_scope_key, fingerprint)
```

| 类型 | asset_scope_key |
|---|---|
| SAST / Secret / Dependency / AI Review | GitHub Repository ID |
| DAST | Application ID + Environment ID |
| 手动上传，位置为仓库相对文件路径 | 该应用登记的 Repository ID；应用没有或有多个登记仓库、无法唯一确定时为 Application ID，不与 GitHub 扫描的问题合并 |
| 手动上传，位置为 URL | 按域名（§3.4 规范化的 host）匹配到的已登记环境：Application ID + Environment ID；匹配不上：Application ID + 规范化域名 |
| 手动上传，没有位置 | Application ID |

手动上传按每条记录的位置判断（ADR 0034 D10），上传信息不参与。
因此两个 Application 中相同的三元组不会错误合并；UAT 与 Production 也分别管理。

## 3. 公共标准化

### 3.1 文本

用于 Rule / Finding 语义的普通文本执行：Unicode NFKC、去首尾空白、换行转空格、合并连续空白、统一小写。
原始标题、描述和建议仍完整保存在 Observation，不用规范文本替代原文。

以下内容必须从 Finding 特征中剔除：

* Severity、Confidence、Installed / Fixed Version；
* URL 链接、生成时间、Run / PR / commit 编号；
* 自动编号，例如 `CC-001`；
* `requires login` 等公共 placeholder；
* Recommendation、Solution 和纯展示说明。

### 3.2 Rule

优先采用跨工具标准标识：

1. Dependency：CVE → GHSA →其他 canonical advisory；
2. SAST / DAST / AI Review：有效 CWE；
3. Secret：稳定 Secret class；
4. 无标准 ID 时回退扫描器的稳定 Rule ID。

标准化示例：`cwe89 → CWE-89`、`cve-2026-102266 → CVE-2026-102266`。扫描器名称不加到 Rule 前面。

### 3.3 文件位置

文件路径必须：

* 转成 Repository-relative POSIX path；
* 去掉 Runner workspace、`./` 和重复 `/`；
* 拒绝 `..` 越出仓库；
* 保留 Git 路径大小写；
* 不包含行号和列号。

代码 Location 使用 `file_path + logical symbol`。仅移动代码行不改变 Fingerprint；文件或 symbol 改变会产生新
Fingerprint。若同一文件和 symbol 内存在两条相同 Rule、相同 Finding 内容且无法稳定区分，结果为
`identity_ambiguous`，不得靠行号或数组序号强行生成身份。

### 3.4 Endpoint

DAST endpoint 标准化：

1. scheme / host 小写，删除默认端口；
2. 解码 RFC unreserved 字符，合并重复 `/`；
3. 根路径保留 `/`，其他路径删除末尾 `/`；
4. 纯数字、UUID、长随机 token 替换为 `{id}` / `{uuid}` / `{token}`；
5. 构建产物 hash 归一，例如 `index-DbILvVuC.js → index-{hash}.js`；
6. query 删除值，只保留去重、排序后的参数名；
7. HTTP method 和漏洞 parameter 追加到 Location。

因此：

```text
https://app.example/datafabric
https://app.example/datafabric/
→ 同一 Location

https://app.example/users/123?token=a&page=1
https://app.example/users/456?page=9&token=b
→ https://app.example/users/{id}?page=&token=
```

## 4. 各类型三元组

### 4.1 SAST

```text
Rule     = canonical CWE，缺失时 stable rule_id
Finding  = usable semantic digest，缺失时 sha256(normalized snippet)
Location = normalized repo-relative path + logical symbol
```

SARIF `fingerprints / partialFingerprints` 只有在确为稳定内容摘要时可用。行相关 fingerprint 和 Semgrep OSS 的
`requires login` 必须忽略。没有稳定摘要也没有 snippet 时，身份不完整，Run DQ 异常。

### 4.2 Secret

```text
Rule     = canonical secret class / stable rule_id
Finding  = HMAC-SHA256(secret value, SSCC_SECRET_FINGERPRINT_KEY)
Location = normalized repo-relative path + logical symbol（如有）
```

Secret 明文不得进入数据库、日志、canonical material 或审计。相同 Secret 出现在不同文件时是不同 Fingerprint；
同一文件中同一 Secret 只移动行号时保持相同。

### 4.3 Dependency

```text
Rule     = canonical CVE / GHSA / advisory ID
Finding  = canonical ecosystem + package name
Location = normalized manifest / lockfile path
```

Installed Version、Fixed Version、Severity 和链接不参与。相同 CVE / package 在两个 manifest 中出现时是两个
Fingerprint；同一 manifest 中版本升级前后的 Observation 仍是同一 Finding，直到扫描不再报告。

### 4.4 DAST

```text
Rule     = canonical CWE，缺失时 stable alert rule ID
Finding  = normalized alert / vulnerability title signature
Location = normalized endpoint + HTTP method + parameter
```

参考 `datafabric2-uat-dast-report-1.html` 中 `Cross-Origin-Resource-Policy Header Missing or Invalid`：

| 原始实例 | 规范化结果 |
|---|---|
| `/datafabric` | `/datafabric + GET + Cross-Origin-Resource-Policy` |
| `/datafabric/` | 与上一条相同 |
| `/datafabric/assets/index-DbILvVuC.js` | `/datafabric/assets/index-{hash}.js + GET + Cross-Origin-Resource-Policy` |

因此原始 `Instances = 3` 会生成 3 条 Observation、2 个规范化 Fingerprint / Finding。报告页面按 alert 汇总为 1，
但 SSCC 的位置级 Finding 数是 2；三个概念不得混用。

### 4.5 AI Review

```text
Rule     = canonical CWE，缺失时 canonical category
Finding  = stable content ID，缺失时 sha256(normalized root cause / title)
Location = normalized repo-relative path + component / symbol
```

扫描批次内的流水号不稳定，不能使用。仅靠标题 fallback 的结果标记 `fallback_review`，在 UAT 中监测漂移。

### 4.6 手工录入与 PDF / Word 抽取（ADR 0032 D8 · ADR 0034 D10 / D11）

适用于手动上传中「手工录入」与「PDF / Word 报告」（`.docx`）两种方式确认入库的记录；以文件方式上传的 SARIF / JSON 仍按 §4.1–§4.5 生成三元组。
三种方式的 Asset Scope 都按 §2 的手动上传行，由每条记录的位置决定。

```text
Rule     = 按顺序取第一个存在的：canonical CVE → canonical CWE → 厂商问题编号 → 规范化标题
Finding  = 规范化标题；Rule 已取规范化标题时为固定值 "manual"
Location = endpoint 类：normalized endpoint + HTTP method + parameter（§3.4）
           代码类：normalized repo-relative path + logical symbol（§3.3）
```

* 文本规范化按 §3.1；CVE / CWE 写法按 §3.2 标准化。
* 行号只作证据保存，不进入 Location，与 §3.3 一致。
* 只有 asset scope（§2）与三元组完全一致时，才与 GitHub 扫描发现的问题归入同一 Finding；近似结果只按 §5 第 5 条生成 `duplicate_suggestion`，不做模糊合并。
* PDF / Word 报告中的厂商流水号若每次报告重新编号，不能作为厂商问题编号使用（同 §4.5 的批次流水号规则）。
* §5 身份审查同样适用；`strong` / `fallback_review` 在手动来源上的具体判定见 Spec 0016。
* 状态仍按 §6。手动检测序列键为 `manual|{application}|{test_type}`（工具或厂商不参与，没有复测类型）；同一序列**下一次确认入库**的上传中没有再出现的问题获得有效 absent 快照。
  手动序列与 GitHub 序列各自绑定，一方的 absent 不能关闭另一方仍在报告的问题。

## 5. 身份审查

生成 Fingerprint 前必须保存三项规范值与 normalization trace，并执行：

| 结果 | 判定 | Run 处理 |
|---|---|---|
| `strong` | 标准 Rule、稳定 Finding 特征、稳定 Location 全部存在 | 正式导入 |
| `fallback_review` | 使用批准的 snippet / semantic-title fallback，且无冲突 | `passed_with_warnings`，正式导入并监测 |
| `identity_ambiguous` | 缺字段、placeholder、不稳定值或两个非等价位置无法区分 | 隔离整个 Run，不创建或关闭 Finding |

附加规则：

1. 相同 asset scope + canonical triple 必须得到相同 Fingerprint；Source 变化不得改变结果。
2. Location 变化必须改变 Fingerprint，除非属于明确的标准化等价形式。
3. 同一 Run 重复出现完全相同的 material：每条原始记录仍是一条 Observation，但只链接一个 Finding。
4. SHA-256 相同而 material 不同：按完整性事故隔离，不作为正常 hash 碰撞处理。
5. 近似 Rule / Finding / Location：只生成 `duplicate_suggestion`，不得自动 Merge。
6. 任一正式记录身份失败会使 Run 失去完整集合资格，因此不能用其“未出现”判断 Done。

## 6. Pipeline、时间与状态不进入 Fingerprint

不同 Pipeline 对相同三元组的重复发现只追加 Observation。状态由独立的 Scan Series Binding 聚合：

* 任一 active、曾发现该 Fingerprint 的 Series 最新有效快照仍 present → To do；
* 所有 active bindings 都有晚于各自最后出现的完整 absent 快照 → Done；
* Series Missing / Stale / DQ 异常 → 保持原状态并显示 blocker；
* Series 只有 Registry 明确 retired / replaced 后才退出；
* 乱序 Run 按完成时间重建投影，必要时追加 `projection_corrected`。

完整状态图见 [Spec 0009 §5](specs/0009-source-independent-fingerprint-and-series-state.md#5-状态投影)。

## 7. 直接替换当前 v1

本次在首个真实生产导入前直接替换旧 v1，不生成旧新 mapping：停止写入、备份、重新导入原始 Artifact、按事件时间
重建 Finding / Binding / Response cycle、完成数量与审计对账后整体启用。旧算法与新算法不得在同一数据库共存。

## 8. 必须保持的测试

* Source / Pipeline / Run / time 变化不改变 Fingerprint；
* Rule、Finding 内容或非等价 Location 变化会改变 Fingerprint；
* 同一三元组在不同 asset scope 不会合并；
* Semgrep `requires login` 不可作为 Finding 特征；
* Secret 明文不出现在任何 identity material；
* Dependency 只改变 Installed / Fixed Version 时 Fingerprint 不变；
* DAST trailing slash、动态 ID、query value、构建 hash 的 golden normalization；
* SAST 只移动行号不变，文件 / symbol 改变则变化；
* 身份缺失或歧义隔离整个 Run；
* 跨 Pipeline 完全相同三元组只创建一个 Finding；
* 多 Series 未全部 absent 前不得 Done；
* 乱序导入、重放和并发不会制造重复 Finding、状态事件或 Response cycle。
* 手工录入 / PDF / Word 抽取：Rule 按 CVE → CWE → 厂商问题编号 → 规范化标题取值；Rule 取标题时 Finding 为 `manual`；行号变化不改变 Fingerprint；
* 手动记录与 GitHub 记录 asset scope 与三元组完全一致时合并为一个 Finding，任一不同则不合并；
* 手动记录的 asset scope 按位置：仓库相对路径 → 登记仓库（无法唯一确定时不与 GitHub Finding 合并）；URL 按域名匹配登记环境，匹配不上为「应用 + 域名」，不与 Environment 范围的 Finding 合并；无位置 → 应用；
* 同一手动序列（应用 + 测试类型）下一次确认入库未再报告的问题获得 absent；只改工具或厂商不产生新序列。
