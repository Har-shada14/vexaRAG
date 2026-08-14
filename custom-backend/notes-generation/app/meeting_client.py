"""Fetches a meeting's transcript from Vexa's own meeting-api — the same endpoint used during
live testing: GET /transcripts/{platform}/{native_meeting_id}. Direct-to-meeting-api (not through
the gateway): meeting-api trusts a caller-supplied x-user-id header when reached directly
(core/meetings/services/meeting-api/src/meeting_api/collector/app.py) — a dev/same-host
convenience the gateway relies on when fronting it; the gateway's own X-API-Key resolution is
not needed for a same-host custom-backend service calling meeting-api directly."""
import os
from typing import Optional

import httpx

MEETING_API_URL = os.environ.get("MEETING_API_URL", "http://127.0.0.1:18080")


class TranscriptUnavailable(Exception):
    """The meeting has no transcript yet, or meeting-api returned an error."""


async def fetch_transcript(platform: str, native_meeting_id: str, user_id: int) -> dict:
    url = f"{MEETING_API_URL.rstrip('/')}/transcripts/{platform}/{native_meeting_id}"
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            r = await client.get(url, headers={"x-user-id": str(user_id)})
    except Exception as e:  # noqa: BLE001
        raise TranscriptUnavailable(f"meeting-api unreachable: {e}") from e
    if r.status_code != 200:
        raise TranscriptUnavailable(f"meeting-api returned {r.status_code} for {url}: {r.text[:300]}")
    return r.json()


def segments_to_text(transcript: dict) -> str:
    """Speaker-labelled transcript text, oldest first — the prompt's source material."""
    segments = transcript.get("segments") or []
    lines = []
    for seg in segments:
        speaker: Optional[str] = seg.get("speaker")
        text = (seg.get("text") or "").strip()
        if not text:
            continue
        lines.append(f"{speaker or 'Unknown speaker'}: {text}")
    return "\n".join(lines)
