"""Application Registry bootstrap from a JSON document (plan 22 onboarding, steps 1-5).

The loader is idempotent: re-running it updates existing rows and never deletes anything. Owners are declared
as ``owners: [{oid, name, email}]`` (1-2 people, ADR 0014); the people are added to the directory cache.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from sscc.audit import service as audit
from sscc.findings.holidays import HK_GENERAL_HOLIDAYS
from sscc.identity.principal import SYSTEM
from sscc.models import Application, Environment, Holiday, Repository, Workflow
from sscc.ownership.service import OwnerValidationError, set_owners, upsert_person

# Replaced by ``owners`` (ADR 0014); a document still using them is refused rather than silently ignored.
RETIRED_KEYS = (
    "business_owner",
    "business_owner_email",
    "technical_owner",
    "technical_owner_email",
    "owner_group_id",
    "member_group_id",
)


def _apply_owners(session: Session, app: Application, owner_specs: list[dict[str, Any]]) -> None:
    if not owner_specs:
        if not app.owners:
            app.owner_migration_required = True
        return
    oids = [upsert_person(session, o["oid"], o["name"], o.get("email")).entra_oid for o in owner_specs]
    try:
        set_owners(session, SYSTEM, app, oids, source="registry")
    except OwnerValidationError as exc:
        raise ValueError(f"application {app.id}: {exc}") from exc


def _clean(spec: dict[str, Any], *exclude: str) -> dict[str, Any]:
    """Drop nested sections and ``_comment``-style annotation keys."""
    return {k: v for k, v in spec.items() if k not in exclude and not k.startswith("_")}


def ensure_holidays(session: Session) -> int:
    added = 0
    for day, name in HK_GENERAL_HOLIDAYS.items():
        if session.get(Holiday, day) is None:
            session.add(Holiday(day=day, name=name, source="hk_public"))
            added += 1
    return added


def validate_document(document: dict[str, Any]) -> None:
    """Refuse unfilled templates: placeholder IDs (0) and ``<...>`` values must be replaced in Phase 0."""
    problems: list[str] = []

    def walk(node: Any, path: str) -> None:
        if isinstance(node, dict):
            for key, value in node.items():
                if key.startswith("_"):
                    continue
                if key in ("installation_id", "github_repo_id", "github_workflow_id") and (
                    not isinstance(value, int) or value <= 0
                ):
                    problems.append(f"{path}.{key} must be the real numeric GitHub ID")
                if key in RETIRED_KEYS:
                    problems.append(f"{path}.{key} is retired; declare owners [{{oid, name, email}}]")
                walk(value, f"{path}.{key}")
        elif isinstance(node, list):
            for i, item in enumerate(node):
                walk(item, f"{path}[{i}]")
        elif isinstance(node, str) and node.startswith("<") and node.endswith(">"):
            problems.append(f"{path} is still a placeholder: {node}")

    walk(document, "$")
    if problems:
        raise ValueError("registry document is not ready to load:\n  " + "\n  ".join(problems))


def load_registry(session: Session, document: dict[str, Any]) -> list[str]:
    validate_document(document)
    loaded = []
    for spec in document["applications"]:
        app = session.get(Application, spec["id"])
        fields = _clean(spec, "id", "repositories", "environments", "owners")
        if app is None:
            app = Application(id=spec["id"], **fields)
            session.add(app)
            action = "application.registered"
        else:
            for key, value in fields.items():
                setattr(app, key, value)
            action = "application.registry_updated"
        session.flush()
        _apply_owners(session, app, spec.get("owners") or [])
        envs: dict[str, Environment] = {}
        for env_spec in spec.get("environments", []):
            env = session.scalars(
                select(Environment).where(
                    Environment.application_id == app.id, Environment.name == env_spec["name"]
                )
            ).first()
            if env is None:
                env = Environment(application_id=app.id, **_clean(env_spec))
                session.add(env)
            else:
                for key, value in _clean(env_spec).items():
                    setattr(env, key, value)
            session.flush()
            envs[env.name] = env
        for repo_spec in spec.get("repositories", []):
            repo = session.scalars(
                select(Repository).where(
                    Repository.installation_id == repo_spec["installation_id"],
                    Repository.github_repo_id == repo_spec["github_repo_id"],
                )
            ).first()
            repo_fields = _clean(repo_spec, "workflows")
            if repo is None:
                repo = Repository(application_id=app.id, **repo_fields)
                session.add(repo)
            else:
                for key, value in repo_fields.items():
                    setattr(repo, key, value)
                repo.application_id = app.id
            session.flush()
            for wf_spec in repo_spec.get("workflows", []):
                env_name = wf_spec.get("environment")
                wf_fields = _clean(wf_spec, "environment")
                wf = session.scalars(
                    select(Workflow).where(
                        Workflow.repository_id == repo.id,
                        Workflow.github_workflow_id == wf_spec["github_workflow_id"],
                    )
                ).first()
                if wf is None:
                    wf = Workflow(repository_id=repo.id, **wf_fields)
                    session.add(wf)
                else:
                    for key, value in wf_fields.items():
                        setattr(wf, key, value)
                wf.environment_id = envs[env_name].id if env_name else None
        audit.record(
            session,
            SYSTEM,
            action,
            "application",
            app.id,
            application_id=app.id,
            details={"source": "registry document"},
        )
        loaded.append(app.id)
    ensure_holidays(session)
    session.commit()
    return loaded


def load_registry_file(session: Session, path: Path) -> list[str]:
    return load_registry(session, json.loads(path.read_text(encoding="utf-8")))
