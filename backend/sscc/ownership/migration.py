"""One-off, idempotent ownership migration (ADR 0014, spec 0002).

Runs through the ORM and the audited services - never raw SQL writes (iron rule 5):

1. Application Owners: merge the legacy Business / Technical Owner contacts and match each to a Person by
   e-mail (case-insensitive), then by unique display name. Applications that cannot be fully mapped are
   flagged ``owner_migration_required`` for a Security Admin to resolve on the Applications page.
2. Findings in the retired ``assigned`` status move to ``in_remediation`` (StatusHistory + audit).
3. Every open Assignment gets ``ended_at``; the table is kept read-only as history.
4. ``assignee`` / ``app_owner`` role grants are revoked (``revoked_at``), not deleted.
5. Saved views drop the ``assignee`` filter and map ``status=assigned`` to ``in_remediation``.

Dry-run (the default) performs everything in one transaction and rolls it back, so the report is exactly
what ``--apply`` would do.
"""

from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import parse_qsl, urlencode

from sqlalchemy import inspect, select, text
from sqlalchemy.orm import Session, load_only

from sscc.audit import service as audit
from sscc.domain import LEGACY_ASSIGNED, RETIRED_GRANT_ROLES, FindingStatus
from sscc.findings.lifecycle import change_status
from sscc.identity.principal import Principal
from sscc.models import Application, Assignment, Finding, Person, SavedView, UserRole
from sscc.ownership.service import set_owners
from sscc.timeutil import utcnow

OPERATOR = Principal(oid="cli", name="Ownership migration (CLI)")
RETIRE_REASON = "Assignment retired: Application Owners are accountable (ADR 0014)"
LEGACY_OWNER_COLUMNS = ("business_owner", "business_owner_email", "technical_owner", "technical_owner_email")


class MigrationNotReady(RuntimeError):
    pass


@dataclass
class MigrationReport:
    applied: bool
    owners_mapped: list[dict[str, Any]] = field(default_factory=list)
    owners_unresolved: list[dict[str, Any]] = field(default_factory=list)
    owners_already_set: list[str] = field(default_factory=list)
    findings_migrated: list[int] = field(default_factory=list)
    assignments_ended: int = 0
    roles_revoked: int = 0
    saved_views_updated: list[int] = field(default_factory=list)
    blocking: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "mode": "apply" if self.applied else "dry_run",
            "owners": {
                "mapped": self.owners_mapped,
                "unresolved": self.owners_unresolved,
                "already_set": self.owners_already_set,
            },
            "findings_migrated": len(self.findings_migrated),
            "finding_ids": self.findings_migrated,
            "assignments_ended": self.assignments_ended,
            "roles_revoked": self.roles_revoked,
            "saved_views_updated": len(self.saved_views_updated),
            "blocking": self.blocking,
        }


def _norm_name(value: str) -> str:
    return re.sub(r"\s+", " ", value).strip().casefold()


def _legacy_contacts(session: Session) -> dict[str, dict[str, str | None]]:
    """Legacy owner columns, read directly because the ORM no longer maps them (dropped by migration 0004)."""
    columns = {c["name"] for c in inspect(session.connection()).get_columns("applications")}
    if not set(LEGACY_OWNER_COLUMNS) <= columns:
        return {}
    rows = session.execute(
        text(f"SELECT id, {', '.join(LEGACY_OWNER_COLUMNS)} FROM applications")  # noqa: S608 - constant columns
    ).mappings()
    return {row["id"]: {c: row[c] for c in LEGACY_OWNER_COLUMNS} for row in rows}


def _is_blocking(app: Application) -> bool:
    return (
        app.owner_migration_required
        and app.status != "retired"
        and (app.status == "active" or app.tracking_mode == "official")
    )


class _Directory:
    def __init__(self, session: Session):
        self.by_email: dict[str, list[Person]] = defaultdict(list)
        self.by_name: dict[str, list[Person]] = defaultdict(list)
        for person in session.scalars(select(Person)):
            if person.email:
                self.by_email[person.email.strip().lower()].append(person)
            self.by_name[_norm_name(person.display_name)].append(person)

    def match(self, name: str | None, email: str | None) -> tuple[Person | None, str]:
        if email and len(hits := self.by_email.get(email.strip().lower(), [])) == 1:
            return hits[0], "email"
        if name and len(hits := self.by_name.get(_norm_name(name), [])) == 1:
            return hits[0], "name"
        if name and len(self.by_name.get(_norm_name(name), [])) > 1:
            return None, "ambiguous name"
        return None, "no matching person"


def _migrate_owners(session: Session, report: MigrationReport) -> None:
    legacy = _legacy_contacts(session)
    directory = _Directory(session)
    for app in session.scalars(select(Application).order_by(Application.id)):
        if app.owners:
            report.owners_already_set.append(app.id)
            continue
        contacts = legacy.get(app.id, {})
        candidates = [
            (role, contacts.get(f"{role}_owner"), contacts.get(f"{role}_owner_email"))
            for role in ("business", "technical")
        ]
        candidates = [(r, n, e) for r, n, e in candidates if (n or "").strip() or (e or "").strip()]
        matched: dict[str, tuple[Person, str]] = {}
        problems: list[dict[str, Any]] = []
        for role, name, email in candidates:
            person, how = directory.match(name, email)
            if person is None:
                problems.append({"role": role, "name": name, "email": email, "reason": how})
            else:
                matched.setdefault(person.entra_oid, (person, how))
        if matched:
            set_owners(
                session,
                OPERATOR,
                app,
                list(matched),
                source="migration",
                details={"matched_by": {oid: how for oid, (_, how) in matched.items()}},
            )
            report.owners_mapped.append(
                {
                    "application_id": app.id,
                    "owners": [
                        {"oid": p.entra_oid, "name": p.display_name, "matched_by": how}
                        for p, how in matched.values()
                    ],
                }
            )
        if problems or not candidates:
            app.owner_migration_required = True
            reason = "no legacy owner contact" if not candidates else "legacy owner not matched to a person"
            entry = {
                "application_id": app.id,
                "status": app.status,
                "tracking_mode": app.tracking_mode,
                "reason": reason,
                "unmatched": problems,
                "legacy": contacts,
            }
            report.owners_unresolved.append(entry)
            audit.record(
                session,
                OPERATOR,
                "application.owner_migration_required",
                "application",
                app.id,
                application_id=app.id,
                details=entry,
            )
    session.flush()


def _retire_assignments(session: Session, report: MigrationReport) -> None:
    now = utcnow()
    open_rows: dict[int, list[Assignment]] = defaultdict(list)
    for row in session.scalars(
        select(Assignment).where(Assignment.ended_at.is_(None)).order_by(Assignment.id)
    ):
        open_rows[row.finding_id].append(row)
    assigned_ids = list(
        session.scalars(select(Finding.id).where(Finding.status == LEGACY_ASSIGNED).order_by(Finding.id))
    )
    target_ids = sorted(set(open_rows) | set(assigned_ids))
    # This CLI intentionally runs while the database is still at Alembic 0003. Load only columns that
    # exist in that legacy schema so future nullable Finding fields do not make the bridge unusable.
    findings = {
        finding.id: finding
        for finding in session.scalars(
            select(Finding)
            .options(load_only(Finding.id, Finding.status, Finding.application_id))
            .where(Finding.id.in_(target_ids))
        )
    }
    for finding_id in assigned_ids:
        finding = findings[finding_id]
        change_status(session, finding, FindingStatus.IN_REMEDIATION, OPERATOR, RETIRE_REASON)
        report.findings_migrated.append(finding.id)
    migrated = set(assigned_ids)
    for finding_id in target_ids:
        finding = findings[finding_id]
        rows = open_rows.get(finding_id, [])
        for row in rows:
            row.ended_at = now
        report.assignments_ended += len(rows)
        audit.record(
            session,
            OPERATOR,
            "finding.assignment_retired",
            "finding",
            finding.id,
            application_id=finding.application_id,
            details={
                "assignment_ids": [r.id for r in rows],
                "assignees": [r.assignee_name for r in rows],
                "status_migrated": finding_id in migrated,
                "reason": RETIRE_REASON,
            },
        )
    session.flush()


def _revoke_grants(session: Session, report: MigrationReport) -> None:
    now = utcnow()
    for grant in session.scalars(
        select(UserRole).where(UserRole.role.in_(RETIRED_GRANT_ROLES), UserRole.revoked_at.is_(None))
    ):
        grant.revoked_at = now
        report.roles_revoked += 1
        audit.record(
            session,
            OPERATOR,
            "user_role.revoked",
            "user_role",
            grant.id,
            application_id=grant.application_id,
            details={"entra_oid": grant.entra_oid, "role": grant.role, "reason": RETIRE_REASON},
        )
    session.flush()


def migrate_saved_view_query(query: str) -> str:
    """Drop ``assignee``; map ``status=assigned`` to ``in_remediation`` (de-duplicated)."""
    out: list[tuple[str, str]] = []
    for key, value in parse_qsl(query, keep_blank_values=True):
        if key == "assignee":
            continue
        if key == "status":
            statuses = ["in_remediation" if s == LEGACY_ASSIGNED else s for s in value.split(",")]
            value = ",".join(dict.fromkeys(s for s in statuses if s))
        out.append((key, value))
    return urlencode(out, safe=",")


def _migrate_saved_views(session: Session, report: MigrationReport) -> None:
    for view in session.scalars(select(SavedView).order_by(SavedView.id)):
        migrated = migrate_saved_view_query(view.query)
        if migrated != view.query:
            view.query = migrated
            report.saved_views_updated.append(view.id)
    if report.saved_views_updated:
        audit.record(
            session,
            OPERATOR,
            "saved_view.migrated",
            "saved_view",
            None,
            details={"view_ids": report.saved_views_updated, "reason": RETIRE_REASON},
        )
    session.flush()


def migrate_ownership(session: Session, *, apply: bool) -> MigrationReport:
    if not inspect(session.connection()).has_table("application_owners"):
        raise MigrationNotReady("application_owners is missing: run `alembic upgrade 0003` first")
    report = MigrationReport(applied=apply)
    _migrate_owners(session, report)
    _retire_assignments(session, report)
    _revoke_grants(session, report)
    _migrate_saved_views(session, report)
    report.blocking = [
        a.id for a in session.scalars(select(Application).order_by(Application.id)) if _is_blocking(a)
    ]
    if apply:
        session.commit()
    else:
        session.rollback()
    return report
