import os

os.environ["KG_DATABASE_URL"] = "sqlite:///:memory:"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import func  # noqa: E402

from app import extraction, main, meeting_client, notes_client  # noqa: E402
from app.db import Base, SessionLocal, engine  # noqa: E402
from app.models import ActionItem, Decision, IngestedMeeting, Meeting, Person, meeting_attendee  # noqa: E402

Base.metadata.create_all(bind=engine)

client = TestClient(main.app)


def _db():
    return SessionLocal()


@pytest.fixture(autouse=True)
def _clean_tables():
    db = _db()
    try:
        for model in (ActionItem, Decision, IngestedMeeting, Meeting, Person):
            db.query(model).delete()
        db.commit()
    finally:
        db.close()
    yield


@pytest.fixture(autouse=True)
def _no_observed_attendees_by_default(monkeypatch):
    """fetch_observed_attendee_names (the bot-observed-roster source, no email) makes its own
    meeting-api round-trip independent of fetch_attendees — every existing test that doesn't care
    about it would otherwise hit a REAL network call. Default it to empty; a test exercising the
    observed-attendee path overrides this with its own monkeypatch.setattr AFTER this fixture
    runs, which wins (pytest applies fixtures before the test body)."""
    async def _empty(platform, mid):
        return []
    monkeypatch.setattr(meeting_client, "fetch_observed_attendee_names", _empty)


NOTES_FULL = {
    "meeting_id": "m-full", "platform": "google_meet", "summary": "discussed things",
    "decisions": ["Ship v2 by Friday", "Drop the legacy endpoint"],
    "action_items": [
        {"item": "Write the migration guide", "owner": "Priya Shah"},
        {"item": "Update the changelog", "owner": "Sam"},  # partial-name match test
        {"item": "Nobody claimed this", "owner": None},
    ],
    "model_used": "llama3.1", "generated_at": "2026-08-07T10:00:00Z",
}
NOTES_EMPTY = {
    "meeting_id": "m-empty", "platform": "zoom", "summary": "quick sync, nothing decided",
    "decisions": [], "action_items": [], "model_used": "llama3.1",
    "generated_at": "2026-08-07T10:05:00Z",
}
ATTENDEES_FULL = [
    {"email": "priya@example.com", "name": "Priya Shah"},
    {"email": "sam@example.com", "name": "Sam Okafor"},
    {"email": "guest@example.com", "name": "Guest Without Tasks"},
]


def test_health():
    assert client.get("/health").json() == {"status": "ok", "service": "knowledge-graph"}


async def test_sync_meeting_extracts_decisions_action_items_and_attendees(monkeypatch):
    async def fake_fetch_notes(mid):
        return NOTES_FULL if mid == "m-full" else None

    async def fake_fetch_attendees(platform, mid):
        return ATTENDEES_FULL

    monkeypatch.setattr(notes_client, "fetch_notes", fake_fetch_notes)
    monkeypatch.setattr(meeting_client, "fetch_attendees", fake_fetch_attendees)

    db = _db()
    try:
        result = await extraction.sync_meeting(
            db, native_meeting_id="m-full", platform="google_meet", title="Planning sync", start_time="2026-08-07T09:00:00Z",
        )
        assert result["status"] == "ingested"
        assert result["decisions_created"] == 2
        assert result["action_items_created"] == 3
        assert result["attendees"] == 3

        decisions = db.query(Decision).filter(Decision.meeting_id == "m-full").all()
        assert {d.text for d in decisions} == {"Ship v2 by Friday", "Drop the legacy endpoint"}
        assert all(d.source_type == "meeting" for d in decisions)

        items = {i.text: i for i in db.query(ActionItem).filter(ActionItem.meeting_id == "m-full").all()}
        priya = db.query(Person).filter(Person.email == "priya@example.com").first()
        sam = db.query(Person).filter(Person.email == "sam@example.com").first()

        assert items["Write the migration guide"].assigned_person_id == priya.person_id
        assert items["Update the changelog"].assigned_person_id == sam.person_id  # "Sam" -> "Sam Okafor"
        assert items["Nobody claimed this"].assigned_person_id is None

        assert db.query(IngestedMeeting).filter(IngestedMeeting.meeting_id == "m-full").first() is not None
    finally:
        db.close()


async def test_meeting_with_no_decisions_or_action_items_creates_no_placeholder_rows(monkeypatch):
    async def fake_fetch_notes(mid):
        return NOTES_EMPTY if mid == "m-empty" else None

    async def fake_fetch_attendees(platform, mid):
        return []

    monkeypatch.setattr(notes_client, "fetch_notes", fake_fetch_notes)
    monkeypatch.setattr(meeting_client, "fetch_attendees", fake_fetch_attendees)

    db = _db()
    try:
        result = await extraction.sync_meeting(
            db, native_meeting_id="m-empty", platform="zoom", title="Quick sync", start_time="2026-08-07T09:30:00Z",
        )
        assert result["status"] == "ingested"
        assert result["decisions_created"] == 0
        assert result["action_items_created"] == 0

        assert db.query(Decision).filter(Decision.meeting_id == "m-empty").count() == 0
        assert db.query(ActionItem).filter(ActionItem.meeting_id == "m-empty").count() == 0
        # the meeting itself IS recorded (it happened, it just produced no facts) —
        # only the fact rows are correctly absent.
        assert db.get(Meeting, "m-empty") is not None
        assert db.query(IngestedMeeting).filter(IngestedMeeting.meeting_id == "m-empty").first() is not None
    finally:
        db.close()


async def test_notes_not_ready_yet_is_not_an_error_and_not_ledgered(monkeypatch):
    async def fake_fetch_notes(mid):
        return None

    monkeypatch.setattr(notes_client, "fetch_notes", fake_fetch_notes)

    db = _db()
    try:
        result = await extraction.sync_meeting(
            db, native_meeting_id="m-pending", platform="zoom", title="Not summarized yet", start_time=None,
        )
        assert result["status"] == "notes_not_ready_yet"
        assert db.get(Meeting, "m-pending") is None
        assert db.query(IngestedMeeting).filter(IngestedMeeting.meeting_id == "m-pending").first() is None
    finally:
        db.close()


async def test_sync_all_skips_already_ingested_meetings(monkeypatch):
    calls = {"fetch_notes": 0}

    async def fake_fetch_notes(mid):
        calls["fetch_notes"] += 1
        return NOTES_EMPTY if mid == "m-empty" else None

    async def fake_fetch_attendees(platform, mid):
        return []

    async def fake_list_completed_meetings():
        return [{"native_meeting_id": "m-empty", "platform": "zoom", "title": "Quick sync", "start_time": None}]

    monkeypatch.setattr(notes_client, "fetch_notes", fake_fetch_notes)
    monkeypatch.setattr(meeting_client, "fetch_attendees", fake_fetch_attendees)
    monkeypatch.setattr(meeting_client, "list_completed_meetings", fake_list_completed_meetings)

    db = _db()
    try:
        r1 = await extraction.sync_all(db)
        assert len(r1["ingested"]) == 1
        assert calls["fetch_notes"] == 1

        r2 = await extraction.sync_all(db)
        assert r2["already_ingested_skipped"] == 1
        assert r2["ingested"] == []
        assert calls["fetch_notes"] == 1  # NOT called again — the ledger, not a re-check, prevented it
    finally:
        db.close()


async def test_query_person_action_items_across_meetings(monkeypatch):
    async def fake_fetch_notes(mid):
        return {
            "m-q1": {**NOTES_FULL, "meeting_id": "m-q1", "decisions": [], "action_items": [
                {"item": "Task A", "owner": "Priya Shah"},
            ]},
            "m-q2": {**NOTES_FULL, "meeting_id": "m-q2", "decisions": [], "action_items": [
                {"item": "Task B", "owner": "Priya Shah"},
            ]},
        }.get(mid)

    async def fake_fetch_attendees(platform, mid):
        return [{"email": "priya@example.com", "name": "Priya Shah"}]

    monkeypatch.setattr(notes_client, "fetch_notes", fake_fetch_notes)
    monkeypatch.setattr(meeting_client, "fetch_attendees", fake_fetch_attendees)

    db = _db()
    try:
        await extraction.sync_meeting(db, native_meeting_id="m-q1", platform="google_meet", title="Meeting 1", start_time="2026-08-01T09:00:00Z")
        await extraction.sync_meeting(db, native_meeting_id="m-q2", platform="google_meet", title="Meeting 2", start_time="2026-08-05T09:00:00Z")
        priya_id = db.query(Person).filter(Person.email == "priya@example.com").first().person_id
    finally:
        db.close()

    r = client.get(f"/people/{priya_id}/action-items")
    assert r.status_code == 200
    items = r.json()
    assert {i["text"] for i in items} == {"Task A", "Task B"}
    assert {i["meeting_title"] for i in items} == {"Meeting 1", "Meeting 2"}


async def test_same_email_across_two_meetings_resolves_to_one_person_not_a_duplicate(monkeypatch):
    """The exact 'schedule a second meeting with the same person' check: same attendee email on
    two separately-ingested meetings must resolve to ONE Person row, and that person's graph
    profile must list BOTH meetings under attended — not two duplicate Person records each
    holding one. Exercises extraction._get_or_create_person's email-keyed lookup directly against
    two real sync_meeting calls (not a seeded fixture), so this is the same code path a real
    Google-Calendar-sourced meeting would run through."""
    async def fake_fetch_notes(mid):
        return {"m-dip-1": NOTES_EMPTY, "m-dip-2": NOTES_EMPTY}.get(mid) and {
            **NOTES_EMPTY, "meeting_id": mid,
        }

    async def fake_fetch_attendees(platform, mid):
        return [{"email": "dipali@example.com", "name": "Dipali"}]

    monkeypatch.setattr(notes_client, "fetch_notes", fake_fetch_notes)
    monkeypatch.setattr(meeting_client, "fetch_attendees", fake_fetch_attendees)

    db = _db()
    try:
        await extraction.sync_meeting(db, native_meeting_id="m-dip-1", platform="google_meet",
                                      title="1:1 with Dipali", start_time="2026-08-14T15:00:00Z")
        await extraction.sync_meeting(db, native_meeting_id="m-dip-2", platform="google_meet",
                                      title="Follow-up with Dipali", start_time="2026-08-21T15:00:00Z")
        people = db.query(Person).filter(Person.email == "dipali@example.com").all()
        assert len(people) == 1, "two meetings, same email, must not create a duplicate Person"
        dipali_id = people[0].person_id
    finally:
        db.close()

    r = client.get(f"/graph/person/{dipali_id}")
    assert r.status_code == 200
    body = r.json()
    assert {m["title"] for m in body["meetings"]} == {"1:1 with Dipali", "Follow-up with Dipali"}


async def test_bot_observed_name_only_attendee_creates_email_less_person(monkeypatch):
    """The Teams-roster case: the bot observed 'Dipali' rendered in the meeting UI, but there was
    no calendar invite at all — fetch_attendees returns nothing, fetch_observed_attendee_names
    returns the roster name. Must NOT crash on the missing email, must create a real, linked
    Person with email=None."""
    async def fake_fetch_notes(mid):
        return {**NOTES_EMPTY, "meeting_id": "m-teams-1"}

    async def fake_fetch_attendees(platform, mid):
        return []  # no calendar invite — nothing email-bearing at all

    async def fake_fetch_observed(platform, mid):
        return ["Dipali"]

    monkeypatch.setattr(notes_client, "fetch_notes", fake_fetch_notes)
    monkeypatch.setattr(meeting_client, "fetch_attendees", fake_fetch_attendees)
    monkeypatch.setattr(meeting_client, "fetch_observed_attendee_names", fake_fetch_observed)

    db = _db()
    try:
        result = await extraction.sync_meeting(
            db, native_meeting_id="m-teams-1", platform="teams", title="Standup", start_time="2026-08-14T09:00:00Z",
        )
        assert result["attendees"] == 1

        dipali = db.query(Person).filter(func.lower(Person.name) == "dipali").first()
        assert dipali is not None
        assert dipali.email is None
        linked = {row.person_id for row in
                  db.query(meeting_attendee).filter(meeting_attendee.c.meeting_id == "m-teams-1").all()}
        assert dipali.person_id in linked
    finally:
        db.close()

    # The API must serialize a null-email person without a 500 (schemas.py's PersonOut.email).
    r = client.get(f"/graph/meeting/m-teams-1")
    assert r.status_code == 200
    body = r.json()
    assert body["attendees"] == [{"person_id": dipali.person_id, "name": "Dipali", "email": None}]


async def test_bot_observed_name_matches_existing_email_person_not_a_duplicate(monkeypatch):
    """The exact real-world case that motivated this: 'Dipali' already exists as a Person WITH
    an email (from an earlier calendar-synced meeting). A later Teams meeting where the bot only
    observed her display name (no calendar invite that time) must resolve to the SAME Person —
    not create a second, email-less 'Dipali'."""
    async def fake_fetch_notes(mid):
        return {**NOTES_EMPTY, "meeting_id": mid}

    async def fake_fetch_attendees_with_email(platform, mid):
        return [{"email": "dipali@example.com", "name": "Dipali"}]

    async def fake_fetch_attendees_none(platform, mid):
        return []

    async def fake_fetch_observed_none(platform, mid):
        return []

    async def fake_fetch_observed_dipali(platform, mid):
        return ["Dipali"]

    monkeypatch.setattr(notes_client, "fetch_notes", fake_fetch_notes)

    db = _db()
    try:
        # Meeting 1: calendar-synced, Dipali has a real email.
        monkeypatch.setattr(meeting_client, "fetch_attendees", fake_fetch_attendees_with_email)
        monkeypatch.setattr(meeting_client, "fetch_observed_attendee_names", fake_fetch_observed_none)
        await extraction.sync_meeting(db, native_meeting_id="m-cal-dipali", platform="google_meet",
                                      title="Planning", start_time="2026-08-10T09:00:00Z")

        # Meeting 2: Teams, no calendar invite, bot only observed her name.
        monkeypatch.setattr(meeting_client, "fetch_attendees", fake_fetch_attendees_none)
        monkeypatch.setattr(meeting_client, "fetch_observed_attendee_names", fake_fetch_observed_dipali)
        await extraction.sync_meeting(db, native_meeting_id="m-teams-dipali", platform="teams",
                                      title="Standup", start_time="2026-08-14T09:00:00Z")

        dipalis = db.query(Person).filter(func.lower(Person.name) == "dipali").all()
        assert len(dipalis) == 1, "the observed-only sighting must resolve to the existing emailed person"
        assert dipalis[0].email == "dipali@example.com"
        dipali_id = dipalis[0].person_id
    finally:
        db.close()

    r = client.get(f"/graph/person/{dipali_id}")
    assert r.status_code == 200
    assert {m["title"] for m in r.json()["meetings"]} == {"Planning", "Standup"}


async def test_two_observed_only_meetings_same_name_resolve_to_one_person(monkeypatch):
    """Honest limitation check: with NO email at all, dedup is by exact case-insensitive name —
    so the SAME name across two Teams-only meetings correctly links to one Person (this is the
    mechanism working as designed), while a genuine name COLLISION between two different real
    people would incorrectly merge them (documented in models.py::Person, not silently assumed
    away)."""
    async def fake_fetch_notes(mid):
        return {**NOTES_EMPTY, "meeting_id": mid}

    async def fake_fetch_attendees_none(platform, mid):
        return []

    async def fake_fetch_observed(platform, mid):
        return ["Dipali"]

    monkeypatch.setattr(notes_client, "fetch_notes", fake_fetch_notes)
    monkeypatch.setattr(meeting_client, "fetch_attendees", fake_fetch_attendees_none)
    monkeypatch.setattr(meeting_client, "fetch_observed_attendee_names", fake_fetch_observed)

    db = _db()
    try:
        await extraction.sync_meeting(db, native_meeting_id="m-t1", platform="teams", title="Standup 1", start_time="2026-08-14T09:00:00Z")
        await extraction.sync_meeting(db, native_meeting_id="m-t2", platform="teams", title="Standup 2", start_time="2026-08-21T09:00:00Z")
        people = db.query(Person).filter(func.lower(Person.name) == "dipali").all()
        assert len(people) == 1
    finally:
        db.close()


async def test_list_meetings_returns_ingested_meetings(monkeypatch):
    async def fake_fetch_notes(mid):
        return NOTES_EMPTY if mid == "m-empty" else None

    async def fake_fetch_attendees(platform, mid):
        return []

    monkeypatch.setattr(notes_client, "fetch_notes", fake_fetch_notes)
    monkeypatch.setattr(meeting_client, "fetch_attendees", fake_fetch_attendees)

    db = _db()
    try:
        await extraction.sync_meeting(db, native_meeting_id="m-empty", platform="zoom", title="Quick sync", start_time="2026-08-07T09:30:00Z")
    finally:
        db.close()

    r = client.get("/meetings")
    assert r.status_code == 200
    ids = {m["meeting_id"] for m in r.json()}
    assert "m-empty" in ids


def test_query_project_decisions_empty_when_no_project_tagged():
    r = client.get("/projects/some-project-id/decisions")
    assert r.status_code == 200
    assert r.json() == []


def test_meeting_detail_404_for_unknown_meeting():
    r = client.get("/meetings/does-not-exist")
    assert r.status_code == 404
