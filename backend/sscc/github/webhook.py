"""GitHub webhook receiver: verify, record, enqueue - nothing else on the request path (plan 5.2)."""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
from typing import Any

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from sscc.config import Settings, get_settings
from sscc.db import get_session
from sscc.ingestion import queue
from sscc.models import Application, Repository, WebhookDelivery, Workflow

log = logging.getLogger("sscc.webhook")
router = APIRouter()


def verify_signature(secret: str, body: bytes, signature_header: str | None) -> bool:
    if not secret or not signature_header or not signature_header.startswith("sha256="):
        return False
    expected = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature_header)


@router.post("/api/webhooks/github", status_code=status.HTTP_202_ACCEPTED)
async def github_webhook(
    request: Request,
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
    x_github_event: str = Header(...),
    x_github_delivery: str = Header(..., max_length=64),
    x_hub_signature_256: str | None = Header(default=None),
) -> dict[str, str]:
    body = await request.body()
    if not verify_signature(settings.github_webhook_secret.get_secret_value(), body, x_hub_signature_256):
        log.warning("webhook signature verification failed delivery=%s", x_github_delivery)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "invalid signature")

    try:
        payload = json.loads(body)
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "invalid JSON payload") from exc
    if not isinstance(payload, dict):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "invalid payload")
    outcome = "ignored"
    job_kwargs: dict[str, Any] | None = None
    if x_github_event == "workflow_run" and payload.get("action") == "completed":
        run = payload.get("workflow_run") or {}
        repo = session.scalars(
            select(Repository)
            .join(Application, Application.id == Repository.application_id)
            .where(
                Repository.installation_id == (payload.get("installation") or {}).get("id"),
                Repository.github_repo_id == (payload.get("repository") or {}).get("id"),
                Repository.active.is_(True),
                Application.removed_at.is_(None),  # removed Applications are no longer collected (Spec 0016)
            )
        ).first()
        workflow = None
        if repo is not None:
            workflow = session.scalars(
                select(Workflow).where(
                    Workflow.repository_id == repo.id,
                    Workflow.github_workflow_id == run.get("workflow_id"),
                    Workflow.active.is_(True),
                )
            ).first()
        if repo is not None and workflow is not None:
            outcome = "enqueued"
            job_kwargs = {
                "payload": {
                    "repository_id": repo.id,
                    "github_run_id": run["id"],
                    "delivery_id": x_github_delivery,
                },
                "dedupe_key": f"ingest:{repo.id}:{run['id']}:{run.get('run_attempt', 1)}",
            }

    session.add(
        WebhookDelivery(
            delivery_id=x_github_delivery,
            event=x_github_event,
            action=payload.get("action"),
            payload_sha256=hashlib.sha256(body).hexdigest(),
            outcome=outcome,
        )
    )
    try:
        session.flush()
    except IntegrityError:
        session.rollback()
        return {"status": "duplicate"}  # replayed delivery ID: already handled
    if job_kwargs:
        queue.enqueue(session, queue.INGEST_RUN, **job_kwargs)
    session.commit()
    return {"status": outcome}
