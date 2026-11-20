"""Shared request dependencies: language, business calendar and the HKT 'today'."""

from __future__ import annotations

from datetime import date

from fastapi import Depends, Header
from sqlalchemy.orm import Session

from sscc.db import get_session
from sscc.findings.sla import BusinessCalendar, hk_today
from sscc.knowledge.kb import lang_of


def language(accept_language: str | None = Header(default=None)) -> str:
    """Narrative text follows ``Accept-Language`` (zh-CN default, ADR 0024)."""
    return lang_of(accept_language)


def calendar(session: Session = Depends(get_session)) -> BusinessCalendar:
    return BusinessCalendar.load(session)


def today() -> date:
    return hk_today()
