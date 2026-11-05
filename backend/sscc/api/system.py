"""System health (ADR 0013): the last successful sync and its health, for the Overview header badge.

The System page and its manual admin endpoints (sync, jobs, retry, backup) were removed by ADR 0013; the
Worker keeps reconciling, checking consistency, verifying the audit chain and backing up on its own, and the
same operations remain available as ``python -m sscc.worker`` subcommands.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from sscc.config import Settings, get_settings
from sscc.db import get_session
from sscc.identity.dependencies import get_principal
from sscc.identity.principal import Principal
from sscc.schemas import SyncHealthOut
from sscc.system import service as system

router = APIRouter(prefix="/api", tags=["system"])


@router.get("/system/health", response_model=SyncHealthOut)
def health(
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> SyncHealthOut:
    return SyncHealthOut.model_validate(system.health_summary(session, settings))
