"""run_google_sync end to end: fetch_events (mocked Google API) -> sync_user (the SAME, already-
tested upsert primitive the ICS path uses) -> a real planned-meeting row carrying real attendee
names+emails in data.attendees. Proves the new Google OAuth source plugs into the EXISTING
calendar_sync machinery with no changes to it — not just that fetch_events maps correctly in
isolation (test_google_calendar.py), but that the whole pipe actually produces a stored row.
"""
from __future__ import annotations

from datetime import datetime, timezone

from meeting_api.calendar_sync.runner import run_google_sync
from meeting_api.calendar_sync import google_calendar as gc
from meeting_api.collector.fakes import InMemoryTranscriptStore

USER = 1
NOW = datetime(2026, 8, 14, 12, 0, 0, tzinfo=timezone.utc)


class _FakeResponse:
    def __init__(self, status_code, body):
        self.status_code = status_code
        self._body = body
        self.text = str(body)

    def json(self):
        return self._body


def _mock_google(monkeypatch, items):
    class _FakeAsyncClient:
        def __init__(self, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return False

        async def post(self, url, data=None):
            return _FakeResponse(200, {"access_token": "fake-token"})

        async def get(self, url, headers=None, params=None):
            return _FakeResponse(200, {"items": items})

    monkeypatch.setattr(gc.httpx, "AsyncClient", _FakeAsyncClient)
    monkeypatch.setattr(gc, "CLIENT_ID", "test-client-id")
    monkeypatch.setattr(gc, "CLIENT_SECRET", "test-client-secret")


async def test_run_google_sync_stores_real_attendees_on_the_planned_row(monkeypatch):
    _mock_google(monkeypatch, [{
        "id": "evt-dipali-1", "status": "confirmed", "summary": "1:1 with Dipali",
        "start": {"dateTime": "2026-08-14T15:00:00Z"},
        "hangoutLink": "https://meet.google.com/abc-defg-hij",
        "attendees": [
            {"email": "me@example.com", "displayName": "Me", "responseStatus": "accepted"},
            {"email": "dipali@example.com", "displayName": "Dipali", "responseStatus": "accepted"},
        ],
    }])
    store = InMemoryTranscriptStore()

    stamp = await run_google_sync(store, USER, "fake-refresh-token", now=NOW)

    assert stamp["last_error"] is None
    assert stamp["counts"]["created"] == 1
    (row,) = [m for m in store._meetings.values() if m.get("native_meeting_id") == "abc-defg-hij"]
    assert row["data"]["calendar_uid"] == "evt-dipali-1"
    assert [a["email"] for a in row["data"]["attendees"]] == ["me@example.com", "dipali@example.com"]
    assert [a.get("name") for a in row["data"]["attendees"]] == ["Me", "Dipali"]


async def test_run_google_sync_second_meeting_same_attendee_both_stored_independently(monkeypatch):
    """The 'schedule a second meeting with the same person' check, at the calendar_sync layer:
    two separate events (both within the SAME sync window — a real events.list call returns
    everything due in the horizon in one response, so both must be present together; a row
    missing from a later response is (correctly) treated as vanished-from-feed by sync_user, same
    as the ICS path — see test_calendar_sync.py::test_sync_vanished_uid_retires_planned_row),
    same attendee email, produce two separate rows each carrying that attendee. The cross-meeting
    SAME-PERSON resolution itself is the knowledge-graph's _get_or_create_person (email-keyed),
    exercised separately in custom-backend/knowledge-graph/tests/test_knowledge_graph.py."""
    store = InMemoryTranscriptStore()

    _mock_google(monkeypatch, [
        {
            "id": "evt-1", "status": "confirmed", "start": {"dateTime": "2026-08-14T15:00:00Z"},
            "hangoutLink": "https://meet.google.com/abc-defg-hij",
            "attendees": [{"email": "dipali@example.com", "displayName": "Dipali"}],
        },
        {
            "id": "evt-2", "status": "confirmed", "start": {"dateTime": "2026-08-21T15:00:00Z"},
            "hangoutLink": "https://meet.google.com/xyz-uvwx-yza",
            "attendees": [{"email": "dipali@example.com", "displayName": "Dipali"}],
        },
    ])
    await run_google_sync(store, USER, "fake-refresh-token", now=NOW)

    rows = [m for m in store._meetings.values() if m.get("native_meeting_id") in ("abc-defg-hij", "xyz-uvwx-yza")]
    assert len(rows) == 2
    assert all(row["data"]["attendees"][0]["email"] == "dipali@example.com" for row in rows)
