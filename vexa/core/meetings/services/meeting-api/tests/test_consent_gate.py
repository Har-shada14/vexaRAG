"""The dispatch consent gate (CONSENT_SERVICE_URL) — request_bot's step 0, BEFORE any DB write.

Unconfigured → no-op (a vanilla deployment is unaffected). Configured → FAIL CLOSED: a 403, an
unreachable gate, or "needed" (no decision yet) all refuse the spawn; only a clean 200 proceeds.
Covers all three surfaces the gate must reach: the unit-level check_consent_gate, the shared
request_bot both dispatch paths converge on, POST /bots' HTTP mapping, and the auto-join sweep.
"""
from __future__ import annotations

from datetime import datetime, timezone

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from meeting_api.bot_spawn import ConsentDenied, build_router, request_bot
from meeting_api.bot_spawn.auto_join import auto_join_tick
from meeting_api.bot_spawn.fakes import FakeRuntimeClient, InMemoryMeetingRepo
from meeting_api.bot_spawn import consent_gate as consent_gate_module
from meeting_api.bot_spawn.consent_gate import check_consent_gate

USER = 7
HEADERS = {"x-user-id": str(USER)}
NOW = datetime(2026, 7, 10, 15, 0, 0, tzinfo=timezone.utc)


class _FakeResponse:
    def __init__(self, status_code, body=None):
        self.status_code = status_code
        self._body = body or {}

    def json(self):
        return self._body


def _mock_gate(monkeypatch, *, status_code=None, body=None, raise_exc=None):
    """Monkeypatch httpx.AsyncClient inside consent_gate.py to answer deterministically —
    no real network call, no respx dependency."""

    class _FakeAsyncClient:
        def __init__(self, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return False

        async def get(self, url):
            if raise_exc is not None:
                raise raise_exc
            return _FakeResponse(status_code, body)

    monkeypatch.setattr(consent_gate_module.httpx, "AsyncClient", _FakeAsyncClient)


# ── unit: check_consent_gate ──────────────────────────────────────────────────────────────────────

async def test_gate_off_when_unconfigured(monkeypatch):
    monkeypatch.delenv("CONSENT_SERVICE_URL", raising=False)
    # No httpx mock at all — if the function tried a real network call this would hang/error.
    await check_consent_gate("abc-defg-hij", user_id=USER)  # must not raise


async def test_gate_allows_on_200(monkeypatch):
    monkeypatch.setenv("CONSENT_SERVICE_URL", "http://projects:9102")
    _mock_gate(monkeypatch, status_code=200, body={"meeting_id": "abc", "allowed": True})
    await check_consent_gate("abc-defg-hij", user_id=USER)  # must not raise


async def test_gate_denies_on_403_needed(monkeypatch):
    monkeypatch.setenv("CONSENT_SERVICE_URL", "http://projects:9102")
    _mock_gate(monkeypatch, status_code=403, body={"detail": {"meeting_id": "abc", "status": "needed"}})
    with pytest.raises(ConsentDenied) as exc:
        await check_consent_gate("abc-defg-hij", user_id=USER)
    assert exc.value.status == "needed"


async def test_gate_denies_on_403_denied(monkeypatch):
    monkeypatch.setenv("CONSENT_SERVICE_URL", "http://projects:9102")
    _mock_gate(monkeypatch, status_code=403, body={"detail": {"meeting_id": "abc", "status": "denied"}})
    with pytest.raises(ConsentDenied) as exc:
        await check_consent_gate("abc-defg-hij", user_id=USER)
    assert exc.value.status == "denied"


async def test_gate_fails_closed_when_unreachable(monkeypatch):
    monkeypatch.setenv("CONSENT_SERVICE_URL", "http://projects:9102")
    _mock_gate(monkeypatch, raise_exc=ConnectionError("connection refused"))
    with pytest.raises(ConsentDenied) as exc:
        await check_consent_gate("abc-defg-hij", user_id=USER)
    assert exc.value.status == "gate_unreachable"


# ── request_bot: the shared choke point both dispatch paths call ─────────────────────────────────

async def test_request_bot_raises_consent_denied_before_any_db_write(monkeypatch):
    monkeypatch.setenv("CONSENT_SERVICE_URL", "http://projects:9102")
    monkeypatch.setenv("TRANSCRIPTION_SERVICE_URL", "https://stt.vexa.ai")
    _mock_gate(monkeypatch, status_code=403, body={"detail": {"status": "denied"}})
    repo, runtime = InMemoryMeetingRepo(), FakeRuntimeClient()
    with pytest.raises(ConsentDenied):
        await request_bot(
            repo, runtime, user_id=USER, platform="google_meet",
            native_meeting_id="denied-meeting", redis_url="redis://r", token_secret="s",
        )
    assert repo._meetings == {}       # no orphaned `requested` row
    assert runtime.specs == []        # never reached the runtime spawn


async def test_request_bot_proceeds_when_allowed(monkeypatch):
    monkeypatch.setenv("CONSENT_SERVICE_URL", "http://projects:9102")
    monkeypatch.setenv("TRANSCRIPTION_SERVICE_URL", "https://stt.vexa.ai")
    _mock_gate(monkeypatch, status_code=200, body={"allowed": True})
    repo, runtime = InMemoryMeetingRepo(), FakeRuntimeClient()
    meeting = await request_bot(
        repo, runtime, user_id=USER, platform="google_meet",
        native_meeting_id="allowed-meeting", redis_url="redis://r", token_secret="s",
    )
    assert meeting["status"] == "requested"
    assert len(runtime.specs) == 1


# ── POST /bots: the manual "Send bot" path's HTTP mapping ────────────────────────────────────────

def _client(repo=None, runtime=None):
    app = FastAPI()
    app.include_router(build_router(repo or InMemoryMeetingRepo(), runtime or FakeRuntimeClient()))
    return TestClient(app)


def test_post_bots_403_on_consent_denied(monkeypatch):
    monkeypatch.setenv("ADMIN_TOKEN", "test-admin-token")
    monkeypatch.setenv("TRANSCRIPTION_SERVICE_URL", "https://stt.vexa.ai")
    monkeypatch.setenv("CONSENT_SERVICE_URL", "http://projects:9102")
    _mock_gate(monkeypatch, status_code=403, body={"detail": {"status": "needed"}})
    r = _client().post("/bots", headers=HEADERS,
                       json={"platform": "google_meet", "native_meeting_id": "manual-send-denied"})
    assert r.status_code == 403, r.text
    assert "consent" in r.text.lower()


def test_post_bots_201_when_consent_allowed(monkeypatch):
    monkeypatch.setenv("ADMIN_TOKEN", "test-admin-token")
    monkeypatch.setenv("TRANSCRIPTION_SERVICE_URL", "https://stt.vexa.ai")
    monkeypatch.setenv("CONSENT_SERVICE_URL", "http://projects:9102")
    _mock_gate(monkeypatch, status_code=200, body={"allowed": True})
    r = _client().post("/bots", headers=HEADERS,
                       json={"platform": "google_meet", "native_meeting_id": "manual-send-allowed"})
    assert r.status_code == 201, r.text


# ── auto-join sweep: the calendar-triggered path — must skip loudly, never crash the tick ────────

_NO_GATE = lambda: None  # noqa: E731 — bypasses the unrelated STT capability gate


def _seed(repo, *, mid=1, native="abc-defg-hij", platform="google_meet"):
    repo._meetings[mid] = {
        "id": mid, "user_id": USER, "platform": platform,
        "native_meeting_id": native, "platform_specific_id": native,
        "status": "scheduled", "bot_container_id": None, "start_time": None, "end_time": None,
        "data": {"title": "t", "auto_join": True, "scheduled_at": NOW.isoformat()},
        "created_at": "2026-07-08T09:00:00Z", "updated_at": "2026-07-08T09:00:00Z",
    }
    return mid


async def test_auto_join_stamps_consent_denied_and_continues(monkeypatch):
    monkeypatch.setenv("CONSENT_SERVICE_URL", "http://projects:9102")
    _mock_gate(monkeypatch, status_code=403, body={"detail": {"status": "needed"}})
    repo, runtime = InMemoryMeetingRepo(), FakeRuntimeClient()
    mid = _seed(repo)
    counters = await auto_join_tick(
        repo, runtime, transcribe_gate=_NO_GATE, now=NOW, token_secret="s",
        redis_url="redis://r", allow_uncapped=True,
    )
    assert counters["due"] == 1
    assert counters["spawned"] == 0
    assert counters["errors"] == 1
    assert runtime.specs == []                       # no bot dispatched
    row = repo._meetings[mid]
    assert row["status"] == "scheduled"               # row NOT claimed — still awaiting consent
    assert "consent" in row["data"]["auto_join_error"].lower()


async def test_auto_join_spawns_once_consent_allowed(monkeypatch):
    monkeypatch.setenv("CONSENT_SERVICE_URL", "http://projects:9102")
    _mock_gate(monkeypatch, status_code=200, body={"allowed": True})
    repo, runtime = InMemoryMeetingRepo(), FakeRuntimeClient()
    mid = _seed(repo)
    counters = await auto_join_tick(
        repo, runtime, transcribe_gate=_NO_GATE, now=NOW, token_secret="s",
        redis_url="redis://r", allow_uncapped=True,
    )
    assert counters == {"due": 1, "spawned": 1, "already": 0, "errors": 0, "skipped_uncapped": 0}
    assert repo._meetings[mid]["status"] == "requested"
    assert len(runtime.specs) == 1
