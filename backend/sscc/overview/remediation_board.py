"""Read-only, per-Application remediation board (spec 0003)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from sscc.domain import REMEDIATION_DONE, REMEDIATION_IN_PROGRESS, REMEDIATION_TO_DO
from sscc.findings.query import (
    apply_remediation_sort,
    finding_query,
    lookup_names,
    to_out,
)
from sscc.identity.principal import Principal
from sscc.models import Application
from sscc.overview.portfolio import build_portfolio, risk_order
from sscc.schemas import (
    ApplicationRemediationBoardOut,
    FindingOut,
    Page,
    RemediationLaneOut,
)

LANES: dict[str, tuple[str, ...]] = {
    "to_do": tuple(REMEDIATION_TO_DO),
    "in_progress": tuple(REMEDIATION_IN_PROGRESS),
    "done": tuple(REMEDIATION_DONE),
}
LANE_LIMIT = 20


def _csv(value: str | None) -> set[str]:
    return {v.strip() for v in (value or "").split(",") if v.strip()}


def _lane(
    session: Session,
    principal: Principal,
    app_id: str,
    lane: str,
    params: dict[str, Any],
    now: datetime,
    *,
    offset: int = 0,
    limit: int = LANE_LIMIT,
) -> RemediationLaneOut:
    lane_params = dict(params)
    lane_params["application_id"] = app_id
    requested_statuses = _csv(lane_params.get("status"))
    statuses = set(LANES[lane])
    if requested_statuses:
        statuses &= requested_statuses
        if not statuses:
            return RemediationLaneOut(items=[], total=0)
    lane_params["status"] = ",".join(sorted(statuses))
    lane_params.pop("open_only", None)
    stmt = finding_query(principal, lane_params, now)
    total = session.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = session.scalars(
        apply_remediation_sort(stmt, lane, now).offset(offset).limit(limit)
    ).all()
    apps, envs = lookup_names(session)
    return RemediationLaneOut(
        items=[to_out(f, apps, envs, now) for f in rows],
        total=total,
    )


def remediation_lane_page(
    session: Session,
    principal: Principal,
    app: Application,
    lane: str,
    params: dict[str, Any],
    *,
    page: int,
    page_size: int,
    now: datetime,
) -> Page[FindingOut]:
    """Page one remediation lane with the same filtering semantics as the board."""

    lane_params = dict(params)
    lane_params.pop("owner", None)
    lane_params.pop("application_id", None)
    q = (lane_params.get("q") or "").strip().lower()
    if q and (q in app.name.lower() or q in app.id.lower()):
        lane_params.pop("q", None)
    result = _lane(
        session,
        principal,
        app.id,
        lane,
        lane_params,
        now,
        offset=(page - 1) * page_size,
        limit=page_size,
    )
    return Page(
        items=result.items,
        total=result.total,
        page=page,
        page_size=page_size,
    )


def remediation_board(
    session: Session,
    principal: Principal,
    apps: list[Application],
    params: dict[str, Any],
    *,
    page: int,
    page_size: int,
    now: datetime,
) -> Page[ApplicationRemediationBoardOut]:
    requested = _csv(params.get("application_id"))
    owner = (params.get("owner") or "").strip()
    q = (params.get("q") or "").strip().lower()
    if requested:
        apps = [app for app in apps if app.id in requested]
    portfolio, _ = build_portfolio(session, apps, now)
    candidates = []
    for item in portfolio:
        if owner == "none" and item.owners:
            continue
        if owner and owner != "none" and owner not in {person.oid for person in item.owners}:
            continue
        lane_params = dict(params)
        lane_params.pop("owner", None)
        app_matches_q = q and (q in item.name.lower() or q in item.id.lower())
        if app_matches_q:
            lane_params.pop("q", None)
        lanes = {
            lane: _lane(session, principal, item.id, lane, lane_params, now) for lane in LANES
        }
        matched = sum(value.total for value in lanes.values())
        has_finding_filter = any(
            lane_params.get(key) for key in ("q", "priority", "finding_type", "sla_state")
        )
        if matched == 0 and item.id not in requested and has_finding_filter:
            continue
        candidates.append(
            ApplicationRemediationBoardOut(
                application=item,
                to_do=lanes["to_do"],
                in_progress=lanes["in_progress"],
                done=lanes["done"],
            )
        )
    candidates.sort(key=lambda board: risk_order(board.application))
    start = (page - 1) * page_size
    return Page(
        items=candidates[start : start + page_size],
        total=len(candidates),
        page=page,
        page_size=page_size,
    )

