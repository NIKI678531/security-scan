"""Application Registry document validation."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from sqlalchemy.orm import Session

from sscc.registry import load_registry_file

TEMPLATE = Path(__file__).parents[1] / "registry" / "datafabric2.json"


def test_unfilled_template_is_refused(session: Session) -> None:
    with pytest.raises(ValueError) as err:
        load_registry_file(session, TEMPLATE)
    message = str(err.value)
    assert "installation_id must be the real numeric GitHub ID" in message
    assert "placeholder" in message


def test_template_is_valid_json_with_three_required_workflows() -> None:
    doc = json.loads(TEMPLATE.read_text(encoding="utf-8"))
    workflows = doc["applications"][0]["repositories"][0]["workflows"]
    assert {w["name"] for w in workflows} == {
        "CI Security Build Pipeline",
        "CD Security Scan Release Pipeline",
        "Daily UAT Security Scan and pentest pipeline",
    }
    assert all(w["required"] for w in workflows)
    assert sorted(w["pipeline"] for w in workflows) == ["cd", "ci", "uat"]
    assert doc["applications"][0]["onboarding_status"] == "not_onboarded"
