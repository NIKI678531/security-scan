"""Platform health for Dashboard Admin (PRD §11). Never forms an Overview Run health or Pipeline module."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from sscc.authorization.policy import Cap, require
from sscc.config import Settings, get_settings
from sscc.db import get_session
from sscc.identity.dependencies import get_principal
from sscc.identity.principal import Principal
from sscc.system import service as system

router = APIRouter(prefix="/api/system", tags=["system"])


@router.get("/health")
def system_health(
    principal: Principal = Depends(get_principal),
    session: Session = Depends(get_session),
    settings: Settings = Depends(get_settings),
) -> dict[str, Any]:
    require(principal, Cap.MANAGE_ACCESS)
    return system.health_summary(session, settings)
