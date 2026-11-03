"""Structured operational events (docs/operations-model.md "Log events relied on by alerts").

Each event is one JSON object per line on stdout, with an ``event`` field, so Azure Monitor log alerts can
parse ``ContainerAppConsoleLogs_CL``. Never put tokens, secrets, finding content or code in an event.
"""

from __future__ import annotations

import json
import logging
import sys
from typing import Any

from sscc.context import request_id_var
from sscc.timeutil import utcnow

_events = logging.getLogger("sscc.events")
if not _events.handlers:
    _handler = logging.StreamHandler(sys.stdout)
    _handler.setFormatter(logging.Formatter("%(message)s"))
    _events.addHandler(_handler)
    _events.setLevel(logging.INFO)
    _events.propagate = False


def emit(event: str, **fields: Any) -> None:
    record = {"ts": utcnow().isoformat(), "event": event, **fields}
    if (rid := request_id_var.get()) is not None:
        record.setdefault("request_id", rid)
    _events.info(json.dumps(record, default=str, separators=(",", ":")))


DQ_EVENTS = {
    "missing_artifact": "ingest.missing_artifact",
    "unsupported_schema": "ingest.unsupported_schema",
    "partial_import": "ingest.partial_import",
    "failed": "ingest.dq_failed",
}
