"""Per-workflow artifact contract (plan 5.5, docs/input-contract.md).

``Workflow.expected_artifacts`` holds a list of rules. Each rule is either a plain glob (always required)
or an object:

    {"pattern": "dynamic-security-report", "required_when_jobs": ["UAT Dynamic Security Baseline*"]}
        required only when a matching job actually ran (success/failure) - gated jobs that were skipped
        do not make the artifact missing;
    {"pattern": "ci-static-security-reports", "role": "copy", "source": "CI Security Build Pipeline"}
        a re-upload of another registered workflow's results: stored as evidence, never parsed, so the
        same scan is not counted twice.

Artifacts that match no rule are still parsed (data is never dropped silently) but flagged so the
contract can be updated.
"""

from __future__ import annotations

import fnmatch
from dataclasses import dataclass, field
from typing import Any

RAN = {"success", "failure"}


@dataclass(frozen=True)
class ArtifactRule:
    pattern: str
    role: str = "required"  # required | conditional | copy
    jobs: tuple[str, ...] = ()
    source: str | None = None

    def matches(self, artifact_name: str) -> bool:
        return fnmatch.fnmatchcase(artifact_name, self.pattern)


def parse_rules(raw: list[Any] | None) -> list[ArtifactRule]:
    rules: list[ArtifactRule] = []
    for item in raw or []:
        if isinstance(item, str):
            rules.append(ArtifactRule(item))
        elif isinstance(item, dict) and item.get("pattern"):
            if item.get("role") == "copy":
                rules.append(ArtifactRule(item["pattern"], "copy", source=item.get("source")))
            elif item.get("required_when_jobs"):
                rules.append(ArtifactRule(item["pattern"], "conditional", tuple(item["required_when_jobs"])))
            else:
                rules.append(ArtifactRule(item["pattern"]))
        else:
            raise ValueError(f"invalid artifact rule: {item!r}")
    return rules


@dataclass
class ContractResult:
    errors: list[dict[str, Any]] = field(default_factory=list)
    warnings: list[dict[str, Any]] = field(default_factory=list)
    copies: dict[str, str] = field(default_factory=dict)  # artifact name -> source description
    required_count: int = 0  # rules that apply to this run
    rules_defined: bool = False
    undetermined: bool = False  # a conditional rule could not be evaluated (job outcomes unknown)

    @property
    def nothing_expected(self) -> bool:
        """True only when a contract exists, every rule could be evaluated and none applies."""
        return self.rules_defined and not self.undetermined and self.required_count == 0


def _job_ran(patterns: tuple[str, ...], jobs: list[dict[str, Any]]) -> str | None:
    for job in jobs:
        name = str(job.get("name") or "")
        if job.get("conclusion") in RAN and any(fnmatch.fnmatchcase(name, p) for p in patterns):
            return name
    return None


def evaluate(
    rules: list[ArtifactRule], artifact_names: list[str], jobs: list[dict[str, Any]] | None
) -> ContractResult:
    result = ContractResult(rules_defined=bool(rules))
    for rule in rules:
        present = [n for n in artifact_names if rule.matches(n)]
        if rule.role == "copy":
            for name in present:
                result.copies[name] = rule.source or "another registered workflow"
            continue
        if rule.role == "conditional":
            if jobs is None:
                result.undetermined = True
                result.warnings.append(
                    _msg(
                        "contract.jobs_unknown",
                        "warning",
                        f"job outcomes unknown; conditional artifact {rule.pattern!r} not enforced",
                    )
                )
                continue
            job = _job_ran(rule.jobs, jobs)
            if job is None:
                continue  # producing job skipped by a workflow condition: artifact not expected
            result.required_count += 1
            if not present:
                result.errors.append(
                    _msg(
                        "artifact.missing",
                        "error",
                        f"job {job!r} ran but artifact matching {rule.pattern!r} was not uploaded",
                    )
                )
            continue
        result.required_count += 1
        if not present:
            result.errors.append(
                _msg("artifact.missing", "error", f"expected artifact matching {rule.pattern!r} not found")
            )
    for name in artifact_names:
        if not any(rule.matches(name) for rule in rules) and rules:
            result.warnings.append(
                _msg(
                    "artifact.unregistered",
                    "warning",
                    f"artifact {name!r} is not in the workflow's input contract; parsed anyway",
                )
            )
    return result


def _msg(code: str, level: str, message: str) -> dict[str, Any]:
    return {"code": code, "level": level, "message": message, "file": None}
