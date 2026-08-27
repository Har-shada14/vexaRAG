"""Calls into Vexa's own meeting-api — direct, same-host, x-user-id trust pattern already used
identically by knowledge-base/app/meeting_client.py and email-sender/app/meeting_client.py (not
through the gateway; meeting-api trusts a caller-supplied x-user-id header for same-host callers).
Read-only: this module only ever GETs.
"""
import os
from typing import List, Optional, TypedDict

import httpx

MEETING_API_URL = os.environ.get("MEETING_API_URL", "http://127.0.0.1:18080")
# Same knob knowledge-base uses (KB_SYNC_USER_ID) for its own background sync — there's no real
# "who is polling" identity for a background job, so this is a fixed, configurable placeholder,
# not a per-request caller.
SYNC_USER_ID = os.environ.get("KG_SYNC_USER_ID", "1")


class MeetingApiUnavailable(Exception):
    pass


class CompletedMeeting(TypedDict):
    native_meeting_id: str
    platform: str
    title: str
    start_time: Optional[str]


def _display_title(m: dict) -> str:
    data = m.get("data") or {}
    title = data.get("title")
    if title:
        return str(title)
    platform = m.get("platform") or "meeting"
    return f"{platform} · {m.get('native_meeting_id')}"


async def list_completed_meetings() -> List[CompletedMeeting]:
    """[{native_meeting_id, platform, title, start_time}] for every completed meeting — same
    endpoint/shape knowledge-base's own list_completed_meetings() already uses."""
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
        for m in meetings if m.get("native_meeting_id")
    ]


class Attendee(TypedDict, total=False):
    email: str
    name: str


async def fetch_attendees(platform: str, native_meeting_id: str) -> List[Attendee]:
    """Mirrors email-sender/app/meeting_client.py::fetch_attendees exactly — there is no
    dedicated attendees endpoint on meeting-api; attendee data rides along on the SAME transcript
    payload every other consumer (notes-generation, email-sender) already fetches, under
    `data.attendees`. Filtered to entries that actually carry an email — an attendee with no
    email can't be deduplicated against Person.email, so it can't be represented here."""
    url = f"{MEETING_API_URL.rstrip('/')}/transcripts/{platform}/{native_meeting_id}"
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            r = await client.get(url, headers={"x-user-id": SYNC_USER_ID})
    except Exception as e:  # noqa: BLE001
        raise MeetingApiUnavailable(f"meeting-api unreachable: {e}") from e
    if r.status_code != 200:
        raise MeetingApiUnavailable(f"meeting-api returned {r.status_code} for {url}: {r.text[:300]}")
    data = (r.json() or {}).get("data") or {}
    attendees = data.get("attendees") or []
    return [a for a in attendees if isinstance(a, dict) and a.get("email")]


async def fetch_observed_attendee_names(platform: str, native_meeting_id: str) -> List[str]:
    """Names the BOT ITSELF observed rendered in the meeting UI (`data.observed_attendees` —
    e.g. Teams roster names via @vexa/teams-capture's getRoster(), reported on the terminal
    lifecycle event; see meeting-api's lifecycle/machine.py `observed_attendees` field).

    Deliberately a SEPARATE function from fetch_attendees, not a merge: this source carries NO
    email (a display name is all the platform UI ever gives the bot), so it can never be
    deduplicated against Person.email the way a calendar attendee is — the caller
    (extraction.sync_meeting) must route these through the weaker name-only identity path
    (extraction._get_or_create_person_by_name_only), never conflate the two. Same
    meeting-api round-trip as fetch_attendees (the transcript endpoint's full `data`), so no new
    HTTP call shape — just a different key read from the SAME response."""
    url = f"{MEETING_API_URL.rstrip('/')}/transcripts/{platform}/{native_meeting_id}"
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            r = await client.get(url, headers={"x-user-id": SYNC_USER_ID})
    except Exception as e:  # noqa: BLE001
        raise MeetingApiUnavailable(f"meeting-api unreachable: {e}") from e
    if r.status_code != 200:
        raise MeetingApiUnavailable(f"meeting-api returned {r.status_code} for {url}: {r.text[:300]}")
    data = (r.json() or {}).get("data") or {}
    observed = data.get("observed_attendees") or []
    names: List[str] = []
    seen: set = set()
    for a in observed:
        name = (a.get("name") if isinstance(a, dict) else None) or ""
        name = name.strip()
        if not name or name.lower() in seen:
            continue
        seen.add(name.lower())
        names.append(name)
    return names
