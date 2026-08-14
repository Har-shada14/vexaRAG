"""Attendee emails come from Vexa's calendar sync data — meeting.data.attendees, which rides
along on the SAME transcript endpoint notes-generation uses (core/meetings/services/meeting-api/
src/meeting_api/calendar_sync/service.py stores it there at sync time; there is no dedicated
attendees endpoint — confirmed by reading meeting-api's collector/calendar_sync source). The same
response also carries the meeting's title (data.title, settable via meeting-api's PUT) and its
start_time (top-level, ISO UTC) — both needed for the "meeting title + date" email subject, so
one call serves both needs rather than fetching the meeting twice."""
import os
from typing import List, Optional, TypedDict

import httpx

MEETING_API_URL = os.environ.get("MEETING_API_URL", "http://127.0.0.1:18080")


class Attendee(TypedDict, total=False):
    email: str
    name: str


class MeetingContext(TypedDict):
    attendees: List[Attendee]
    title: Optional[str]
    start_time: Optional[str]


class MeetingLookupFailed(Exception):
    pass


async def fetch_meeting_context(platform: str, native_meeting_id: str, user_id: int) -> MeetingContext:
    url = f"{MEETING_API_URL.rstrip('/')}/transcripts/{platform}/{native_meeting_id}"
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            r = await client.get(url, headers={"x-user-id": str(user_id)})
    except Exception as e:  # noqa: BLE001
        raise MeetingLookupFailed(f"meeting-api unreachable: {e}") from e
    if r.status_code != 200:
        raise MeetingLookupFailed(f"meeting-api returned {r.status_code} for {url}: {r.text[:300]}")
    body = r.json() or {}
    data = body.get("data") or {}
    attendees = data.get("attendees") or []
    return MeetingContext(
        attendees=[a for a in attendees if isinstance(a, dict) and a.get("email")],
        title=data.get("title") or None,
        start_time=body.get("start_time") or None,
    )


async def fetch_attendees(platform: str, native_meeting_id: str, user_id: int) -> List[Attendee]:
    """Thin convenience wrapper — kept so a caller that only needs attendees doesn't have to know
    about MeetingContext."""
    ctx = await fetch_meeting_context(platform, native_meeting_id, user_id)
    return ctx["attendees"]
