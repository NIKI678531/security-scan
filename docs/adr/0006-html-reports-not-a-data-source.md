# ADR 0006 — HTML/Markdown reports are not a data source

* Status: Accepted; superseded in part by [ADR 0032](0032-manual-scan-upload-and-pdf-parsing.md) (2026-11-24): manually uploaded **PDF** reports may
  be parsed into drafts that a person confirms before import; HTML / Markdown are still never parsed, and a PDF is never counted directly
* Related: plan §2 (HTML positioning), §6.2, §23 (HTML summary error)

## Context

The `datafabric2` pipeline produces HTML summaries. One was observed showing **0 findings while the
underlying Semgrep SARIF contained 13 results** — the HTML reporter only counted results that carried an
explicit `level`, while Semgrep put the severity in the rule's `defaultConfiguration.level`.

## Decision

* SSCC parses only machine formats (SARIF, scanner JSON, Codex Security canonical JSON).
* HTML, `report.md`, `threatmodel.md` and other human-readable files are **stored** with the artifact (for
  people) but never parsed, counted or used for KPIs.
* SARIF severity resolution order (first hit wins, `severity_source` recorded on the Observation):
  1. `result.properties["security-severity"]` (CVSS-like score → critical ≥ 9, high ≥ 7, medium ≥ 4, low > 0)
  2. rule `properties["security-severity"]`
  3. tool adapter (e.g. Trivy severity tags, Gitleaks ⇒ high)
  4. `result.level`
  5. rule `defaultConfiguration.level`
  6. otherwise **unresolved** → the run is `failed` (Data Quality Failed) and nothing is shown as zero.
* Per file, the raw record count is computed independently of the parser and must equal the parsed
  Observation count; otherwise `partial_import` and the run is quarantined.
* Regression fixture: the 13-result Semgrep SARIF with severities only in rule defaults
  (`backend/tests/fixtures`), asserting 13 Observations with non-null severities.

## Consequences

* A scanner that changes its output format produces an explicit `unsupported_schema` instead of silently
  looking clean.
* Dashboards may disagree with the pipeline's own HTML summary; SSCC is authoritative and the Scan Run
  detail page shows the per-file raw vs parsed counts as proof.
