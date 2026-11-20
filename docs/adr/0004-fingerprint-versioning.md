# ADR 0004 — Versioned fingerprints

* Status: Superseded for the pre-production v1 cut-over by [ADR 0021](0021-source-independent-occurrence-fingerprint-and-series-state.md)
* Related: plan §7.2, §7.3; code `backend/sscc/ingestion/fingerprint.py`

## Context

De-duplication across runs must survive code movement (line numbers change), must never embed plaintext
secrets, and the algorithm will need tuning during UAT (plan Phase 9) without breaking history.

## Decision

`fingerprint = sha256(json([version, *components]))`, current `version = "v1"`. Components per type:

| Type | Components (v1) |
|---|---|
| SAST | type, GitHub repo ID, rule ID (or CWE), normalised file path, symbol, scanner semantic signature (e.g. Semgrep `partialFingerprints`) |
| Secret | type, repo ID, rule (secret type), normalised file path, **HMAC-SHA256(secret, `SSCC_SECRET_FINGERPRINT_KEY`)** |
| Dependency | type, repo ID, ecosystem, package, advisory/CVE, manifest path |
| DAST | type, Application ID, environment, normalised endpoint (IDs templated), method, parameter, CWE/rule |
| AI Review | type, repo ID, CWE/category, affected component, file path, semantic signature (Codex Security fingerprint when present, else normalised title) |

Rules:

1. Line numbers never participate.
2. Plaintext secrets never reach the database, logs or fingerprints; only the masked value and the keyed HMAC.
3. `fingerprint_version` is stored on every Finding and Observation. A new algorithm ships as `v2`; existing
   Findings keep their IDs and `v1` fingerprints. A migration job computes `v2` for open Findings and records
   explicit `v1 → v2` mappings (`finding_links`), reviewed by Security/IT before the cut-over — never an
   in-place rewrite.
4. Suspected duplicates (same rule + file, different signature) are *suggestions* (`duplicate_suggestion`
   link); only Security/IT merges (plan §7.3).
5. Rotating `SSCC_SECRET_FINGERPRINT_KEY` is a fingerprint-version change and follows rule 3.

## Consequences

* Unique constraint `(fingerprint_version, fingerprint)` on `findings` makes ingestion idempotent.
* AI Review findings are the least stable; Phase 9 UAT explicitly measures duplicate/merge/split ratios
  (plan §17.1) before production.

> 2026-11-13：ADR 0021 决定在首个真实生产导入前，以 `Rule + Finding + Location` 直接替换当前合成数据使用的
> v1，不保留本 ADR 的旧 v1 components 或 v1→v2 mapping。本 ADR 仍解释旧实现，不再是当前目标规则。
