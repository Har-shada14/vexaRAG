"""notes-generation — Ollama-based meeting notes/summary generation.

Built as a separate, self-hosted-model path because Vexa's own copilot mechanism requires an
Anthropic/Claude credential AND only arms correctly on a still-live meeting — this service
instead runs against a local Ollama model, triggered automatically off Vexa's own webhook.v1
`meeting.completed` event (see webhooks/README + POST /webhooks/meeting-completed below), working
from the already-completed meeting's stored transcript. That event fires from the SAME lifecycle
callback for both calendar auto-join and manual "Send bot" dispatch, so there is no "arm before
the meeting ends" timing requirement.

Standalone FastAPI service. Runs independently of Vexa's own codebase (vexa/) and of every other
custom-backend service — no shared imports, no shared process.
"""
import hashlib
import hmac
import json
import logging
import os
from typing import Optional

import httpx
from fastapi import Depends, FastAPI, HTTPException, Request
from sqlalchemy.orm import Session

from .consent_client import ConsentNotGranted, require_consent
from .db import Base, engine, get_db
from .meeting_client import TranscriptUnavailable, fetch_transcript, segments_to_text
from .models import MeetingNote
from .ollama_client import OllamaParseError, OllamaUnavailable, generate_notes
from .schemas import GenerateIn, NotesOut

logger = logging.getLogger("notes-generation")

EMAIL_SENDER_URL = os.environ.get("EMAIL_SENDER_URL", "http://127.0.0.1:9105")
WEBHOOK_SECRET = os.environ.get("WEBHOOK_SECRET")  # shared secret set on Vexa's PUT /user/webhook

app = FastAPI(title="notes-generation")

Base.metadata.create_all(bind=engine)


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "service": "notes-generation"}


@app.post("/api/admin/regenerate-all-notes")
async def regenerate_all_notes(db: Session = Depends(get_db)) -> dict:
    """Admin endpoint: regenerate notes for all meetings with transcription but no notes.
    Uses hardcoded meeting IDs that have transcription but no notes yet."""

    # Native Teams meeting IDs with transcription but no notes yet (ALL August meetings)
    meetings_to_process = [
        # Aug 25
        {"id": "479846759460915", "platform": "teams", "user_id": 1},  # 151
        {"id": "491296049597353", "platform": "teams", "user_id": 1},  # 147
        {"id": "477993188182571", "platform": "teams", "user_id": 1},  # 145
        {"id": "483042014831121", "platform": "teams", "user_id": 1},  # 142
        {"id": "473490106267460", "platform": "teams", "user_id": 1},  # 140
        {"id": "42502757809019", "platform": "teams", "user_id": 1},   # 138
        # Aug 24
        {"id": "424194033704499", "platform": "teams", "user_id": 1},  # 134
        {"id": "449678562337931", "platform": "teams", "user_id": 1},  # 132
        {"id": "478888141908354", "platform": "teams", "user_id": 1},  # 125
        {"id": "491545095318029", "platform": "teams", "user_id": 1},  # 124
        {"id": "440264070833246", "platform": "teams", "user_id": 1},  # 123
        {"id": "419835417137768", "platform": "teams", "user_id": 1},  # 121
        # Aug 20
        {"id": "44537638388951", "platform": "teams", "user_id": 1},   # 116
        {"id": "467126862018250", "platform": "teams", "user_id": 1},  # 110
        {"id": "444337457781521", "platform": "teams", "user_id": 1},  # 108
        {"id": "471229362830701", "platform": "teams", "user_id": 1},  # 106
        {"id": "474488427392614", "platform": "teams", "user_id": 1},  # 105
        # Aug 19
        {"id": "414040348844009", "platform": "teams", "user_id": 1},  # 104
        {"id": "461771067969232", "platform": "teams", "user_id": 1},  # 102
        {"id": "484649017645363", "platform": "teams", "user_id": 1},  # 101
        {"id": "438676747085522", "platform": "teams", "user_id": 1},  # 100
        {"id": "465624051160508", "platform": "teams", "user_id": 1},  # 98
        {"id": "463812681012124", "platform": "teams", "user_id": 1},  # 96
        {"id": "471745743804548", "platform": "teams", "user_id": 1},  # 94
        # Aug 18-17
        {"id": "427954503254904", "platform": "teams", "user_id": 1},  # 55
        {"id": "440040926235178", "platform": "teams", "user_id": 1},  # 53
    ]

    generated = []
    failed = []

    for meeting in meetings_to_process:
        try:
            meeting_id = str(meeting["id"])
            platform = meeting.get("platform", "teams")
            user_id = meeting.get("user_id", 1)

            row = await _generate_and_store(
                db, platform=platform, native_meeting_id=meeting_id, user_id=user_id
            )
            generated.append(meeting_id)
            logger.info(f"✅ Generated notes for meeting {meeting_id}")
        except Exception as e:
            failed.append({"meeting_id": meeting_id, "error": str(e)})
            logger.warning(f"❌ Failed to generate notes for meeting {meeting_id}: {e}")

    return {
        "total_meetings": len(meetings_to_process),
        "generated": len(generated),
        "failed": len(failed),
        "generated_ids": generated,
        "failed_details": failed
    }


def _row_to_notes_out(row: MeetingNote) -> NotesOut:
    return NotesOut(
        meeting_id=row.meeting_id, platform=row.platform, summary=row.summary,
        decisions=row.decisions or [], action_items=row.action_items or [],
        model_used=row.model_used, generated_at=row.generated_at,
    )


async def _generate_and_store(db: Session, *, platform: str, native_meeting_id: str, user_id: int) -> MeetingNote:
    """The one generation path — called by both POST /generate (on-demand) and the completion
    webhook (automatic), so the two never drift."""
    await require_consent(native_meeting_id)

    transcript = await fetch_transcript(platform, native_meeting_id, user_id)
    text = segments_to_text(transcript)
    if not text.strip():
        raise TranscriptUnavailable(f"meeting '{native_meeting_id}' has no transcript segments yet")

    result = await generate_notes(text)

    row = db.get(MeetingNote, native_meeting_id)
    if row is None:
        row = MeetingNote(meeting_id=native_meeting_id)
        db.add(row)
    row.platform = platform
    row.summary = result["summary"]
    row.decisions = result["decisions"]
    row.action_items = result["action_items"]
    row.raw_response = result["raw"]
    row.model_used = result["model"]
    db.commit()
    db.refresh(row)
    return row


@app.post("/generate/{native_meeting_id}", response_model=NotesOut)
async def generate(native_meeting_id: str, body: GenerateIn, db: Session = Depends(get_db)) -> NotesOut:
    try:
        row = await _generate_and_store(
            db, platform=body.platform, native_meeting_id=native_meeting_id, user_id=body.user_id,
        )
    except ConsentNotGranted as e:
        raise HTTPException(status_code=403, detail=str(e))
    except TranscriptUnavailable as e:
        raise HTTPException(status_code=422, detail=str(e))
    except (OllamaUnavailable, OllamaParseError) as e:
        raise HTTPException(status_code=502, detail=str(e))
    return _row_to_notes_out(row)


@app.get("/notes/{native_meeting_id}", response_model=NotesOut)
def get_notes(native_meeting_id: str, db: Session = Depends(get_db)) -> NotesOut:
    row = db.get(MeetingNote, native_meeting_id)
    if row is None:
        raise HTTPException(status_code=404, detail=f"no notes generated yet for meeting '{native_meeting_id}'")
    return _row_to_notes_out(row)


def _verify_signature(payload_bytes: bytes, headers, secret: str) -> bool:
    """Mirrors Vexa's webhooks/delivery.py verify_signature exactly: sha256=hmac_sha256(secret,
    "<ts>." + body) in X-Webhook-Signature, X-Webhook-Timestamp alongside it."""
    sig = headers.get("x-webhook-signature")
    ts = headers.get("x-webhook-timestamp")
    if not sig or not ts:
        return False
    signed_content = f"{ts}.".encode() + payload_bytes
    expected = "sha256=" + hmac.new(secret.encode(), signed_content, hashlib.sha256).hexdigest()
    return hmac.compare_digest(sig, expected)


async def _trigger_email_send(*, platform: str, native_meeting_id: str, user_id: int) -> None:
    """Best-effort: notes generation having succeeded must never be undone by an email hiccup."""
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            r = await client.post(
                f"{EMAIL_SENDER_URL.rstrip('/')}/send/{native_meeting_id}",
                json={"platform": platform, "user_id": user_id},
            )
        if r.status_code >= 300:
            logger.warning("email-sender trigger for %s returned %s: %s", native_meeting_id, r.status_code, r.text[:300])
    except Exception as e:  # noqa: BLE001
        logger.warning("email-sender trigger for %s failed (best-effort): %s", native_meeting_id, e)


@app.post("/webhooks/meeting-completed")
async def meeting_completed_webhook(request: Request, db: Session = Depends(get_db)) -> dict:
    """Receives Vexa's own webhook.v1 `meeting.completed` event (meeting-api's
    lifecycle callback fires this for BOTH auto-join and manually-dispatched bots — the same
    terminal-transition code path, so this trigger carries no "arm before the meeting ends"
    timing requirement). Register with Vexa via `PUT /user/webhook` on admin-api pointing at this
    URL — see README.md."""
    raw = await request.body()
    if WEBHOOK_SECRET:
        if not _verify_signature(raw, request.headers, WEBHOOK_SECRET):
            raise HTTPException(status_code=401, detail="invalid webhook signature")

    try:
        envelope = json.loads(raw)
    except json.JSONDecodeError:
        raise HTTPException(status_code=400, detail="body is not valid JSON")

    if envelope.get("event_type") != "meeting.completed":
        return {"skipped": f"event_type={envelope.get('event_type')!r}, not meeting.completed"}

    meeting = (envelope.get("data") or {}).get("meeting") or {}
    if meeting.get("status") != "completed":
        return {"skipped": f"meeting status is {meeting.get('status')!r}, not completed"}

    platform: Optional[str] = meeting.get("platform")
    native_meeting_id: Optional[str] = meeting.get("native_meeting_id")
    user_id: Optional[int] = meeting.get("user_id")
    if not (platform and native_meeting_id and user_id is not None):
        raise HTTPException(status_code=422, detail="payload missing platform/native_meeting_id/user_id")

    try:
        await _generate_and_store(db, platform=platform, native_meeting_id=native_meeting_id, user_id=user_id)
    except ConsentNotGranted as e:
        # Permanent (until a human acts) — acknowledge so Vexa's delivery ledger doesn't retry forever.
        return {"skipped": str(e)}
    except TranscriptUnavailable as e:
        return {"skipped": str(e)}
    except (OllamaUnavailable, OllamaParseError) as e:
        # Worth retrying — Ollama/parse hiccups are often transient; Vexa's sink retries on 5xx.
        raise HTTPException(status_code=502, detail=str(e))

    await _trigger_email_send(platform=platform, native_meeting_id=native_meeting_id, user_id=user_id)
    return {"generated": True, "meeting_id": native_meeting_id}
