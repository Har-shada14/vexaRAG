"""Fetches completed meetings from Vexa's own meeting-api and their generated notes from
notes-generation — both used EXACTLY as they already exist, no changes to either service.

Direct-to-meeting-api (not through the gateway): meeting-api trusts a caller-supplied
x-user-id header when reached directly (core/meetings/services/meeting-api/src/meeting_api
/collector/app.py `GET /meetings`) — the same convenience notes-generation's own
meeting_client.py already relies on for a same-host custom-backend service.

notes-generation has no "list all" endpoint (by design — it's keyed by meeting_id, see its
own README), so meetings are discovered via meeting-api's list and notes are looked up ONE AT
A TIME via notes-generation's existing GET /notes/{id}, skipping any that 404 (no notes
generated for that meeting yet)."""
import os
from typing import Optional

import httpx

MEETING_API_URL = os.environ.get("MEETING_API_URL", "http://127.0.0.1:18080")
NOTES_SERVICE_URL = os.environ.get("NOTES_SERVICE_URL", "http://127.0.0.1:9104")
# Single-tenant local dev, same assumption the rest of custom-backend makes (documents have no
# user scoping either) — the account whose completed meetings/notes get synced.
SYNC_USER_ID = os.environ.get("KB_SYNC_USER_ID", "1")


class MeetingApiUnavailable(Exception):
    pass


def _display_title(meeting: dict) -> str:
    """Mirrors clients/terminal/src/surfaces/liveMeetings.ts's own fallback exactly: a
    user-given title wins, otherwise "{platform} · {native_id}"."""
    data = meeting.get("data") or {}
    title = data.get("title") if isinstance(data, dict) else None
    if title:
        return title
    platform = meeting.get("platform") or "meeting"
    native = meeting.get("native_meeting_id") or "?"
    label = "Google Meet" if platform == "google_meet" else platform
    return f"{label} · {native}"


async def list_completed_meetings() -> list[dict]:
    """Returns [{native_meeting_id, platform, title, start_time}] for every completed meeting."""
    url = f"{MEETING_API_URL.rstrip('/')}/meetings"
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            r = await client.get(url, params={"status": "completed"}, headers={"x-user-id": SYNC_USER_ID})
    except Exception as e:  # noqa: BLE001
        raise MeetingApiUnavailable(f"meeting-api unreachable: {e}") from e
    if r.status_code != 200:
        raise MeetingApiUnavailable(f"meeting-api returned {r.status_code} for {url}: {r.text[:300]}")
    meetings = r.json().get("meetings") or []
    return [
        {
            "native_meeting_id": m.get("native_meeting_id"),
            "platform": m.get("platform"),
            "title": _display_title(m),
            "start_time": m.get("start_time"),
        }
        for m in meetings
        if m.get("native_meeting_id")
    ]


async def fetch_notes(native_meeting_id: str) -> Optional[dict]:
    """None when notes-generation 404s (no notes generated yet for this meeting) — that is
    NOT an error, it just means this meeting has nothing to sync yet."""
    url = f"{NOTES_SERVICE_URL.rstrip('/')}/notes/{native_meeting_id}"
    async with httpx.AsyncClient(timeout=15.0) as client:
        r = await client.get(url)
    if r.status_code == 404:
        return None
    if r.status_code != 200:
        raise MeetingApiUnavailable(f"notes-generation returned {r.status_code} for {url}: {r.text[:300]}")
    return r.json()
