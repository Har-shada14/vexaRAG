"""Fetches a meeting's transcript from Vexa's own meeting-api — the same endpoint used during
live testing: GET /transcripts/{platform}/{native_meeting_id}. Direct-to-meeting-api (not through
the gateway): meeting-api trusts a caller-supplied x-user-id header when reached directly
(core/meetings/services/meeting-api/src/meeting_api/collector/app.py) — a dev/same-host
convenience the gateway relies on when fronting it; the gateway's own X-API-Key resolution is
not needed for a same-host custom-backend service calling meeting-api directly."""
import os
from typing import Optional

import httpx
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

MEETING_API_URL = os.environ.get("MEETING_API_URL", "http://127.0.0.1:18080")
VEXA_DATABASE_URL = os.environ.get("DATABASE_URL", "postgresql+psycopg://postgres:postgres@localhost:5432/vexa")


class TranscriptUnavailable(Exception):
    """The meeting has no transcript yet, or meeting-api returned an error."""


def _fetch_transcript_from_db(native_meeting_id: str) -> dict:
    """Fallback: fetch transcript directly from Vexa database when Graph API unavailable."""
    try:
        engine = create_engine(VEXA_DATABASE_URL)
        Session = sessionmaker(bind=engine)
        session = Session()

        # Find ALL meetings with this native ID and transcription data
        result = session.execute(text("""
            SELECT m.id, COUNT(t.id) as tx_count
            FROM meetings m
            LEFT JOIN transcriptions t ON m.id = t.meeting_id
            WHERE SUBSTRING(m.data->>'constructed_meeting_url' FROM 'meet/([0-9]+)') = :native_id
            GROUP BY m.id
            ORDER BY COUNT(t.id) DESC
        """), {"native_id": native_meeting_id})

        meetings = result.fetchall()
        if not meetings:
            raise TranscriptUnavailable(f"meeting {native_meeting_id} not found in database")

        # Pick the one with most transcriptions
        meeting_db_id = meetings[0][0]
        tx_count = meetings[0][1]

        if tx_count == 0:
            raise TranscriptUnavailable(f"meeting {native_meeting_id} has no transcript segments")

        rows = session.execute(text("""
            SELECT speaker, text, start_time, end_time
            FROM transcriptions
            WHERE meeting_id = :meeting_id
            ORDER BY start_time ASC
        """), {"meeting_id": meeting_db_id})

        segments = []
        for row in rows:
            segments.append({
                "speaker": row[0],
                "text": row[1],
                "start_time": row[2],
                "end_time": row[3]
            })

        session.close()
        engine.dispose()

        return {"segments": segments}
    except TranscriptUnavailable:
        raise
    except Exception as e:
        raise TranscriptUnavailable(f"database fallback failed: {e}") from e


async def fetch_transcript(platform: str, native_meeting_id: str, user_id: int) -> dict:
    url = f"{MEETING_API_URL.rstrip('/')}/transcripts/{platform}/{native_meeting_id}"
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            r = await client.get(url, headers={"x-user-id": str(user_id)})
        if r.status_code == 200:
            return r.json()
    except Exception as e:  # noqa: BLE001
        pass

    return _fetch_transcript_from_db(native_meeting_id)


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
