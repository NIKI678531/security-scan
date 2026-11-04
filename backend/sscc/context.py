"""Per-request context (request ID, client IP) used by audit and logging."""

from __future__ import annotations

from contextvars import ContextVar

request_id_var: ContextVar[str | None] = ContextVar("sscc_request_id", default=None)
client_ip_var: ContextVar[str | None] = ContextVar("sscc_client_ip", default=None)
