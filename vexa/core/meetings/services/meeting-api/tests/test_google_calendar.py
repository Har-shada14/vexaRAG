"""calendar_sync/google_calendar.py — the OAuth Calendar API twin of test_calendar_sync.py's ICS
coverage. Pins the load-bearing claim this feature exists to prove: unlike a plain ICS feed
(which Google's own "Secret address in iCal format" export omits attendees from), the OAuth
events.list response DOES carry real attendee names+emails, and this module maps them into the
exact same shape parse_ics produces — so sync_user (already tested against ICS) needs no changes
to consume either source.

Offline: httpx.AsyncClient is monkeypatched (mirrors bot_spawn/consent_gate's test technique) —
no real network call, no real Google credentials.
"""
from __future__ import annotations

from datetime import datetime, timezone

import pytest

from meeting_api.calendar_sync import google_calendar as gc

NOW = datetime(2026, 8, 14, 12, 0, 0, tzinfo=timezone.utc)


class _FakeResponse:
    def __init__(self, status_code, body=None, text=""):
        self.status_code = status_code
        self._body = body or {}
        self.text = text or str(body or "")

    def json(self):
        return self._body


def _mock_http(monkeypatch, *, token_status=200, token_body=None, events_status=200, events_body=None):
    token_body = token_body if token_body is not None else {"access_token": "fake-access-token"}
    events_body = events_body if events_body is not None else {"items": []}

    class _FakeAsyncClient:
        def __init__(self, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return False

        async def post(self, url, data=None):
            assert url == gc.TOKEN_URL
            return _FakeResponse(token_status, token_body)

        async def get(self, url, headers=None, params=None):
            assert url == gc.EVENTS_URL
            assert headers.get("Authorization") == "Bearer fake-access-token"
            return _FakeResponse(events_status, events_body)

    monkeypatch.setattr(gc.httpx, "AsyncClient", _FakeAsyncClient)


def _configure(monkeypatch):
    monkeypatch.setattr(gc, "CLIENT_ID", "test-client-id")
    monkeypatch.setattr(gc, "CLIENT_SECRET", "test-client-secret")


# ---- is_configured / oauth_start_url -------------------------------------------------

def test_not_configured_by_default(monkeypatch):
    monkeypatch.setattr(gc, "CLIENT_ID", "")
    monkeypatch.setattr(gc, "CLIENT_SECRET", "")
    assert gc.is_configured() is False
    with pytest.raises(gc.GoogleCalendarNotConfigured):
        gc.oauth_start_url()


def test_oauth_start_url_carries_readonly_scope_and_offline_access(monkeypatch):
    _configure(monkeypatch)
    url = gc.oauth_start_url(state="csrf-token")
    assert "calendar.readonly" in url
    assert "access_type=offline" in url
    assert "prompt=consent" in url
    assert "state=csrf-token" in url


# ---- exchange_code_for_refresh_token --------------------------------------------------

async def test_exchange_code_returns_refresh_token(monkeypatch):
    _configure(monkeypatch)
    _mock_http(monkeypatch, token_body={"access_token": "a", "refresh_token": "the-refresh-token"})
    token = await gc.exchange_code_for_refresh_token("auth-code")
    assert token == "the-refresh-token"


async def test_exchange_code_without_refresh_token_raises_actionable_error(monkeypatch):
    _configure(monkeypatch)
    _mock_http(monkeypatch, token_body={"access_token": "a"})  # no refresh_token
    with pytest.raises(gc.GoogleCalendarFetchFailed, match="did not return a refresh_token"):
        await gc.exchange_code_for_refresh_token("auth-code")


# ---- fetch_events: THE claim this feature exists to prove -----------------------------

def _attendee(email, name=None, status="accepted", resource=False):
    d = {"email": email, "responseStatus": status}
    if name:
        d["displayName"] = name
    if resource:
        d["resource"] = True
    return d


async def test_fetch_events_carries_real_attendee_names_and_emails(monkeypatch):
    """THE root-cause-fix claim: two real named attendees come through with name+email — exactly
    what the ICS "Secret address in iCal format" feed structurally cannot provide."""
    _configure(monkeypatch)
    _mock_http(monkeypatch, events_body={"items": [{
        "id": "evt-1", "status": "confirmed", "summary": "1:1 with Dipali",
        "start": {"dateTime": "2026-08-14T15:00:00Z"},
        "hangoutLink": "https://meet.google.com/abc-defg-hij",
        "attendees": [
            _attendee("me@example.com", "Me"),
            _attendee("dipali@example.com", "Dipali"),
            _attendee("room4f@example.com", "Room 4F", resource=True),  # dropped: a resource, not a person
        ],
    }]})
    parsed, err = await gc.fetch_events("fake-refresh-token", now=NOW)
    assert err is None
    assert parsed["cancelled_uids"] == []
    (ev,) = parsed["events"]
    assert ev["platform"] == "google_meet"
    assert ev["native_meeting_id"] == "abc-defg-hij"
    assert ev["attendees"] == [
        {"email": "me@example.com", "name": "Me", "partstat": "accepted"},
        {"email": "dipali@example.com", "name": "Dipali", "partstat": "accepted"},
    ]


async def test_fetch_events_event_without_attendees_has_empty_list(monkeypatch):
    _configure(monkeypatch)
    _mock_http(monkeypatch, events_body={"items": [{
        "id": "evt-2", "status": "confirmed", "summary": "Solo focus block",
        "start": {"dateTime": "2026-08-14T16:00:00Z"},
    }]})
    parsed, err = await gc.fetch_events("fake-refresh-token", now=NOW)
    assert err is None
    assert parsed["events"][0]["attendees"] == []


async def test_fetch_events_cancelled_event_surfaces_as_cancellation(monkeypatch):
    _configure(monkeypatch)
    _mock_http(monkeypatch, events_body={"items": [
        {"id": "evt-3", "status": "cancelled"},
    ]})
    parsed, err = await gc.fetch_events("fake-refresh-token", now=NOW)
    assert err is None
    assert parsed["cancelled_uids"] == ["evt-3"]
    assert parsed["events"] == []


async def test_fetch_events_dedupes_duplicate_attendee_emails(monkeypatch):
    _configure(monkeypatch)
    _mock_http(monkeypatch, events_body={"items": [{
        "id": "evt-4", "status": "confirmed", "start": {"dateTime": "2026-08-14T17:00:00Z"},
        "attendees": [_attendee("dipali@example.com", "Dipali"), _attendee("DIPALI@EXAMPLE.COM", "Dipali M")],
    }]})
    parsed, err = await gc.fetch_events("fake-refresh-token", now=NOW)
    assert err is None
    assert [a["email"] for a in parsed["events"][0]["attendees"]] == ["dipali@example.com"]


async def test_fetch_events_not_configured_returns_error_not_exception(monkeypatch):
    monkeypatch.setattr(gc, "CLIENT_ID", "")
    monkeypatch.setattr(gc, "CLIENT_SECRET", "")
    parsed, err = await gc.fetch_events("fake-refresh-token", now=NOW)
    assert parsed is None
    assert "not configured" in err


async def test_fetch_events_token_refresh_failure_surfaces_as_error(monkeypatch):
    _configure(monkeypatch)
    _mock_http(monkeypatch, token_status=400, token_body={"error": "invalid_grant"})
    parsed, err = await gc.fetch_events("dead-refresh-token", now=NOW)
    assert parsed is None
    assert "access-token refresh failed" in err
