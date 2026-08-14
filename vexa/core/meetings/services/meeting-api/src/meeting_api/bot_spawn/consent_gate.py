"""The per-meeting consent gate — a deployment-optional check against the custom-backend
``projects`` service's ``GET /consent/{native_meeting_id}/gate``, called from ``request_bot``
BEFORE any DB write (the same placement as the transcription-config gate in service.py step 1b).

``CONSENT_SERVICE_URL`` unset → the gate is OFF: ``check_consent_gate`` returns immediately and a
vanilla Vexa deployment without this custom-backend installed sees no behavior change. Configured →
FAIL-CLOSED: anything other than a clean 200 (a 403, a timeout, a connection error, an unexpected
status) raises ``ConsentDenied`` — an enforcement gate that fails open on its own outage would not
be enforcing anything.
"""
from __future__ import annotations

import os

import httpx

from ..obs import log_event
from .ports import ConsentDenied

_GATE_TIMEOUT_S = 5.0


async def check_consent_gate(native_meeting_id: str, *, user_id: int) -> None:
    """Raise ``ConsentDenied`` unless the gate explicitly allows this meeting. No-op when
    ``CONSENT_SERVICE_URL`` is not configured (feature off for this deployment)."""
    base = (os.getenv("CONSENT_SERVICE_URL") or "").rstrip("/")
    if not base:
        return

    url = f"{base}/consent/{native_meeting_id}/gate"
    try:
        async with httpx.AsyncClient(timeout=_GATE_TIMEOUT_S) as client:
            r = await client.get(url)
    except Exception as e:  # noqa: BLE001 — unreachable gate fails CLOSED, not open
        log_event(
            "bot_spawn_consent_gate_unreachable", audience="system", level="error",
            span="bots.create", user_id=user_id, meeting_id=native_meeting_id,
            fields={"url": url, "error": str(e)},
        )
        raise ConsentDenied(native_meeting_id, "gate_unreachable") from e

    if r.status_code == 200:
        return

    status = "denied"
    try:
        body = r.json()
        if isinstance(body, dict):
            detail = body.get("detail")
            if isinstance(detail, dict) and detail.get("status"):
                status = str(detail["status"])
    except Exception:  # noqa: BLE001 — a non-JSON body still means "not allowed"
        pass

    log_event(
        "bot_spawn_consent_denied", audience="user", level="warning",
        span="bots.create", user_id=user_id, meeting_id=native_meeting_id,
        fields={"status": status, "gate_http_status": r.status_code},
    )
    raise ConsentDenied(native_meeting_id, status)
