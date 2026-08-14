"""Read-only calls into notes-generation's EXISTING output — its public `GET /notes/{id}`
endpoint, never its database, never its code. This is deliberately the only touchpoint this
service has with notes-generation (see main.py's docstring for the full trigger-architecture
reasoning): notes-generation is left completely unmodified.
"""
import os
from typing import List, Optional, TypedDict

import httpx

NOTES_SERVICE_URL = os.environ.get("NOTES_SERVICE_URL", "http://127.0.0.1:9104")


class NotesServiceUnavailable(Exception):
    pass


class ActionItemOut(TypedDict):
    item: str
    owner: Optional[str]


class NotesOut(TypedDict):
    meeting_id: str
    platform: str
    summary: str
    decisions: List[str]
    action_items: List[ActionItemOut]
    model_used: str
    generated_at: str


async def fetch_notes(native_meeting_id: str) -> Optional[NotesOut]:
    """None means "not generated yet" (a plain 404 from notes-generation, not an error) — same
    contract knowledge-base's own fetch_notes() already relies on. Any other non-200 is a real
    failure and raises, same as everywhere else in custom-backend."""
    url = f"{NOTES_SERVICE_URL.rstrip('/')}/notes/{native_meeting_id}"
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            r = await client.get(url)
    except Exception as e:  # noqa: BLE001
        raise NotesServiceUnavailable(f"notes-generation unreachable: {e}") from e
    if r.status_code == 404:
        return None
    if r.status_code != 200:
        raise NotesServiceUnavailable(f"notes-generation returned {r.status_code} for {url}: {r.text[:300]}")
    return r.json()
