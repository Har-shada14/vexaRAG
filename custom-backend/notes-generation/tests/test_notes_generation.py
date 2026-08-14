"""notes-generation — consent gate, Ollama client, the generate/notes/webhook endpoints.

All external calls (consent gate, meeting-api, Ollama, email-sender) are mocked at ONE seam:
httpx.AsyncClient. `consent_client.py` / `meeting_client.py` / `ollama_client.py` / `main.py` all
`import httpx` — that's the SAME module object, so patching e.g. `consent_client.httpx.AsyncClient`
patches it for every other importer too (they all read the one shared attribute). The fake client
below dispatches by URL substring instead of pretending each module has an independent client.
No real network, no real DB (SQLite in-memory, StaticPool — see app/db.py — substitutes Postgres).
"""
import hashlib
import hmac
import json
import os

os.environ["NOTES_DATABASE_URL"] = "sqlite:///:memory:"

import httpx
import pytest
from fastapi.testclient import TestClient

from app.db import Base, engine
from app.main import app

Base.metadata.create_all(bind=engine)

NATIVE = "abc-defg-hij"
USER_ID = 7


class _Resp:
    def __init__(self, status_code, body=None):
        self.status_code = status_code
        self._body = body if body is not None else {}
        self.text = json.dumps(self._body)

    def json(self):
        return self._body


def _mock_httpx(monkeypatch, *, by_url_substring=None, single=None, raise_exc=None):
    """Patches the ONE shared httpx module every client module reads from. `by_url_substring`:
    {substr: _Resp} — first matching substring wins; `single`: one _Resp for every call
    (simplest case, one external dependency per test)."""
    calls = []

    class _Client:
        def __init__(self, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return False

        async def _respond(self, method, url, **kwargs):
            calls.append({"method": method, "url": url, **kwargs})
            if raise_exc is not None:
                raise raise_exc
            if single is not None:
                return single
            for substr, resp in (by_url_substring or {}).items():
                if substr in url:
                    return resp
            raise AssertionError(f"no mock response configured for {method} {url}")

        async def get(self, url, **kwargs):
            return await self._respond("GET", url, **kwargs)

        async def post(self, url, **kwargs):
            return await self._respond("POST", url, **kwargs)

    monkeypatch.setattr(httpx, "AsyncClient", _Client)
    return calls


# ── consent_client ─────────────────────────────────────────────────────────────────────────────

async def test_require_consent_passes_on_200(monkeypatch):
    from app import consent_client
    _mock_httpx(monkeypatch, single=_Resp(200, {"allowed": True}))
    await consent_client.require_consent(NATIVE)  # must not raise


async def test_require_consent_raises_on_403(monkeypatch):
    from app import consent_client
    _mock_httpx(monkeypatch, single=_Resp(403, {"detail": {"status": "denied"}}))
    with pytest.raises(consent_client.ConsentNotGranted) as exc:
        await consent_client.require_consent(NATIVE)
    assert exc.value.status == "denied"


async def test_require_consent_fails_closed_when_unreachable(monkeypatch):
    from app import consent_client
    _mock_httpx(monkeypatch, raise_exc=ConnectionError("refused"))
    with pytest.raises(consent_client.ConsentNotGranted) as exc:
        await consent_client.require_consent(NATIVE)
    assert exc.value.status == "gate_unreachable"


# ── ollama_client ──────────────────────────────────────────────────────────────────────────────

GOOD_OLLAMA_BODY = {"response": json.dumps({
    "summary": "The team discussed Q3 roadmap priorities.",
    "decisions": ["Ship the export feature before the Q3 review."],
    "action_items": [{"item": "Draft the export API spec", "owner": "Priya"}, {"item": "Follow up with design", "owner": None}],
})}


async def test_generate_notes_parses_structured_json(monkeypatch):
    from app import ollama_client
    _mock_httpx(monkeypatch, single=_Resp(200, GOOD_OLLAMA_BODY))
    result = await ollama_client.generate_notes("Priya: let's ship the export feature before Q3.")
    assert result["summary"].startswith("The team discussed")
    assert result["decisions"] == ["Ship the export feature before the Q3 review."]
    assert result["action_items"][0] == {"item": "Draft the export API spec", "owner": "Priya"}
    assert result["action_items"][1] == {"item": "Follow up with design", "owner": None}
    assert result["model"] == ollama_client.OLLAMA_MODEL


async def test_generate_notes_raises_parse_error_on_bad_json_but_preserves_raw(monkeypatch):
    from app import ollama_client
    _mock_httpx(monkeypatch, single=_Resp(200, {"response": "not json at all"}))
    with pytest.raises(ollama_client.OllamaParseError) as exc:
        await ollama_client.generate_notes("some transcript")
    assert exc.value.raw == "not json at all"


async def test_generate_notes_raises_unavailable_when_ollama_unreachable(monkeypatch):
    from app import ollama_client
    _mock_httpx(monkeypatch, raise_exc=ConnectionError("refused"))
    with pytest.raises(ollama_client.OllamaUnavailable):
        await ollama_client.generate_notes("some transcript")


# ── HTTP endpoints (TestClient) — three real dependencies, dispatched by URL ─────────────────

TRANSCRIPT_BODY = {
    "segments": [
        {"speaker": "Priya", "text": "Let's ship the export feature before Q3."},
        {"speaker": "Sam", "text": "Agreed, I'll draft the API spec."},
    ]
}


def _three_deps(monkeypatch, *, consent=200):
    return _mock_httpx(monkeypatch, by_url_substring={
        "/consent/": _Resp(consent, {"allowed": True} if consent == 200 else {"detail": {"status": "denied"}}),
        "/transcripts/": _Resp(200, TRANSCRIPT_BODY),
        "/api/generate": _Resp(200, GOOD_OLLAMA_BODY),
        "/send/": _Resp(200, {"sent": True}),
    })


def test_generate_endpoint_end_to_end(monkeypatch):
    _three_deps(monkeypatch)
    client = TestClient(app)
    r = client.post(f"/generate/{NATIVE}", json={"platform": "google_meet", "user_id": USER_ID})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["meeting_id"] == NATIVE
    assert body["summary"].startswith("The team discussed")
    assert body["action_items"][0]["owner"] == "Priya"

    r2 = client.get(f"/notes/{NATIVE}")
    assert r2.status_code == 200, r2.text
    assert r2.json()["summary"] == body["summary"]


def test_generate_endpoint_403_when_consent_denied(monkeypatch):
    _three_deps(monkeypatch, consent=403)
    client = TestClient(app)
    r = client.post("/generate/consent-denied-meeting", json={"platform": "google_meet", "user_id": USER_ID})
    assert r.status_code == 403


def test_notes_endpoint_404_when_never_generated(monkeypatch):
    _mock_httpx(monkeypatch, single=_Resp(200, {}))  # no external call expected on this path
    client = TestClient(app)
    r = client.get("/notes/never-generated-meeting")
    assert r.status_code == 404


# ── webhook receiver ───────────────────────────────────────────────────────────────────────────

def _sign(body: bytes, secret: str, ts: str) -> str:
    return "sha256=" + hmac.new(secret.encode(), f"{ts}.".encode() + body, hashlib.sha256).hexdigest()


def _envelope(native, status="completed", event_type="meeting.completed"):
    return {
        "event_id": "evt_1", "event_type": event_type, "api_version": "2026-03-01",
        "created_at": "2026-07-30T00:00:00Z",
        "data": {"meeting": {"platform": "google_meet", "native_meeting_id": native, "user_id": USER_ID, "status": status}},
    }


def test_webhook_rejects_bad_signature(monkeypatch):
    monkeypatch.setattr("app.main.WEBHOOK_SECRET", "topsecret")
    client = TestClient(app)
    body = json.dumps(_envelope("webhook-bad-sig")).encode()
    r = client.post("/webhooks/meeting-completed", content=body,
                     headers={"x-webhook-signature": "sha256=wrong", "x-webhook-timestamp": "123"})
    assert r.status_code == 401


def test_webhook_skips_non_completed_event_type(monkeypatch):
    monkeypatch.setattr("app.main.WEBHOOK_SECRET", None)
    client = TestClient(app)
    r = client.post("/webhooks/meeting-completed", json=_envelope("webhook-wrong-type", event_type="meeting.started"))
    assert r.status_code == 200
    assert "skipped" in r.json()


def test_webhook_generates_notes_and_triggers_email_on_valid_signed_event(monkeypatch):
    secret = "topsecret"
    monkeypatch.setattr("app.main.WEBHOOK_SECRET", secret)
    calls = _three_deps(monkeypatch)

    client = TestClient(app)
    body = json.dumps(_envelope("webhook-triggered-meeting")).encode()
    ts = "1700000000"
    r = client.post("/webhooks/meeting-completed", content=body,
                     headers={"x-webhook-signature": _sign(body, secret, ts), "x-webhook-timestamp": ts,
                              "content-type": "application/json"})
    assert r.status_code == 200, r.text
    assert r.json() == {"generated": True, "meeting_id": "webhook-triggered-meeting"}
    assert client.get("/notes/webhook-triggered-meeting").status_code == 200
    send_calls = [c for c in calls if "/send/" in c["url"]]
    assert len(send_calls) == 1
    assert send_calls[0]["url"].endswith("/send/webhook-triggered-meeting")


def test_webhook_skips_when_consent_denied(monkeypatch):
    monkeypatch.setattr("app.main.WEBHOOK_SECRET", None)
    _three_deps(monkeypatch, consent=403)
    client = TestClient(app)
    r = client.post("/webhooks/meeting-completed", json=_envelope("webhook-denied-meeting"))
    assert r.status_code == 200
    assert "skipped" in r.json()
