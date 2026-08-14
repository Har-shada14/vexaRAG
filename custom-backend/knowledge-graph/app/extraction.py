"""The sync/extraction pipeline (COR-10 §1-2): for every completed meeting not already ingested,
fetch notes-generation's existing output, turn its decisions/action_items into graph rows linked
by meeting_id, and record real attendees as person <-attended- meeting.

Called both by the manual `POST /sync` route and by main.py's background poller — the same
function either way, so there is exactly one code path to reason about (see main.py's docstring
for why polling, not a webhook, is the trigger here).
"""
import logging
from datetime import datetime
from typing import Optional

from sqlalchemy.orm import Session

from . import meeting_client, notes_client
from .models import ActionItem, Decision, IngestedMeeting, Meeting, Person, meeting_attendee

logger = logging.getLogger("knowledge-graph")


def _parse_dt(value: Optional[str]) -> Optional[datetime]:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def _get_or_create_person(db: Session, *, email: str, name: Optional[str]) -> Person:
    person = db.query(Person).filter(Person.email == email).first()
    if person is not None:
        return person
    person = Person(email=email, name=name)
    db.add(person)
    db.flush()  # need person.person_id before it's referenced by meeting_attendee/assigned_person_id
    return person


def _match_owner(owner: str, attendees: list[Person]) -> Optional[Person]:
    """`owner` is a free-text name an LLM pulled out of a transcript (notes-generation's
    ollama_client._normalize) — not an email, not guaranteed to match any real attendee's name
    character-for-character. Exact case-insensitive match first; a substring match (either
    direction) as a fallback for "Sarah" matching attendee "Sarah Chen." No match -> None,
    correctly leaving ActionItem.assigned_person_id null rather than guessing wrong."""
    owner_lower = owner.strip().lower()
    if not owner_lower:
        return None
    for p in attendees:
        if p.name and p.name.strip().lower() == owner_lower:
            return p
    for p in attendees:
        if p.name:
            name_lower = p.name.strip().lower()
            if owner_lower in name_lower or name_lower in owner_lower:
                return p
    return None


async def sync_meeting(db: Session, *, native_meeting_id: str, platform: str, title: str,
                        start_time: Optional[str]) -> dict:
    """Ingests exactly one meeting. Returns a small summary dict for logging/testing — never
    raises on "notes not ready yet" (that's a normal, expected state, not a failure)."""
    notes = await notes_client.fetch_notes(native_meeting_id)
    if notes is None:
        return {"meeting_id": native_meeting_id, "status": "notes_not_ready_yet"}

    attendees_raw = await meeting_client.fetch_attendees(platform, native_meeting_id)
    attendees = [
        _get_or_create_person(db, email=a["email"], name=a.get("name"))
        for a in attendees_raw
    ]

    meeting = db.get(Meeting, native_meeting_id)
    if meeting is None:
        meeting = Meeting(meeting_id=native_meeting_id)
        db.add(meeting)
    meeting.title = title
    meeting.date = _parse_dt(start_time)
    meeting.platform = platform
    db.flush()

    existing_attendee_ids = {
        row.person_id for row in
        db.query(meeting_attendee).filter(meeting_attendee.c.meeting_id == native_meeting_id).all()
    }
    for p in attendees:
        if p.person_id not in existing_attendee_ids:
            db.execute(meeting_attendee.insert().values(meeting_id=native_meeting_id, person_id=p.person_id))

    decisions_created = 0
    for text in notes.get("decisions") or []:
        db.add(Decision(meeting_id=native_meeting_id, text=text))
        decisions_created += 1

    action_items_created = 0
    for raw in notes.get("action_items") or []:
        owner = raw.get("owner")
        assigned = _match_owner(owner, attendees) if owner else None
        db.add(ActionItem(
            meeting_id=native_meeting_id, text=raw["item"],
            assigned_person_id=assigned.person_id if assigned else None,
        ))
        action_items_created += 1

    db.add(IngestedMeeting(meeting_id=native_meeting_id))
    db.commit()

    return {
        "meeting_id": native_meeting_id, "status": "ingested",
        "decisions_created": decisions_created, "action_items_created": action_items_created,
        "attendees": len(attendees),
    }


async def sync_all(db: Session) -> dict:
    """The full pass: list every completed meeting, skip anything already in the ledger, ingest
    the rest. Returns counts, not full rows — callers that want to inspect what landed query the
    tables directly (see main.py's read endpoints)."""
    already = {row.meeting_id for row in db.query(IngestedMeeting.meeting_id).all()}
    meetings = await meeting_client.list_completed_meetings()

    ingested, not_ready, skipped = [], [], 0
    for m in meetings:
        native_id = m["native_meeting_id"]
        if native_id in already:
            skipped += 1
            continue
        result = await sync_meeting(
            db, native_meeting_id=native_id, platform=m["platform"],
            title=m["title"], start_time=m.get("start_time"),
        )
        if result["status"] == "ingested":
            ingested.append(result)
        else:
            not_ready.append(native_id)

    return {"ingested": ingested, "not_ready_yet": not_ready, "already_ingested_skipped": skipped}
