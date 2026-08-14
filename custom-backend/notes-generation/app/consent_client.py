"""The enforcement gate this service must check before acting on a meeting's transcript — the
same gate meeting-api's bot dispatch checks (see ../../projects/README.md). Unlike meeting-api's
dispatch gate (deployment-optional, off when unset — a vanilla Vexa install must be unaffected),
this check is NOT optional here: notes-generation only exists as part of this custom product, so
consent is core to its own operation, not an add-on."""
import os

import httpx

PROJECTS_SERVICE_URL = os.environ.get("PROJECTS_SERVICE_URL", "http://127.0.0.1:9102")


class ConsentNotGranted(Exception):
    def __init__(self, meeting_id: str, status: str):
        self.meeting_id = meeting_id
        self.status = status
        super().__init__(f"consent for meeting '{meeting_id}' is '{status}' — refusing to act on it")


async def require_consent(native_meeting_id: str) -> None:
    url = f"{PROJECTS_SERVICE_URL.rstrip('/')}/consent/{native_meeting_id}/gate"
    try:
        async with httpx.AsyncClient(timeout=8.0) as client:
            r = await client.get(url)
    except Exception as e:  # noqa: BLE001 — unreachable gate fails CLOSED, not open
        raise ConsentNotGranted(native_meeting_id, "gate_unreachable") from e
    if r.status_code == 200:
        return
    status = "denied"
    try:
        body = r.json()
        detail = body.get("detail") if isinstance(body, dict) else None
        if isinstance(detail, dict) and detail.get("status"):
            status = str(detail["status"])
    except Exception:  # noqa: BLE001
        pass
    raise ConsentNotGranted(native_meeting_id, status)
