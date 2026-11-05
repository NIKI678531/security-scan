"""Application Owners (ADR 0014, spec 0002 acceptance 1-3): the Owners API, authorization derived from
owners, retired grants, the people directory, Registry owners and notification recipients."""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from sscc import samples
from sscc.identity.dev import DEV_PERSONAS
from sscc.models import Application, AuditEvent, Finding, UserRole
from sscc.notifications import service as notify
from sscc.registry import load_registry
from sscc.seed import DEMO_REGISTRY
from tests.conftest import Importer, as_user, persona, utc

OWNER = DEV_PERSONAS["df2-owner"].oid
CO_OWNER = DEV_PERSONAS["df2-coowner"].oid
KEN = DEV_PERSONAS["df2-dev"].oid
SAM = DEV_PERSONAS["pay-owner"].oid


def _app(client: TestClient, app_id: str = "datafabric2", user: str = "sec-admin") -> dict[str, Any]:
    return next(a for a in client.get("/api/applications", headers=as_user(user)).json() if a["id"] == app_id)


def _put(
    client: TestClient, oids: list[str], row_version: int, user: str = "sec-admin", app: str = "datafabric2"
):  # type: ignore[no-untyped-def]
    return client.put(
        f"/api/applications/{app}/owners",
        json={"row_version": row_version, "owner_oids": oids},
        headers=as_user(user),
    )


def test_portfolio_lists_owners_in_order(client: TestClient) -> None:
    app = _app(client)
    assert [o["name"] for o in app["owners"]] == ["Daniel Chan", "Priya Nair"]
    assert app["owner_migration_required"] is False


@pytest.mark.parametrize(
    ("oids", "message"),
    [
        ([], "1 or 2 owners"),
        ([OWNER, CO_OWNER, KEN], "1 or 2 owners"),
        ([OWNER, OWNER], "twice"),
        (["no-such-person"], "Unknown person"),
    ],
)
def test_owner_list_validation(client: TestClient, oids: list[str], message: str) -> None:
    resp = _put(client, oids, _app(client)["row_version"])
    assert resp.status_code == 422
    assert message in resp.json()["detail"]


def test_only_security_admin_changes_owners(client: TestClient) -> None:
    version = _app(client)["row_version"]
    assert _put(client, [OWNER], version, user="df2-owner").status_code == 403
    assert _put(client, [OWNER], version, user="auditor").status_code == 403
    # Out of scope: payments-portal's owner cannot even see datafabric2.
    assert _put(client, [OWNER], version, user="pay-owner").status_code == 404
    assert _put(client, [OWNER], 1, app="no-such-app").status_code == 404


def test_owner_update_is_versioned_and_audited(client: TestClient, session: Session) -> None:
    before = _app(client)
    resp = _put(client, [CO_OWNER, KEN], before["row_version"])
    assert resp.status_code == 200
    body = resp.json()
    assert [o["oid"] for o in body["owners"]] == [CO_OWNER, KEN]
    assert body["row_version"] == before["row_version"] + 1
    # A second editor working from the old version gets 409, not a silent overwrite.
    assert _put(client, [OWNER], before["row_version"]).status_code == 409
    event = session.scalars(
        select(AuditEvent)
        .where(AuditEvent.action == "application.owners_changed")
        .order_by(AuditEvent.id.desc())
    ).first()
    assert event is not None
    assert event.details["before"] == [OWNER, CO_OWNER]
    assert event.details["after"] == [CO_OWNER, KEN]
    assert event.details["source"] == "api"


def test_adding_and_removing_an_owner_changes_access_immediately(
    client: TestClient, importer: Importer
) -> None:
    importer.ci(utc(2026, 10, 5), [samples.SEMGREP_RESULTS[0]])
    finding = importer.session.scalars(select(Finding).where(Finding.finding_type == "sast")).one()
    assert client.get(f"/api/findings/{finding.id}", headers=as_user("df2-dev")).status_code == 404

    version = _app(client)["row_version"]
    assert _put(client, [OWNER, KEN], version).status_code == 200
    detail = client.get(f"/api/findings/{finding.id}", headers=as_user("df2-dev"))
    assert detail.status_code == 200
    assert detail.json()["permissions"]["submit_evidence"] is True
    me = client.get("/api/me", headers=as_user("df2-dev")).json()
    assert me["app_roles"] == {"datafabric2": ["app_owner"]}

    assert _put(client, [OWNER], _app(client)["row_version"]).status_code == 200
    assert client.get(f"/api/findings/{finding.id}", headers=as_user("df2-dev")).status_code == 404
    assert client.get(f"/api/findings/{finding.id}", headers=as_user("df2-coowner")).status_code == 404


def test_retired_grants_and_groups_no_longer_authorise(registry: Session) -> None:
    for role in ("assignee", "app_owner"):
        registry.add(UserRole(entra_oid=KEN, role=role, application_id="datafabric2", granted_by="test"))
    registry.commit()
    ken = persona(registry, "df2-dev")  # also in the old dev-grp-df2-engineers member group
    assert ken.app_roles == {}
    registry.add(UserRole(entra_oid=KEN, role="auditor", application_id="datafabric2", granted_by="test"))
    registry.commit()
    assert persona(registry, "df2-dev").app_roles == {"datafabric2": frozenset({"auditor"})}


def test_people_directory_is_admin_only(client: TestClient) -> None:
    people = client.get("/api/people?q=priya", headers=as_user("sec-admin"))
    assert people.status_code == 200
    assert [p["name"] for p in people.json()] == ["Priya Nair"]
    assert client.get("/api/people", headers=as_user("df2-owner")).status_code == 403
    assert client.get("/api/people", headers=as_user("auditor")).status_code == 403


def test_registry_owners_and_retired_keys(registry: Session) -> None:
    app = registry.get_one(Application, "payments-portal")
    assert [o.person_oid for o in app.owners] == [SAM]
    legacy = {"applications": [{**DEMO_REGISTRY["applications"][1], "technical_owner": "Sam Lee"}]}
    with pytest.raises(ValueError, match="technical_owner is retired"):
        load_registry(registry, legacy)
    registry.rollback()
    no_owners = {
        "applications": [{k: v for k, v in DEMO_REGISTRY["applications"][1].items() if k != "owners"}]
    }
    no_owners["applications"][0]["id"] = "orphan-app"
    no_owners["applications"][0]["repositories"] = []
    load_registry(registry, no_owners)
    assert registry.get_one(Application, "orphan-app").owner_migration_required is True


def test_notifications_go_to_owner_emails(registry: Session) -> None:
    app = registry.get_one(Application, "datafabric2")
    recipients = notify.platform_recipients(app)
    assert {r.address for r in recipients if r.channel == "email"} >= {
        "daniel.chan@example.invalid",
        "priya.nair@example.invalid",
    }
    assert "ken.wong@example.invalid" not in {r.address for r in recipients}
